"""Applying the model's changes to numbered lines.

Models are asked for changed lines only: repeating the rest costs money and
risks copying it wrongly.
"""

from __future__ import annotations

from typing import Any


def apply_changes(lines: list[str], changes: Any) -> list[str | None]:
    """Apply {line number: new text, or None to remove it}.

    Removed lines stay in the list as None, so that the numbers still fit. A
    number after the last line adds one.
    """
    edited: list[str | None] = list(lines)
    if not isinstance(changes, dict):
        return edited
    numbered = {int(n): text for n, text in changes.items() if str(n).isdecimal() and int(n) > 0}
    for number, text in sorted(numbered.items()):
        text = str(text).strip() if text is not None else None
        if number <= len(lines):
            edited[number - 1] = text or None
        elif text:
            edited.append(text)
    return edited
