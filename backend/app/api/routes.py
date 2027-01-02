"""
FastAPI route definitions for the Recipe Generator API.
"""

from __future__ import annotations

import asyncio
import hmac
import json
import logging
import re
import shutil
import tempfile
from collections.abc import AsyncIterator, Callable, Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

import httpx
from fastapi import APIRouter, Depends, File, Header, HTTPException, Request, UploadFile
from fastapi.responses import StreamingResponse

from app import cache
from app.accounts import Account, Visitor
from app.agents.graph import run_recipe_graph
from app.agents.nodes.image_analysis import image_analysis_node
from app.config import settings
from app.limits import limiter
from app.models.schemas import (
    AdaptMethodRequest,
    AdaptMethodResponse,
    ClaimRequest,
    DetectIngredientsRequest,
    DetectIngredientsResponse,
    FindSwapsRequest,
    FindSwapsResponse,
    GenerateRecipesRequest,
    GenerateRecipesResponse,
    Recipe,
    RecipeChatRequest,
    RecipeChatResponse,
    SaveRecipeRequest,
    SavedRecipeResponse,
    ShoppingChanges,
    ShoppingItem,
    ShoppingList,
    DeleteRecipeRequest,
)
from app.agents.nodes.method_adapter import adapt_method
from app.agents.nodes.recipe_chat import recipe_chat_agent
from app.agents.nodes.swap_finder import find_swaps
from app.services.ingestion import IngestionService
from app.services.vectorstore import get_vectorstore_service
from app.services.database import DatabaseService, get_database_service

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api", tags=["recipes"])

# Allowed upload extensions for recipe ingestion
_ALLOWED_EXTENSIONS = {"pdf", "txt", "json", "csv"}

# Postgres: the row refers to one, here an account, that doesn't exist.
_NO_SUCH_ROW = "23503"


def _to_recipe(raw: dict) -> Recipe:
    """Build a Recipe from model output, tolerating loosely typed fields."""

    def strings(key: str) -> list[str]:
        return [str(item) for item in raw.get(key) or []]

    servings = re.search(r"\d+", str(raw.get("servings") or ""))
    return Recipe(
        title=str(raw.get("title") or "Untitled Recipe"),
        ingredients=strings("ingredients"),
        instructions=strings("instructions"),
        cook_time=str(raw.get("cook_time") or "Unknown"),
        difficulty=str(raw.get("difficulty") or "medium"),
        servings=int(servings.group()) if servings else 2,
        source="web" if str(raw.get("source")).lower() == "web" else "recipe book",
        source_url=str(raw.get("source_url") or ""),
        cuisine=str(raw.get("cuisine") or ""),
        note=str(raw.get("note") or ""),
        dietary_tags=strings("dietary_tags"),
        missing_ingredients=strings("missing_ingredients"),
        substitutions=raw.get("substitutions") or [],
    )


def _database_error(action: str, exc: Exception) -> HTTPException:
    """Log a failure with saved data and return a readable error."""
    logger.error("Error %s: %s", action, exc)
    if getattr(exc, "code", None) == _NO_SUCH_ROW:
        # Deleted on another device, while this one still had a valid token.
        return HTTPException(status_code=401, detail="This account no longer exists.")
    if isinstance(exc, (httpx.TransportError, ValueError)):
        return HTTPException(
            status_code=503,
            detail="Saved recipes and lists are unavailable: the database can't be reached.",
        )
    return HTTPException(status_code=500, detail=str(exc))


def require_admin(x_admin_token: str = Header(default="")) -> None:
    """Allow the request only with the configured admin token."""
    if not settings.ADMIN_TOKEN:
        raise HTTPException(
            status_code=403, detail="Ingestion is disabled. Set ADMIN_TOKEN to enable it."
        )
    if not hmac.compare_digest(x_admin_token.encode(), settings.ADMIN_TOKEN.encode()):
        raise HTTPException(status_code=401, detail="Invalid admin token.")


# --------------------------------------------------------------------------
# Health & utility
# --------------------------------------------------------------------------


