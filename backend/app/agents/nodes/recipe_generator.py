"""Recipe generator node.

Fits the retrieved and web recipes to the user. The model only returns what has
to change in each recipe, by line number, and the code applies it. Copying whole
recipes would cost several times as much and risks copying them wrongly.

Afterwards, fixed rules drop anything that still conflicts with the user's
cuisines, diet or time.
"""

from __future__ import annotations

import json
import logging
import re
from typing import Any

from langchain_core.messages import HumanMessage, SystemMessage

from app.agents.edits import apply_changes
from app.agents.llm import ask, parse_json_list
from app.amounts import batch, scale_line
from app.cooking_time import fits_time, stored_steps, stored_time
from app.dietary import (
    cuisine_key,
    describe_needs,
    describe_preferences,
    step_violations,
    target_cuisines,
    violations,
)
from app.ingredients import is_available
from app.models.state import RecipeGraphState

logger = logging.getLogger(__name__)

_SYSTEM_PROMPT = """You are a careful chef who fits existing recipes to one cook.

You get the cook's ingredients and needs, and numbered recipes with numbered
lines. Go through every recipe and reply with ONLY what has to change. Lines you
don't mention are kept exactly as they are, so never repeat an unchanged line.

Return a JSON array with one object for each recipe you keep, in the order given:
- "recipe": its number
- "missing": the numbers of the ingredient lines the cook does not have. A line
  they have under another name or as a more general food is not missing.
- "dietary_tags": short list, such as ["vegetarian", "gluten-free"], true of the
  recipe after your changes
- "ingredients": object from line number to its new text, or null to remove it
- "steps": the same for the steps
- "title": only if it must change

Leave out "ingredients", "steps" or "title" when nothing changes there. To add a
line, use the next number after the last one.

Keep every recipe that suits the cook or can be made to. Leave a recipe out only
if it can't be.
"""

_HEAT = {
    "no_spice": "free of heat", "mild": "mild", "medium": "medium hot", "spicy": "spicy",
    "extra_spicy": "extra spicy",
}

_SMALL_BATCH = (
    "Baking goes wrong in tiny amounts, so this is the smallest batch that works well."
)


# --------------------------------------------------------------------------
# The recipes before the model sees them
# --------------------------------------------------------------------------


def _servings(profile: dict) -> int:
    return profile.get("serving_size") or 2


def _field(content: str, name: str) -> str:
    match = re.search(rf"^{name}: (.+)$", content, re.MULTILINE)
    return match[1].strip() if match else ""


def _scaled(recipe: dict, original_servings: Any, wanted: int) -> dict:
    """The recipe with its ingredients scaled, and ``factor`` for its steps."""
    factor, servings = 1.0, wanted
    match = re.search(r"\d+", str(original_servings or ""))
    if match and int(match[0]):
        factor, servings = batch(int(match[0]), wanted, recipe["ingredients"])
    return {
        **recipe,
        "ingredients": [scale_line(line, factor) for line in recipe["ingredients"]],
        "servings": servings,
        "note": _SMALL_BATCH if servings > wanted else "",
        "factor": factor,
    }


def _from_book(document: dict, wanted: int) -> dict:
    content, metadata = document.get("content", ""), document.get("metadata") or {}
    recipe = {
        "title": _field(content, "Recipe"),
        "ingredients": re.findall(r"^- (.+)$", content, re.MULTILINE),
        "instructions": stored_steps(content),
        "cook_time": stored_time(content),
        "difficulty": _field(content, "difficulty"),
        "cuisine": _field(content, "Cuisine"),
        "source": "recipe book",
        "source_url": metadata.get("source_url", ""),
    }
    return _scaled(recipe, _field(content, "servings"), wanted)


def _from_web(found: dict, wanted: int) -> dict:
    recipe = {
        "title": str(found.get("title") or ""),
        "ingredients": [str(i) for i in found.get("ingredients") or []],
        "instructions": [str(s) for s in found.get("instructions") or []],
        "cook_time": str(found.get("cook_time") or ""),
        "difficulty": str(found.get("difficulty") or ""),
        "cuisine": str(found.get("cuisine") or ""),
        "source": "web",
        "source_url": found.get("source_url", ""),
    }
    return _scaled(recipe, found.get("servings"), wanted)


def _numbered(lines: list[str]) -> str:
    return "\n".join(f"{n}. {line}" for n, line in enumerate(lines, 1))


def _conflicts(recipe: dict, profile: dict) -> str:
    """Point out the lines that break the rules, as the model misses some of them."""
    lines = [
        f"ingredient {n}" for n, line in enumerate(recipe["ingredients"], 1)
        if violations([line], profile)
    ] + [
        f"step {n}" for n, step in enumerate(recipe["instructions"], 1)
        if step_violations([step], [], profile)
    ]
    return f"\nThese lines break the cook's needs: {', '.join(lines)}." if lines else ""


def _describe(number: int, recipe: dict, profile: dict) -> str:
    """One recipe as the model sees it."""
    steps_note = ""
    if abs(recipe["factor"] - 1) >= 0.01:
        steps_note = (
            f"\n(The ingredients are already scaled, the steps are not: multiply any "
            f"amounts of food in the steps by {recipe['factor']:.3g}.)"
        )
    return (
        f"[Recipe {number}] {recipe['title']}\n"
        f"{recipe['cuisine']}, {recipe['cook_time']}, serves {recipe['servings']}\n"
        f"Ingredients:\n{_numbered(recipe['ingredients'])}\n"
        f"Steps:\n{_numbered(recipe['instructions'])}{steps_note}{_conflicts(recipe, profile)}"
    )


