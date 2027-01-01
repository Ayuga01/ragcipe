"""Recipe generator node.

Uses the configured Gemini model to synthesise and polish a final set of
recipes from retrieved + web results, respecting the user's ingredients and
dietary profile.

Applies hard post-generation filtering so that ONLY recipes matching the
user's selected cuisines are returned.
"""

from __future__ import annotations

import json
import logging
import re

from langchain_core.messages import HumanMessage, SystemMessage

from app.agents.llm import ask, parse_json_list
from app.amounts import batch, scale_line
from app.cooking_time import fits_time, stored_time
from app.dietary import (
    cuisine_key,
    describe_needs,
    step_violations,
    target_cuisines,
    violations,
)
from app.ingredients import is_available
from app.models.state import RecipeGraphState

logger = logging.getLogger(__name__)

_SYSTEM_PROMPT = """You are a world-class chef and recipe curator.

Given:
1. A set of retrieved recipes from a recipe book knowledge base
2. Recipes found on the web
3. The user's available ingredients
4. The user's dietary profile (diet type, allergies, preferences, etc.)

CRITICAL CUISINE RULE:
- Look at the "cuisines" field in the dietary profile.
- If the user selected specific cuisines, you MUST ONLY output recipes that
  belong to those exact cuisines. Do NOT include recipes from any other
  cuisine — not even if they appear in the provided context.
- If a recipe from the context does not belong to the user's selected
  cuisines, SKIP it entirely.
- If cuisines is ["any"], you may include recipes from any cuisine.

RECIPE COUNT RULE:
- Include ALL recipes from the context that match the user's cuisine and
  dietary requirements. Do NOT arbitrarily drop or skip matching recipes.
- Aim to output at least 4-6 recipes. Include every valid recipe available.

Your job is to format and polish ONLY the recipes provided to you in the context
that match the user's selected cuisines.
DO NOT invent or generate any recipes that are not present in the provided context.
For the provided recipes, you must:
- Follow the FINAL CHECK at the end of the message exactly
- Adjust the spice level to the user's preference
- Output them clearly structured and easy to follow

For each recipe, output a JSON object with:
- "title": string
- "ingredients": list of ingredient strings (with quantities)
- "instructions": list of step-by-step strings
- "cook_time": string (e.g. "30 minutes")
- "difficulty": "easy" | "medium" | "hard"
- "servings": integer
- "cuisine": string (MUST be one of the user's selected cuisines)
- "dietary_tags": list of strings (e.g. ["vegetarian", "gluten-free"])
- "source": "recipe book" | "web" (Use "recipe book" if from the retrieved knowledge base, and "web" if from web search results)
- "book_recipe": integer N of the [Book Recipe N] it came from, or null if it came from the web
- "web_recipe": integer N of the [Web Recipe N] it came from, or null if it came from the book
- "missing_ingredients": list of ingredients required but NOT in the user's available set

Return ONLY a JSON array of recipe objects. No other text.
"""


def _filter_by_cuisine(
    recipes: list[dict],
    profile: dict,
) -> list[dict]:
    """Hard post-generation filter: drop any recipe whose cuisine
    doesn't match the user's selected cuisines.

    Uses **substring matching** so that LLM outputs like
    "Classic French", "Korean BBQ", or "Mexican-inspired" still match
    the user's selection of "french", "korean", or "mexican".
    """
    allowed = target_cuisines(profile)
    if not allowed:
        return recipes

    kept: list[dict] = []
    for recipe in recipes:
        recipe_cuisine = cuisine_key(recipe.get("cuisine"))
        if any(a in recipe_cuisine for a in allowed):
            kept.append(recipe)
        else:
            logger.info(
                "Post-filter dropped recipe '%s' (cuisine '%s' not in %s)",
                recipe.get("title", "?"),
                recipe_cuisine,
                allowed,
            )

    return kept


def _filter_by_diet(recipes: list[dict], profile: dict) -> list[dict]:
    """Drop recipes whose ingredients conflict with the dietary profile."""
    kept: list[dict] = []
    for recipe in recipes:
        ingredients = [str(i) for i in recipe.get("ingredients") or []]
        steps = [str(s) for s in recipe.get("instructions") or []]
        problems = violations(ingredients, profile) or step_violations(
            steps, ingredients, profile
        )
        if problems:
            logger.warning(
                "Dropped recipe '%s': %s", recipe.get("title", "?"), "; ".join(problems)
            )
        else:
            kept.append(recipe)
    return kept


