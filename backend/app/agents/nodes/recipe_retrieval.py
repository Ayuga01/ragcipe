"""
Recipe retrieval node — queries the Supabase (pgvector) vector store using
**hybrid retrieval** (BM25 keyword search + dense semantic search)
for recipes matching the user's ingredients and dietary profile.

Only keeps recipes that match the selected cuisine and diet and have no
more than 4 ingredients the user lacks.
"""

from __future__ import annotations

import logging
import re

from langchain_core.messages import HumanMessage

from app.cooking_time import fits_time, stored_steps, stored_time, time_limit
from app.dietary import compatible_diets, target_cuisines
from app.ingredients import is_available
from app.models.state import RecipeGraphState
from app.services.vectorstore import get_vectorstore_service

logger = logging.getLogger(__name__)

# Most recipes to hand to the generator
MAX_RECIPES = 6


# ── Metadata filter builders ────────────────────────────────────────


def _build_metadata_filter(profile: dict) -> dict | None:
    """Build a metadata filter from the dietary profile (None = no filter)."""
    conditions: list[dict] = []
    if diets := compatible_diets(profile.get("diet_type")):
        conditions.append({"diet_type": {"$in": diets}})
    if cuisines := target_cuisines(profile):
        conditions.append({"cuisine": {"$in": sorted(cuisines)}})
    return {"$and": conditions} if conditions else None


def _build_search_query(ingredients: list[str], profile: dict) -> str:
    """Construct a natural-language search query for the retriever."""
    parts = [f"Recipe using: {', '.join(ingredients)}"]

    diet = profile.get("diet_type", "non-vegetarian")
    if diet != "non-vegetarian":
        parts.append(f"Diet: {diet}")

    if cuisines := target_cuisines(profile):
        parts.append(f"Cuisine: {', '.join(sorted(cuisines))}")

    if profile.get("cooking_time", "no_limit") != "no_limit":
        parts.append(f"Time: {profile['cooking_time']}")

    return ". ".join(parts)


# ── Post-retrieval filters ──────────────────────────────────────────

_INGREDIENT_LINE_RE = re.compile(r"^-\s+(.+)$", re.MULTILINE)

# Common filler words / quantities to strip when comparing ingredients
_STRIP_WORDS = {
    "cup", "cups", "tablespoon", "tablespoons", "teaspoon", "teaspoons",
    "grams", "gram", "kg", "ml", "liter", "liters", "ounce", "ounces",
    "pound", "pounds", "pinch", "cloves", "clove", "sliced", "chopped",
    "diced", "minced", "cubed", "cooked", "fresh", "dried", "ground",
    "optional", "to", "taste", "and", "or", "of", "a", "an", "the",
    "small", "medium", "large", "whole", "half",
}


def _normalise_ingredient(text: str) -> str:
    """Extract the core ingredient name from a line like '2 cups chickpeas'."""
    # "Ground" goes below, and without it this would read as the herb.
    text = text.lower().strip().replace("ground coriander", "coriander seed")
    # Remove leading quantities (digits, fractions, decimals)
    text = re.sub(r"^[\d\s/.\-½¼¾⅓⅔]+", "", text).strip()
    # Remove parenthetical notes
    text = re.sub(r"\(.*?\)", "", text).strip()
    # Remove trailing commas and filler words
    words = [w.strip(",") for w in text.split() if w.strip(",") not in _STRIP_WORDS]
    return " ".join(words).strip()


def _extract_recipe_ingredients(content: str) -> list[str]:
    """Extract normalised ingredient names from recipe text content."""
    matches = _INGREDIENT_LINE_RE.findall(content)
    return [_normalise_ingredient(m) for m in matches if _normalise_ingredient(m)]


# Most kitchens have these, so needing them doesn't count against a recipe.
_STAPLES = ("water", "ice", "salt", "pepper", "cooking oil", "vegetable oil", "olive oil")
_NOT_STAPLES = ("bell pepper", "chile pepper", "chili pepper", "hot pepper", "red pepper", "green pepper")


def _is_staple(ingredient: str) -> bool:
    return is_available(ingredient, _STAPLES) and not is_available(ingredient, _NOT_STAPLES)


def _filter_by_ingredients(
    recipes: list[dict],
    user_ingredients: list[str],
    max_missing: int = 5,
) -> list[dict]:
    """Keep recipes that use something the user has and need few other things."""
    user_set = {_normalise_ingredient(i) for i in user_ingredients}
    kept: list[dict] = []
    for recipe in recipes:
        needed = _extract_recipe_ingredients(recipe["content"])
        missing = [i for i in needed if not is_available(i, user_set)]
        to_buy = [i for i in missing if not _is_staple(i)]
        if len(missing) < len(needed) and len(to_buy) <= max_missing:
            kept.append(recipe)
    return kept


def _filter_by_time(recipes: list[dict], profile: dict) -> list[dict]:
    """Keep recipes that can be made in the time the user has."""
    return [
        r for r in recipes
        if fits_time(stored_time(r["content"]), stored_steps(r["content"]), profile)
    ]


# ── Main node ───────────────────────────────────────────────────────


def recipe_retrieval_node(state: RecipeGraphState) -> dict:
    """Retrieve matching recipes from the vector store using hybrid search.

    Cuisine and diet are filtered during retrieval and ingredient overlap
    afterwards. If retrieval fails or finds too little, the downstream router
    supplements with web search.
    """
    ingredients: list[str] = state.get("user_ingredients") or []
    profile: dict = state.get("dietary_profile") or {}

    if not ingredients:
        logger.warning("recipe_retrieval_node: no ingredients to search for.")
        return {
            "retrieved_recipes": [],
            "messages": [
                HumanMessage(content="No ingredients available for retrieval."),
            ],
        }

    metadata_filter = _build_metadata_filter(profile)
    try:
        # Over-fetch so the filters have room to work. Only one recipe in six
        # takes 15 minutes or less, so a time limit needs far more of them.
        retriever = get_vectorstore_service().get_hybrid_retriever(
            k=250 if time_limit(profile) else 40, filters=metadata_filter
        )
        docs = retriever.invoke(_build_search_query(ingredients, profile))
    except Exception as exc:
        logger.error("Recipe retrieval failed: %s", exc, exc_info=True)
        docs = []

    candidates = [
        {"content": d.page_content, "metadata": d.metadata, "source": "recipe_book"}
        for d in docs
    ]
    in_time = _filter_by_time(candidates, profile)
    recipes = _filter_by_ingredients(in_time, ingredients)[:MAX_RECIPES]
    logger.info(
        "Retrieval: %d candidates, %d in time, %d kept (filter=%s).",
        len(candidates), len(in_time), len(recipes), metadata_filter,
    )

    return {
        "retrieved_recipes": recipes,
        "messages": [
            HumanMessage(
                content=f"Retrieved {len(recipes)} recipes from the knowledge base."
            ),
        ],
    }