@router.get("/health")
async def health_check() -> dict[str, str]:
    """Simple health check endpoint."""
    return {"status": "healthy", "service": "recipe-generator"}


@router.get("/collection-stats")
def collection_stats() -> dict[str, Any]:
    """Return vector store collection statistics."""
    try:
        vs = get_vectorstore_service()
        return vs.get_collection_stats()
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


# --------------------------------------------------------------------------
# Ingredient detection
# --------------------------------------------------------------------------


@router.post("/detect-ingredients", response_model=DetectIngredientsResponse)
def detect_ingredients(request: DetectIngredientsRequest, http_request: Request):
    """Detect food ingredients from a base64-encoded image."""
    if not request.image_data:
        raise HTTPException(status_code=400, detail="image_data is required.")
    limiter.charge("photo", http_request)

    state: dict[str, Any] = {
        "image_data": request.image_data,
        "detected_ingredients": [],
        "messages": [],
    }

    result = image_analysis_node(state)

    if result.get("error"):
        raise HTTPException(status_code=500, detail=result["error"])

    # Build the response
    ingredients = result.get("detected_ingredients", [])
    ingredient_dicts = result.get("detected_ingredient_details") or [
        {"name": name, "confidence": 0.9} for name in ingredients
    ]

    raw_desc = (
        result["messages"][-1].content
        if result.get("messages")
        else f"Detected: {', '.join(ingredients)}"
    )

    return DetectIngredientsResponse(
        ingredients=ingredient_dicts,
        raw_description=raw_desc,
    )


# --------------------------------------------------------------------------
# Recipe generation
# --------------------------------------------------------------------------


_PROGRESS_TYPE = "application/x-ndjson"


@router.post("/generate-recipes", response_model=GenerateRecipesResponse)
async def generate_recipes(request: GenerateRecipesRequest, http_request: Request):
    """Run the full recipe generation pipeline.

    With ``Accept: application/x-ndjson`` the answer is one JSON object per
    line: ``{"step": ...}`` as each step starts, then ``{"result": ...}`` or
    ``{"error": ...}``.
    """
    if not request.ingredients and not request.image_data:
        raise HTTPException(
            status_code=400,
            detail="Provide at least 'ingredients' or 'image_data'.",
        )
    if not _remembered(request):
        limiter.charge("search", http_request)

    if _PROGRESS_TYPE in http_request.headers.get("accept", ""):
        return StreamingResponse(
            _search_with_progress(request),
            media_type=_PROGRESS_TYPE,
            # Keep proxies from holding the lines back.
            headers={"Cache-Control": "no-cache, no-transform", "X-Accel-Buffering": "no"},
        )
    return await _search(request)


def _remembered(request: GenerateRecipesRequest) -> GenerateRecipesResponse | None:
    """The answer to the same search earlier today."""
    return None if request.image_data else cache.searches.get(_search_key(request))


def _search_key(request: GenerateRecipesRequest) -> str:
    return cache.search_key(request.ingredients, request.dietary_profile.model_dump())


async def _search_with_progress(request: GenerateRecipesRequest) -> AsyncIterator[str]:
    """Yield the steps of a search as they start, then its result or error."""
    messages: asyncio.Queue[dict] = asyncio.Queue()

    async def work() -> None:
        try:
            response = await _search(
                request, lambda step: messages.put_nowait({"step": step})
            )
            messages.put_nowait({"result": response.model_dump(mode="json")})
        except HTTPException as exc:
            messages.put_nowait({"error": exc.detail})
        except Exception as exc:
            logger.error("Search failed: %s", exc, exc_info=True)
            messages.put_nowait({"error": "Something went wrong. Try again."})

    task = asyncio.create_task(work())
    try:
        while True:
            message = await messages.get()
            yield json.dumps(message) + "\n"
            if "step" not in message:
                return
    finally:
        # If the visitor has left, don't pay for the remaining steps.
        task.cancel()