_SMALL_BATCH = (
    "Baking goes wrong in tiny amounts, so this is the smallest batch that works well."
)


def _restore_facts(
    recipes: list[dict], retrieved: list[dict], web: list[dict], profile: dict
) -> None:
    """Take the source, time and servings from what we know, not from the model."""
    wanted = _servings(profile)
    book = {str(i): r for i, r in enumerate(retrieved, 1)}
    pages = {str(i): r for i, r in enumerate(web, 1)}
    web_servings = {_web_batch(r, wanted)[1] for r in web}
    for recipe in recipes:
        from_book = book.get(str(recipe.pop("book_recipe", None)))
        from_web = pages.get(str(recipe.pop("web_recipe", None)))
        recipe["source_url"] = ""
        if from_book:
            content = from_book.get("content", "")
            recipe["source"] = "recipe book"
            recipe["source_url"] = (from_book.get("metadata") or {}).get("source_url", "")
            recipe["cook_time"] = stored_time(content) or recipe.get("cook_time")
            recipe["servings"] = _book_batch(content, wanted)[1]
        elif from_web:
            recipe["source"] = "web"
            recipe["source_url"] = from_web.get("source_url", "")
            recipe["cook_time"] = from_web.get("cook_time") or recipe.get("cook_time")
            recipe["servings"] = _web_batch(from_web, wanted)[1]
        elif recipe.get("servings") not in web_servings:
            recipe["servings"] = wanted
        recipe["note"] = _SMALL_BATCH if recipe["servings"] > wanted else ""


def _filter_by_time(recipes: list[dict], profile: dict) -> list[dict]:
    """Drop recipes that take longer than the user has."""
    kept = [
        r for r in recipes
        if fits_time(
            r.get("cook_time") or "", [str(s) for s in r.get("instructions") or []], profile
        )
    ]
    if len(kept) < len(recipes):
        logger.info("Dropped %d recipes over the time limit.", len(recipes) - len(kept))
    return kept


def _servings(profile: dict) -> int:
    return profile.get("serving_size") or 2


def _steps_note(factor: float) -> str:
    if abs(factor - 1) < 0.01:
        return ""
    return (
        f"\nThe ingredient amounts above are already scaled. Any amounts inside the "
        f"steps are not: multiply those by {factor:.3g}."
    )


def _book_batch(content: str, wanted: int) -> tuple[float, int]:
    match = re.search(r"^servings: (\d+)", content, re.MULTILINE)
    if not match or not int(match[1]):
        return 1, wanted
    return batch(int(match[1]), wanted, re.findall(r"^- (.+)$", content, re.MULTILINE))


def _web_batch(recipe: dict, wanted: int) -> tuple[float, int]:
    match = re.search(r"\d+", str(recipe.get("servings") or ""))
    if not match or not int(match[0]):
        return 1, wanted
    return batch(int(match[0]), wanted, [str(i) for i in recipe.get("ingredients") or []])


def _scale_book_recipe(content: str, wanted: int) -> str:
    """Rewrite a book recipe's ingredient amounts for the servings wanted."""
    factor, servings = _book_batch(content, wanted)
    content = re.sub(r"^servings: \d+", f"servings: {servings}", content, flags=re.MULTILINE)
    content = re.sub(
        r"^- (.+)$", lambda m: "- " + scale_line(m[1], factor), content, flags=re.MULTILINE
    )
    return content + _steps_note(factor)


def _scale_web_recipe(recipe: dict, wanted: int) -> str:
    factor, servings = _web_batch(recipe, wanted)
    scaled = {
        **recipe,
        "servings": servings,
        "ingredients": [scale_line(str(i), factor) for i in recipe.get("ingredients") or []],
    }
    scaled.pop("source_url", None)  # added back afterwards, so the model can't change it
    return json.dumps(scaled, indent=2, ensure_ascii=False) + _steps_note(factor)


