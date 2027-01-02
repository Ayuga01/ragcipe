"""
Input parser node — normalises, deduplicates, and merges ingredient
lists from both image detection and explicit user input.
"""

from __future__ import annotations

import logging
import re

from langchain_core.messages import HumanMessage

from app.food_names import usual_names
from app.ingredients import fold, singularise
from app.models.state import RecipeGraphState

logger = logging.getLogger(__name__)


def _normalise(name: str) -> str:
    """Lowercase, strip whitespace / punctuation, singularise, and use the usual name."""
    words = re.sub(r"[^a-z\s]", "", fold(name).replace("-", " ")).split()
    if words:
        words[-1] = singularise(words[-1])
    return " ".join(usual_names(words))


def input_parser_node(state: RecipeGraphState) -> dict:
    """Merge detected + user ingredients, apply dietary filters.

    Returns a state update with a deduplicated ``user_ingredients``
    list and an informational message.
    """
    detected: list[str] = state.get("detected_ingredients") or []
    user: list[str] = state.get("user_ingredients") or []
    profile: dict = state.get("dietary_profile") or {}

    # Normalise everything
    normalised: set[str] = set()
    for item in detected + user:
        normed = _normalise(item)
        if normed:
            normalised.add(normed)

    # Remove disliked ingredients
    disliked = {_normalise(d) for d in profile.get("disliked_ingredients", []) if d}
    filtered = sorted(normalised - disliked)

    logger.info(
        "InputParser: %d detected + %d user → %d merged (%d disliked removed).",
        len(detected),
        len(user),
        len(filtered),
        len(normalised) - len(filtered),
    )

    return {
        "user_ingredients": filtered,
        "messages": [
            HumanMessage(
                content=(
                    f"Merged ingredients ({len(filtered)}): {', '.join(filtered)}"
                )
            ),
        ],
    }