async def _search(
    request: GenerateRecipesRequest,
    on_step: Callable[[str], None] | None = None,
) -> GenerateRecipesResponse:
    """Run the graph and turn its state into the API's answer."""
    if remembered := _remembered(request):
        return remembered
    try:
        result = await run_recipe_graph(
            ingredients=request.ingredients,
            dietary_profile=request.dietary_profile,
            image_data=request.image_data,
            on_step=on_step,
        )
    except Exception as exc:
        logger.error("Recipe graph failed: %s", exc, exc_info=True)
        raise HTTPException(status_code=500, detail=str(exc)) from exc

    # A failed side step (image, web search) only matters if it
    # left us with nothing to return.
    if result.get("error") and not result.get("final_recipes"):
        raise HTTPException(status_code=502, detail=result["error"])

    # Convert raw recipe dicts → validated Recipe models
    raw_recipes: list[dict] = result.get("final_recipes") or []
    recipes: list[Recipe] = []
    for r in raw_recipes:
        try:
            recipes.append(
                _to_recipe(r)
            )
        except Exception as exc:
            logger.warning("Skipping invalid recipe: %s", exc)

    response = GenerateRecipesResponse(
        recipes=recipes,
        detected_ingredients=result.get("detected_ingredients", []),
    )
    # A search that partly failed may do better next time.
    if recipes and not request.image_data and not result.get("error"):
        cache.searches.put(_search_key(request), response)
    return response


# --------------------------------------------------------------------------
# Recipe Chat
# --------------------------------------------------------------------------

@router.post("/recipe-chat", response_model=RecipeChatResponse)
def recipe_chat(request: RecipeChatRequest, http_request: Request):
    """Answer questions about a specific recipe."""
    limiter.charge("chat", http_request)
    result = recipe_chat_agent(request)

    if result.get("error"):
        raise HTTPException(status_code=500, detail=result["error"])
        
    return RecipeChatResponse(answer=result.get("answer", ""))


# --------------------------------------------------------------------------
# Swaps for missing ingredients
# --------------------------------------------------------------------------


@router.post("/find-swaps", response_model=FindSwapsResponse)
def find_swaps_for_recipe(request: FindSwapsRequest, http_request: Request):
    """Suggest swaps for the ingredients a recipe needs and the cook lacks."""
    if not request.recipe.missing_ingredients:
        return FindSwapsResponse(substitutions=[])
    key = request.model_dump_json(exclude={"recipe": {"substitutions"}})
    if (known := cache.swaps.get(key)) is None:
        limiter.charge("swap", http_request)
        try:
            known = find_swaps(request)
        except Exception as exc:
            logger.error("Finding swaps failed: %s", exc)
            raise HTTPException(status_code=502, detail="Swaps couldn't be loaded.") from exc
        cache.swaps.put(key, known)
    return FindSwapsResponse(substitutions=known)


# --------------------------------------------------------------------------
# Method for swapped ingredients
# --------------------------------------------------------------------------


@router.post("/adapt-method", response_model=AdaptMethodResponse)
def adapt_method_for_swaps(request: AdaptMethodRequest, http_request: Request):
    """Rewrite a recipe's steps for the swaps the cook has chosen."""
    key = request.model_dump_json(exclude={"recipe": {"substitutions"}})
    if known := cache.methods.get(key):
        return known
    limiter.charge("method", http_request)
    try:
        answer = adapt_method(request)
        cache.methods.put(key, answer)
        return answer
    except Exception as exc:
        logger.error("Adapting the method failed: %s", exc)
        raise HTTPException(
            status_code=502, detail="The method couldn't be updated for your swap."
        ) from exc


# --------------------------------------------------------------------------
# Recipe ingestion
# --------------------------------------------------------------------------