def _final_check(profile: dict) -> str:
    """Spell out what every recipe must satisfy; vague rules get missed."""
    lines = [
        "FINAL CHECK, for every recipe:",
        "- The ingredient amounts are already right for the servings stated. Copy them, and only "
        "tidy the wording, such as \"1 cups\", or write what a cook can measure, such as "
        "\"2 large eggs\" for \"1.9 eggs\".",
        "- Scale amounts inside the steps as noted under each recipe. Never scale times, "
        "temperatures or the sizes of cans, pans and pieces.",
        "- For part of an egg, give spoons of beaten egg, such as \"1 Tbsp beaten egg\" for "
        "\"¼ egg\" or \"2 Tbsp\" for \"½ egg\". Round other foods that can't be divided.",
        "- Copy each recipe's servings as stated.",
        "- Keep cook_time as stated.",
    ]
    if needs := describe_needs(profile):
        lines += [
            f"- {needs} Replace every conflicting ingredient with a safe one, in the "
            "ingredients, the steps and the title. If the dish cannot work without it, "
            "leave the recipe out.",
            "- Name the exact food to use, such as \"oat milk\" or \"applesauce\". Don't "
            "mention what it replaces.",
        ]
    return "\n".join(lines)


def recipe_generator_node(state: RecipeGraphState) -> dict:
    """Generate polished final recipes from all available sources."""
    ingredients: list[str] = state.get("user_ingredients") or []
    profile: dict = state.get("dietary_profile") or {}
    retrieved: list[dict] = state.get("retrieved_recipes") or []
    web: list[dict] = _filter_by_time(state.get("web_recipes") or [], profile)

    # Build context for the LLM
    context_parts: list[str] = []

    context_parts.append(f"Available ingredients: {', '.join(ingredients)}")
    context_parts.append(f"Dietary profile: {json.dumps(profile, indent=2)}")

    # Explicitly remind the LLM about cuisine restriction
    cuisines = sorted(target_cuisines(profile))
    if cuisines:
        context_parts.append(
            f"⚠️ IMPORTANT: The user ONLY wants recipes from these cuisines: "
            f"{', '.join(cuisines)}. Do NOT include recipes from any other cuisine."
        )

    if retrieved:
        context_parts.append("--- Retrieved recipes from knowledge base ---")
        for i, r in enumerate(retrieved, 1):
            content = _scale_book_recipe(r.get("content", str(r)), _servings(profile))
            context_parts.append(f"[Book Recipe {i}]\n{content}")

    if web:
        context_parts.append("--- Recipes from web search ---")
        for i, r in enumerate(web, 1):
            context_parts.append(f"[Web Recipe {i}]\n{_scale_web_recipe(r, _servings(profile))}")

    context_parts.append(_final_check(profile))

    if not retrieved and not web:
        logger.info("No recipes found in DB or Web. Aborting generation as per user preference.")
        return {
            "final_recipes": [],
            "missing_ingredients": [],
            "messages": [HumanMessage(content="No related recipes found.")],
        }

    try:
        reply = ask(
            [
                SystemMessage(content=_SYSTEM_PROMPT),
                HumanMessage(content="\n\n".join(context_parts)),
            ],
            as_json=True,
        )

        final_recipes = parse_json_list(reply)
        _restore_facts(final_recipes, retrieved, web, profile)

        # ── Hard post-generation cuisine filter ──
        final_recipes = _filter_by_cuisine(final_recipes, profile)
        final_recipes = _filter_by_diet(final_recipes, profile)
        final_recipes = _filter_by_time(final_recipes, profile)

        # Collect all missing ingredients across recipes
        all_missing: list[str] = []
        for recipe in final_recipes:
            recipe_missing = recipe.get("missing_ingredients") or []
            if not recipe_missing:
                # Auto-detect missing ingredients
                recipe_missing = [
                    ing
                    for ing in recipe.get("ingredients", [])
                    if not is_available(ing, ingredients)
                ]
                recipe["missing_ingredients"] = recipe_missing
            all_missing.extend(recipe_missing)

        # Deduplicate
        unique_missing = list(dict.fromkeys(all_missing))

        logger.info(
            "Generated %d recipes with %d missing ingredients.",
            len(final_recipes),
            len(unique_missing),
        )

        return {
            "final_recipes": final_recipes,
            "missing_ingredients": unique_missing,
            "messages": [
                HumanMessage(
                    content=(
                        f"Generated {len(final_recipes)} recipes. "
                        f"Missing ingredients: {', '.join(unique_missing) or 'none'}"
                    )
                ),
            ],
        }

    except Exception as exc:
        logger.error("Recipe generation failed: %s", exc, exc_info=True)
        return {
            "final_recipes": [],
            "missing_ingredients": [],
            "error": f"Recipe generation failed: {exc}",
            "messages": [HumanMessage(content=f"Recipe generation error: {exc}")],
        }
