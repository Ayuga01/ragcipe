"""
Swap finder — suggests what could replace the ingredients a cook is missing.

Runs when a recipe is opened, not during the search, as most of the recipes a
search finds are never opened.
"""

from __future__ import annotations

import logging

from langchain_core.messages import HumanMessage, SystemMessage

from app.agents.llm import ask, parse_json_list
from app.dietary import describe_needs, describe_preferences, violations
from app.ingredients import tokenise
from app.models.schemas import FindSwapsRequest

logger = logging.getLogger(__name__)

_SYSTEM_PROMPT = """You are a professional chef. A cook wants to make a recipe but
is missing some of its ingredients. Suggest a practical swap for each.

Rules:
- Never break the cook's diet, allergies or other needs.
- Suggest what a good cook would really use in that role in this dish. Prefer
  what the cook has only when it does the same job.
- Leave out an ingredient that has no good swap.
- Name one exact food, such as "oat milk" rather than "plant-based milk".

Return ONLY a JSON array with one object for each swap:
- "line": the number of the missing ingredient
- "substitute": the food to use instead
- "reason": why it works, and anything to watch for, in at most 15 words
"""


def _usable(swap: dict, original: str, profile: dict) -> bool:
    """Whether a swap names a food, changes something and suits the profile."""
    name = str(swap.get("substitute") or "").strip()
    if not name or set(tokenise(name)) <= set(tokenise(original)):
        return False
    if problems := violations([name], profile):
        logger.warning("Dropped swap: %s", "; ".join(problems))
        return False
    return True


def find_swaps(request: FindSwapsRequest) -> list[dict]:
    """Return [{"original", "substitute", "reason"}] for the missing ingredients."""
    recipe = request.recipe
    missing = recipe.missing_ingredients
    if not missing:
        return []
    profile = request.dietary_profile.model_dump()
    reply = ask(
        [
            SystemMessage(content=_SYSTEM_PROMPT),
            HumanMessage(
                content=(
                    f"Recipe: {recipe.title} ({recipe.cuisine or 'any cuisine'})\n"
                    "All its ingredients:\n" + "\n".join(f"- {i}" for i in recipe.ingredients)
                    + "\n\nMissing:\n"
                    + "\n".join(f"{n}. {line}" for n, line in enumerate(missing, 1))
                    + f"\n\nThe cook has: {', '.join(request.ingredients) or 'nothing else'}"
                    + f"\n\n{describe_needs(profile)} {describe_preferences(profile)}"
                )
            ),
        ],
        as_json=True,
    )

    numbered = {str(n): line for n, line in enumerate(missing, 1)}
    swaps = []
    for swap in parse_json_list(reply):
        original = numbered.get(str(swap.get("line")))
        if original and _usable(swap, original, profile):
            swaps.append({
                "original": original,
                "substitute": str(swap["substitute"]).strip(),
                "reason": str(swap.get("reason") or "").strip(),
            })
    logger.info("Found %d swaps for %d missing ingredients.", len(swaps), len(missing))
    return swaps
