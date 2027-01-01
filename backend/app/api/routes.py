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
from collections.abc import AsyncIterator, Callable
from pathlib import Path
from typing import Any

import httpx
from fastapi import APIRouter, Depends, File, Header, HTTPException, Request, UploadFile
from fastapi.responses import StreamingResponse

from app.agents.graph import run_recipe_graph
from app.agents.nodes.image_analysis import image_analysis_node
from app.config import settings
from app.limits import limiter
from app.models.schemas import (
    AdaptMethodRequest,
    AdaptMethodResponse,
    DetectIngredientsRequest,
    DetectIngredientsResponse,
    GenerateRecipesRequest,
    GenerateRecipesResponse,
    Recipe,
    RecipeChatRequest,
    RecipeChatResponse,
    SaveRecipeRequest,
    SavedRecipeResponse,
    DeleteRecipeRequest,
)
from app.agents.nodes.method_adapter import adapt_method
from app.agents.nodes.recipe_chat import recipe_chat_agent
from app.services.ingestion import IngestionService
from app.services.vectorstore import get_vectorstore_service
from app.services.database import get_database_service

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api", tags=["recipes"])

# Allowed upload extensions for recipe ingestion
_ALLOWED_EXTENSIONS = {"pdf", "txt", "json", "csv"}


def _ingredient_key(value: str) -> str:
    """Normalise ingredient text for loose matching."""
    return re.sub(r"[^a-z0-9\s]", "", value.lower()).strip()


def _ingredients_match(left: str, right: str) -> bool:
    """Return True when two ingredient descriptions likely refer to the same item."""
    left_key = _ingredient_key(left)
    right_key = _ingredient_key(right)
    if not left_key or not right_key:
        return False
    return left_key == right_key or left_key in right_key or right_key in left_key


def _attach_substitutions_to_recipes(
    recipes: list[dict],
    substitutions: list[dict],
) -> list[dict]:
    """Attach graph-level substitution suggestions to the recipes that need them."""
    if not substitutions:
        return recipes

    for recipe in recipes:
        missing = recipe.get("missing_ingredients") or []
        recipe_substitutions = list(recipe.get("substitutions") or [])
        if not missing:
            recipe["substitutions"] = recipe_substitutions
            continue

        seen = {
            (
                _ingredient_key(str(sub.get("original", ""))),
                _ingredient_key(str(sub.get("substitute", sub.get("name", "")))),
            )
            for sub in recipe_substitutions
        }

        for sub in substitutions:
            original = str(sub.get("original", ""))
            if not any(_ingredients_match(original, item) for item in missing):
                continue

            key = (
                _ingredient_key(original),
                _ingredient_key(str(sub.get("substitute", sub.get("name", "")))),
            )
            if key in seen:
                continue

            recipe_substitutions.append(sub)
            seen.add(key)

        recipe["substitutions"] = recipe_substitutions

    return recipes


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
    """Log a saved-recipes failure and return a readable error."""
    logger.error("Error %s: %s", action, exc)
    if isinstance(exc, (httpx.TransportError, ValueError)):
        return HTTPException(
            status_code=503,
            detail="Saved recipes are unavailable: the database can't be reached.",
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
    limiter.charge("search", http_request)

    if _PROGRESS_TYPE in http_request.headers.get("accept", ""):
        return StreamingResponse(
            _search_with_progress(request),
            media_type=_PROGRESS_TYPE,
            # Keep proxies from holding the lines back.
            headers={"Cache-Control": "no-cache, no-transform", "X-Accel-Buffering": "no"},
        )
    return await _search(request)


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

    # A failed side step (image, web search, substitutions) only matters if it
    # left us with nothing to return.
    if result.get("error") and not result.get("final_recipes"):
        raise HTTPException(status_code=502, detail=result["error"])

    # Convert raw recipe dicts → validated Recipe models
    raw_recipes: list[dict] = result.get("final_recipes") or []
    raw_recipes = _attach_substitutions_to_recipes(
        raw_recipes,
        result.get("substitutions") or [],
    )
    recipes: list[Recipe] = []
    for r in raw_recipes:
        try:
            recipes.append(
                _to_recipe(r)
            )
        except Exception as exc:
            logger.warning("Skipping invalid recipe: %s", exc)

    return GenerateRecipesResponse(
        recipes=recipes,
        detected_ingredients=result.get("detected_ingredients", []),
    )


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
# Method for swapped ingredients
# --------------------------------------------------------------------------


@router.post("/adapt-method", response_model=AdaptMethodResponse)
def adapt_method_for_swaps(request: AdaptMethodRequest, http_request: Request):
    """Rewrite a recipe's steps for the swaps the cook has chosen."""
    limiter.charge("method", http_request)
    try:
        return adapt_method(request)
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

@router.post("/recipes/save", response_model=SavedRecipeResponse)
def save_recipe(request: SaveRecipeRequest):
    """Save a recipe for a user session."""
    try:
        db = get_database_service()
        data = db.save_recipe(request.session_id, request.recipe.model_dump())
        if not data:
            raise HTTPException(status_code=500, detail="Failed to save recipe")
        return SavedRecipeResponse(**data)
    except HTTPException:
        raise
    except Exception as exc:
        raise _database_error("saving recipe", exc) from exc

@router.get("/recipes/saved", response_model=list[SavedRecipeResponse])
def get_saved_recipes(session_id: str):
    """Get all saved recipes for a user session."""
    if not session_id:
        raise HTTPException(status_code=400, detail="session_id is required")
    try:
        db = get_database_service()
        records = db.get_saved_recipes(session_id)
        return [SavedRecipeResponse(**r) for r in records]
    except Exception as exc:
        raise _database_error("fetching saved recipes", exc) from exc

@router.post("/recipes/delete")
def delete_saved_recipe(request: DeleteRecipeRequest):
    """Delete a saved recipe."""
    try:
        db = get_database_service()
        success = db.delete_recipe(request.session_id, request.recipe_id)
        if not success:
            raise HTTPException(status_code=404, detail="Recipe not found or permission denied")
        return {"status": "success"}
    except HTTPException:
        raise
    except Exception as exc:
        raise _database_error("deleting recipe", exc) from exc
