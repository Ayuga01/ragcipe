"""Reading cooking times, and checking them against the user's limit."""

from __future__ import annotations

import re

_LIMITS = {"under_15_min": 15, "under_30_min": 30, "under_60_min": 60}

_TIME_RE = re.compile(
    r"(\d+(?:\.\d+)?)(?:\s*(?:-|–|to|or)\s*(\d+(?:\.\d+)?))?\s*(?:more\s+)?"
    r"(days?|hours?|hrs?|h|minutes?|mins?|m)\b",
    re.IGNORECASE,
)
_MINUTES = {"d": 24 * 60, "h": 60, "m": 1}


def _times(text: str) -> list[float]:
    """Every length of time in the text, in minutes. Ranges count their start."""
    return [float(low) * _MINUTES[unit[0].lower()] for low, _, unit in _TIME_RE.findall(text)]


def time_limit(profile: dict) -> int | None:
    """The most minutes the user wants to spend, or None for any length."""
    return _LIMITS.get(profile.get("cooking_time") or "")


def stored_time(content: str) -> str:
    """The cooking time written in a recipe book document."""
    match = re.search(r"^cook_time: (.+)$", content, re.MULTILINE)
    return match[1].strip() if match else ""


def stored_steps(content: str) -> list[str]:
    """The steps written in a recipe book document."""
    return re.findall(r"^\d+\. (.+)$", content, re.MULTILINE)


def fits_time(cook_time: str, steps: list[str], profile: dict) -> bool:
    """Whether a recipe can be made within the user's limit.

    The steps are checked too: some recipes say 30 minutes and leave out a
    marinade of 24 hours.
    """
    limit = time_limit(profile)
    if limit is None:
        return True
    stated = _times(str(cook_time))
    if not stated or sum(stated) > limit:
        return False
    text = " ".join(steps)
    waits = _times(text)
    if re.search(r"\bovernight\b", text, re.IGNORECASE) or max(waits, default=0) > limit:
        return False
    # Steps can overlap, so their total only counts when it is far over.
    return sum(waits) <= limit * 1.5