@router.post("/ingest-recipes", dependencies=[Depends(require_admin)])
def ingest_recipes(file: UploadFile = File(...)):
    """Ingest a recipe file (PDF, TXT, JSON, CSV) into the vector store."""
    if not file.filename:
        raise HTTPException(status_code=400, detail="Filename is required.")

    extension = Path(file.filename).suffix.lstrip(".").lower()
    if extension not in _ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported file type: .{extension}. "
            f"Allowed: {', '.join(_ALLOWED_EXTENSIONS)}",
        )

    tmp_path: Path | None = None
    try:
        # Write to a temporary file so loaders can read from disk
        with tempfile.NamedTemporaryFile(delete=False, suffix=f".{extension}") as tmp:
            tmp_path = Path(tmp.name)
            shutil.copyfileobj(file.file, tmp)

        chunks_added = IngestionService().ingest_file(str(tmp_path), extension)
        cache.searches.clear()
        return {
            "status": "success",
            "filename": file.filename,
            "chunks_added": chunks_added,
        }

    except Exception as exc:
        logger.error("Ingestion failed: %s", exc, exc_info=True)
        raise HTTPException(status_code=500, detail=str(exc)) from exc
    finally:
        if tmp_path:
            tmp_path.unlink(missing_ok=True)


# --------------------------------------------------------------------------
# Saved Recipes (Supabase Relational)
# --------------------------------------------------------------------------

def _owner(user_id: str | None, session_id: str) -> dict[str, str]:
    """Whose recipes to use: the account's, or else the browser's."""
    if user_id:
        return {"user_id": user_id}
    if not session_id:
        raise HTTPException(status_code=400, detail="session_id is required")
    return {"session_id": session_id}


@contextmanager
def _database(action: str) -> Iterator[DatabaseService]:
    try:
        yield get_database_service()
    except HTTPException:
        raise
    except Exception as exc:
        raise _database_error(action, exc) from exc


@router.post("/recipes/save", response_model=SavedRecipeResponse)
def save_recipe(request: SaveRecipeRequest, user_id: Visitor):
    """Save a recipe for an account or a browser."""
    owner = _owner(user_id, request.session_id)
    with _database("saving recipe") as db:
        data = db.save_recipe(owner, request.recipe.model_dump())
        if not data:
            raise HTTPException(status_code=500, detail="Failed to save recipe")
        return data


@router.get("/recipes/saved", response_model=list[SavedRecipeResponse])
def get_saved_recipes(user_id: Visitor, session_id: str = ""):
    """Get the saved recipes of an account or a browser."""
    owner = _owner(user_id, session_id)
    with _database("fetching saved recipes") as db:
        return db.get_saved_recipes(owner)


@router.post("/recipes/delete")
def delete_saved_recipe(request: DeleteRecipeRequest, user_id: Visitor):
    """Delete a saved recipe."""
    owner = _owner(user_id, request.session_id)
    with _database("deleting recipe") as db:
        if not db.delete_recipe(owner, str(request.recipe_id)):
            raise HTTPException(status_code=404, detail="Recipe not found or permission denied")
        return {"status": "success"}


# --------------------------------------------------------------------------
# Accounts
# --------------------------------------------------------------------------

def _rows(items: list[ShoppingItem]) -> list[dict]:
    return [item.model_dump(by_alias=True) for item in {i.id: i for i in items}.values()]


@router.post("/account/claim", response_model=ShoppingList)
def claim(request: ClaimRequest, user_id: Account):
    """Move a browser's recipes and list to the account, and return the whole list."""
    with _database("moving recipes to an account") as db:
        db.claim(user_id, request.session_id, _rows(request.items))
        return {"items": db.get_shopping(user_id)}


@router.delete("/account")
def delete_account(user_id: Account):
    """Delete the account with its recipes and list."""
    with _database("deleting an account") as db:
        db.delete_account(user_id)
        return {"status": "success"}


@router.get("/shopping", response_model=ShoppingList)
def get_shopping(user_id: Account):
    with _database("fetching a shopping list") as db:
        return {"items": db.get_shopping(user_id)}


@router.post("/shopping", response_model=ShoppingList)
def change_shopping(request: ShoppingChanges, user_id: Account):
    """Change only the items sent, so that two devices don't undo each other's work."""
    with _database("changing a shopping list") as db:
        db.change_shopping(user_id, _rows(request.items), request.removed)
        return {"items": db.get_shopping(user_id)}
