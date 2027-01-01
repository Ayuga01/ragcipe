"""
Method adapter — rewrites a recipe's steps for the swaps the cook has chosen.

Replacing the name alone is not enough: steps use short names ("the oil"), and
a swap can need another amount, preparation or cooking time.
"""

from __future__ import annotations

import json
import logging

from langchain_core.messages import HumanMessage, SystemMessage

from app.agents.edits import apply_changes
from app.agents.llm import ask
from app.dietary import describe_needs, step_violations, violations
from app.models.schemas import AdaptMethodRequest

logger = logging.getLogger(__name__)

_SYSTEM_PROMPT = """You are a professional chef. A cook is swapping some
ingredients in a recipe. Rewrite the method so they know exactly what to do with
the new ingredients.

Rules:
- Return only the steps that the swaps change. The others stay as they are.
- Keep the steps in order, and never add, join, split or remove one.
- Steps often use a short name for an ingredient, such as "the oil" or "peas", or
  none at all, such as "add everything else". Find every place a swapped
  ingredient is used, and name the new one there.
- Say what to do with the new ingredient: how to prepare it, when to add it, and
  any change to the heat or the time. Change times and signs of doneness that no
  longer fit.
- Raw meat, poultry, fish and eggs, and dried beans, must be cooked until safe.
  Say how to tell.
- Don't mention the old ingredient. If the recipe still uses the same food from
  another ingredient line, leave that alone.
- Don't add any other ingredient.
- Keep the steps short and plain.

Reply with a JSON object with two keys:
- "amounts": one string for each swap, in the order given, with the amount and
  preparation of the new ingredient, such as "2 small shallots, finely chopped".
- "steps": an object from the number of each changed step to its new text.
"""


class AdaptError(Exception):
    """The model's answer can't be used."""


def adapt_method(request: AdaptMethodRequest) -> dict[str, list[str]]:
    """Return the new amounts and steps, or raise if they can't be trusted."""
    recipe = request.recipe
    profile = request.dietary_profile.model_dump()
    swaps = "\n".join(f"- {s.ingredient} -> {s.substitute}" for s in request.swaps)
    steps = "\n".join(f"{i}. {step}" for i, step in enumerate(recipe.instructions, 1))
    reply = ask(
        [
            SystemMessage(content=_SYSTEM_PROMPT),
            HumanMessage(
                content=(
                    f"Recipe: {recipe.title}, serves {recipe.servings}\n\n"
                    "Ingredients:\n" + "\n".join(f"- {i}" for i in recipe.ingredients)
                    + f"\n\nMethod ({len(recipe.instructions)} steps):\n{steps}\n\n"
                    f"Swaps (old -> new):\n{swaps}\n\n{describe_needs(profile)}"
                )
            ),
        ],
        as_json=True,
    )

    try:
        data = json.loads(reply)
        amounts = [str(a).strip() for a in data["amounts"]]
        instructions = apply_changes(recipe.instructions, data["steps"])
    except (ValueError, KeyError, TypeError) as exc:
        raise AdaptError("unreadable reply") from exc

    # The page keeps the cook's place by step number, so the count must match.
    if len(instructions) != len(recipe.instructions) or not all(instructions):
        raise AdaptError(f"{len(instructions)} steps for {len(recipe.instructions)}")
    if len(amounts) != len(request.swaps) or not all(amounts):
        raise AdaptError(f"{len(amounts)} amounts for {len(request.swaps)} swaps")

    swapped = {s.ingredient for s in request.swaps}
    kept = [i for i in recipe.ingredients if i not in swapped]
    # Only what the rewrite brought in: the cook has already seen the rest.
    changed = [s for s in instructions if s not in recipe.instructions]
    if problems := violations(amounts, profile) or step_violations(
        changed, kept + amounts, profile
    ):
        raise AdaptError("; ".join(problems))
    return {"amounts": amounts, "instructions": instructions}
