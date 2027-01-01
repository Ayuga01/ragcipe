"""
Web search node — uses Tavily to find recipes on the internet,
then structures the results with the configured Gemini model.
"""

from __future__ import annotations

import logging
import re

from langchain_community.tools.tavily_search import TavilySearchResults
from langchain_core.messages import HumanMessage, SystemMessage

from app.agents.llm import ask, parse_json_list
from app.config import settings
from app.dietary import target_cuisines
from app.models.state import RecipeGraphState

logger = logging.getLogger(__name__)

_STRUCTURE_PROMPT = """You are a recipe data extraction assistant.
Given raw web search results about recipes, extract structured recipe data.

IMPORTANT: Extract as many DISTINCT recipes as possible — aim for at least
5 different recipes. Each web result may contain one or more recipes; extract
them all. If multiple results describe the same dish, keep only the most
detailed version.

Return a JSON array where each recipe has:
- "title": recipe name
- "ingredients": list of ingredient strings (with quantities)
- "instructions": list of step-by-step strings
- "cook_time": total time from start to finish, including marinating, chilling and
  baking, such as "1 hour 20 minutes"
- "difficulty": "easy", "medium", or "hard"
- "servings": integer
- "cuisine": cuisine type
- "dietary_tags": list of tags like "vegetarian", "gluten-free", etc.
- "page": integer N of the [Page N] the recipe came from
- "source": "web"

If a field cannot be determined from the source, use a reasonable default.
Return ONLY the JSON array, no other text.
"""


def _build_search_query(ingredients: list[str], profile: dict) -> str:
    """Build a rich search query for Tavily."""
    parts = [f"recipe with {', '.join(ingredients[:8])}"]

    diet = profile.get("diet_type", "non-vegetarian")
    if diet != "non-vegetarian":
        parts.append(diet.replace("_", " "))

    if cuisines := target_cuisines(profile):
        parts.append(f"{', '.join(sorted(cuisines))} cuisine")

    protein = profile.get("protein_preference", "no_preference")
    if protein != "no_preference":
        parts.append(protein.replace("_", " "))

    spice = profile.get("spice_level", "medium")
    if spice not in ("medium", "no_preference"):
        parts.append(f"{spice} spice")

    cooking_time = profile.get("cooking_time", "no_limit")
    if cooking_time != "no_limit":
        parts.append(cooking_time.replace("_", " "))

    return " ".join(parts)


def _words(text: str) -> set[str]:
    return set(re.findall(r"[^\W\d_]{4,}", text.lower()))


def _add_links(recipes: list[dict], pages: list[dict]) -> None:
    """Link each recipe to its page. The model only gives the page's number."""
    page_words = [_words(f"{p.get('title', '')} {p.get('content', '')}") for p in pages]
    for recipe in recipes:
        number = str(recipe.pop("page", None))
        recipe["source_url"] = ""
        if not number.isdecimal() or not 1 <= int(number) <= len(pages):
            continue
        # A wrong number must not credit the wrong site, so most of the recipe's
        # own words have to be on the page, and no other page may have more.
        words = _words(" ".join(str(i) for i in recipe.get("ingredients") or []))
        found = [len(words & on_page) for on_page in page_words]
        here = found[int(number) - 1]
        url = str(pages[int(number) - 1].get("url") or "")
        if here * 2 > len(words) and here == max(found) and url.startswith(("https://", "http://")):
            recipe["source_url"] = url


def web_search_node(state: RecipeGraphState) -> dict:
    """Search the web for recipes and structure results via the configured model."""
    ingredients: list[str] = state.get("user_ingredients") or []
    profile: dict = state.get("dietary_profile") or {}

    if not ingredients:
        return {
            "web_recipes": [],
            "messages": [
                HumanMessage(content="No ingredients for web search."),
            ],
        }

    if not settings.TAVILY_API_KEY:
        logger.info("Tavily API key not configured — skipping web search.")
        return {
            "web_recipes": [],
            "messages": [
                HumanMessage(content="Web search skipped because Tavily is not configured."),
            ],
        }

    query = _build_search_query(ingredients, profile)
    logger.info("Tavily search query: %s", query)

    try:
        search_tool = TavilySearchResults(
            max_results=8,
            search_depth="advanced",
            tavily_api_key=settings.TAVILY_API_KEY,
        )
        raw_results = search_tool.invoke(query)

        if not raw_results:
            return {
                "web_recipes": [],
                "messages": [HumanMessage(content="Web search returned no results.")],
            }

        pages = [r for r in raw_results if isinstance(r, dict)]
        results_text = "\n\n".join(
            f"[Page {i}]\nTitle: {r.get('title', 'N/A')}\nContent: {r.get('content', '')}"
            for i, r in enumerate(pages, 1)
        )

        reply = ask(
            [
                SystemMessage(content=_STRUCTURE_PROMPT),
                HumanMessage(
                    content=f"Structure these web results into recipes:\n\n{results_text}"
                ),
            ],
            fast=True,
            as_json=True,
        )

        web_recipes = parse_json_list(reply)
        _add_links(web_recipes, pages)
        logger.info("Structured %d web recipes.", len(web_recipes))

        return {
            "web_recipes": web_recipes,
            "messages": [
                HumanMessage(
                    content=f"Found {len(web_recipes)} recipes from web search."
                ),
            ],
        }

    except Exception as exc:
        logger.error("Web search failed: %s", exc, exc_info=True)
        return {
            "web_recipes": [],
            "error": f"Web search failed: {exc}",
            "messages": [HumanMessage(content=f"Web search error: {exc}")],
        }