def _rules(profile: dict) -> str:
    """Spell out what may and must change; vague rules get missed."""
    lines = [
        "WHAT TO CHANGE, in every recipe:",
        "- Ingredient lines a cook can't measure or that read wrongly after scaling, such as "
        "\"2 large eggs\" for \"1.9 large eggs\" or \"1 cup milk\" for \"1 cups milk\". For part "
        "of an egg, give spoons of beaten egg, such as \"1 Tbsp beaten egg\" for \"¼ egg\" or "
        "\"2 Tbsp\" for \"½ egg\". Round other foods that can't be divided. Otherwise the amounts "
        "are right: leave them alone.",
        "- Steps with an amount of food that has to be multiplied, as noted under the recipe. "
        "Never scale times, temperatures or the sizes of cans, pans and pieces.",
    ]
    spice = profile.get("spice_level") or "medium"
    if spice != "no_preference":
        lines.append(
            f"- The amount of chilli and hot spices, if the dish isn't already {_HEAT.get(spice, spice)}."
        )
    if needs := describe_needs(profile):
        lines += [
            f"- {needs} Replace every conflicting ingredient with a safe one in its ingredient "
            "line, in EVERY step that names it and in the title. Check each step for it. If the "
            "dish can't work without it, leave the recipe out. Lines already found to conflict are "
            "listed under each recipe; there may be others.",
            "- Name the exact food to use, such as \"oat milk\" or \"applesauce\". Don't mention "
            "what it replaces.",
        ]
    if preferences := describe_preferences(profile):
        lines.append(
            f"- {preferences} Follow these where a small change to the dish is enough, and leave "
            "a recipe out if it plainly goes against them. They never override the needs above."
        )
    lines.append("Change nothing else.")
    return "\n".join(lines)


# --------------------------------------------------------------------------
# The model's changes
# --------------------------------------------------------------------------


def _apply(original: dict, reply: dict) -> dict:
    """The original recipe with the model's changes."""
    ingredients = apply_changes(original["ingredients"], reply.get("ingredients"))
    missing = {str(n) for n in reply.get("missing") or []}
    tags = reply.get("dietary_tags")
    recipe = {
        **original,
        "title": str(reply.get("title") or original["title"]),
        "ingredients": [line for line in ingredients if line],
        "instructions": [s for s in apply_changes(original["instructions"], reply.get("steps")) if s],
        "dietary_tags": [str(t) for t in tags] if isinstance(tags, list) else [],
        "missing_ingredients": [
            line for n, line in enumerate(ingredients, 1) if line and str(n) in missing
        ],
    }
    del recipe["factor"]
    return recipe


# --------------------------------------------------------------------------
# Rules the result has to pass
# --------------------------------------------------------------------------


def _filter_by_cuisine(recipes: list[dict], profile: dict) -> list[dict]:
    """Drop recipes from other cuisines. "Classic French" still counts as French."""
    allowed = target_cuisines(profile)
    if not allowed:
        return recipes
    kept = [r for r in recipes if any(a in cuisine_key(r.get("cuisine")) for a in allowed)]
    if len(kept) < len(recipes):
        logger.info("Dropped %d recipes from other cuisines.", len(recipes) - len(kept))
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


# --------------------------------------------------------------------------
# Node
# --------------------------------------------------------------------------


def recipe_generator_node(state: RecipeGraphState) -> dict:
    """Fit the recipes found to the user."""
    available: list[str] = state.get("user_ingredients") or []
    profile: dict = state.get("dietary_profile") or {}
    wanted = _servings(profile)

    found = [_from_book(r, wanted) for r in state.get("retrieved_recipes") or []]
    found += [_from_web(r, wanted) for r in state.get("web_recipes") or []]
    # Don't pay for recipes that can't be shown.
    found = _filter_by_time(_filter_by_cuisine(found, profile), profile)
    found = [r for r in found if r["title"] and r["ingredients"] and r["instructions"]]
    if not found:
        logger.info("No recipes found in the book or on the web.")
        return {
            "final_recipes": [],
            "missing_ingredients": [],
            "messages": [HumanMessage(content="No related recipes found.")],
        }

    context = [
        f"The cook has: {', '.join(available)}",
        *(_describe(number, recipe, profile) for number, recipe in enumerate(found, 1)),
        _rules(profile),
    ]
    try:
        reply = ask(
            [
                SystemMessage(content=_SYSTEM_PROMPT),
                HumanMessage(content="\n\n".join(context)),
            ],
            as_json=True,
            # More thinking doubled the cost in tests and made the recipes no better.
            thinking="minimal",
        )

        numbered = {str(n): recipe for n, recipe in enumerate(found, 1)}
        recipes: list[dict] = []
        for changes in parse_json_list(reply):
            # Each recipe once, and none the model made up.
            if original := numbered.pop(str(changes.get("recipe")), None):
                recipes.append(_apply(original, changes))

        recipes = _filter_by_diet(recipes, profile)
        recipes = _filter_by_time(recipes, profile)

        for recipe in recipes:
            if not recipe["missing_ingredients"]:
                recipe["missing_ingredients"] = [
                    line for line in recipe["ingredients"] if not is_available(line, available)
                ]
        missing = list(dict.fromkeys(m for r in recipes for m in r["missing_ingredients"]))
        logger.info(
            "Generated %d recipes with %d missing ingredients.", len(recipes), len(missing)
        )
        return {
            "final_recipes": recipes,
            "missing_ingredients": missing,
            "messages": [HumanMessage(content=f"Generated {len(recipes)} recipes.")],
        }

    except Exception as exc:
        logger.error("Recipe generation failed: %s", exc, exc_info=True)
        return {
            "final_recipes": [],
            "missing_ingredients": [],
            "error": f"Recipe generation failed: {exc}",
            "messages": [HumanMessage(content=f"Recipe generation error: {exc}")],
        }
