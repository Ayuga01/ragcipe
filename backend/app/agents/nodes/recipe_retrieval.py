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
    text = text.lower().strip()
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


def _count_missing_ingredients(
    recipe_ingredients: list[str],
    user_ingredients: set[str],
) -> int:
    """Count how many recipe ingredients are NOT in the user's available set.

    Compares whole words; see ``is_available``.
    """
    return sum(
        not is_available(ri, user_ingredients) for ri in recipe_ingredients
    )


def _filter_by_ingredients(
    recipes: list[dict],
    user_ingredients: list[str],
    max_missing: int = 4,
) -> list[dict]:
    """Drop recipes needing more than ``max_missing`` ingredients the user lacks."""
    user_set = {_normalise_ingredient(i) for i in user_ingredients}
    return [
        recipe
        for recipe in recipes
        if _count_missing_ingredients(
            _extract_recipe_ingredients(recipe["content"]), user_set
        )
        <= max_missing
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
        # Over-fetch so the ingredient filter has room to work.
        retriever = get_vectorstore_service().get_hybrid_retriever(
            k=40, filters=metadata_filter
        )
        docs = retriever.invoke(_build_search_query(ingredients, profile))
    except Exception as exc:
        logger.error("Recipe retrieval failed: %s", exc, exc_info=True)
        docs = []

    candidates = [
        {"content": d.page_content, "metadata": d.metadata, "source": "recipe_book"}
        for d in docs
    ]
    recipes = _filter_by_ingredients(candidates, ingredients)[:MAX_RECIPES]
    logger.info(
        "Retrieval: %d candidates, %d kept (filter=%s).",
        len(candidates), len(recipes), metadata_filter,
    )

    return {
        "retrieved_recipes": recipes,
        "messages": [
            HumanMessage(
                content=f"Retrieved {len(recipes)} recipes from the knowledge base."
            ),
        ],
    }
