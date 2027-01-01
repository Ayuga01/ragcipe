"""
Scaling ingredient amounts to the number of servings the user wants.

This is done here rather than by the model, which sometimes gets it wrong.
"""

from __future__ import annotations

import math
import re

_GLYPHS = {
    "¼": 1 / 4, "½": 1 / 2, "¾": 3 / 4, "⅓": 1 / 3, "⅔": 2 / 3, "⅛": 1 / 8,
    "⅜": 3 / 8, "⅝": 5 / 8, "⅞": 7 / 8, "⅕": 1 / 5, "⅖": 2 / 5, "⅙": 1 / 6,
}
_WRITTEN = [(0, "")] + sorted(
    (v, g) for g, v in _GLYPHS.items() if g not in "⅕⅖⅜⅝⅞"
) + [(1, "")]

_G = "".join(_GLYPHS)
_NUMBER = rf"(?:\d+\s+\d+/\d+|\d+/\d+|\d+\s*[{_G}]|[{_G}]|\d+(?:[.,]\d+)?)"
_RANGE = rf"{_NUMBER}(?:\s*(?:-|–|—|to|or)\s*{_NUMBER})?"
_UNIT = (
    r"(?:cups?|tbsps?|tablespoons?|tsps?|teaspoons?|g|grams?|kg|kilograms?|mg|ml|mL|cl|dl|l|L|"
    r"lit(?:er|re)s?|fl\.? ?oz|oz|ounces?|lbs?|pounds?|pints?|quarts?|gallons?|sticks?)\b"
)
# In "1 can (400 g)" the weight is the size of the can, which stays the same.
_CONTAINER_RE = re.compile(
    r"\b(?:can|tin|jar|package|packet|pkg|pack|bag|box|bottle|carton|envelope|tub|sachet|block|"
    r"container)s?\b|\beach\b",
    re.IGNORECASE,
)
# "1-inch piece", "80% lean" and "9x13" are sizes, not amounts.
_SIZE = r"(?!\s*-?\s*(?:inch|in\.|cm|mm|centimet|[\"”″%°×x]\s?\d?))"
_LEADING_RE = re.compile(
    rf"^(\s*(?:about|approx\.?|approximately|around|[a-z ,]*\b(?:juice|zest|peel|rind)\b[a-z ]*\b(?:of|from))?\s*)({_RANGE})(?![\d/]){_SIZE}",
    re.IGNORECASE,
)
# Not the 2 in "1/2", but the 2.2 in "1 kg/2.2 lb".
_MEASURED_RE = re.compile(rf"(?<![\d.,{_G}])(?<!\d/)({_RANGE})(\s*-?\s*)(?={_UNIT})", re.IGNORECASE)
# "1 large or 2 small onions"
_OTHERWISE_RE = re.compile(rf"(\bor\s+)({_NUMBER})(?![\d/]){_SIZE}(?!\s*-?\s*{_UNIT})", re.IGNORECASE)
_METRIC_RE = re.compile(r"\s*-?\s*(?:g|grams?|mg|ml|cl)\b", re.IGNORECASE)


def _value(text: str) -> float:
    text = text.strip().replace(",", ".")
    total = 0.0
    for glyph, value in _GLYPHS.items():
        if glyph in text:
            total += value
            text = text.replace(glyph, " ")
    for part in text.split():
        if "/" in part:
            top, bottom = part.split("/")
            total += float(top) / float(bottom) if float(bottom) else 0
        else:
            total += float(part)
    return total


def _written(value: float, metric: bool, tolerance: float = 0.15) -> str:
    """Write an amount the way a recipe would: 250, 2 ½ or 0.06."""
    if metric and value >= 10:
        return str(round(value / 5) * 5 if value >= 50 else round(value))
    if value >= 10:
        return str(round(value))
    whole = int(value)
    nearest, glyph = min(_WRITTEN, key=lambda item: abs(item[0] - (value - whole)))
    if nearest == 1:
        whole, glyph = whole + 1, ""
    written = whole + (nearest if nearest < 1 else 0)
    # A fraction that is too far out would change the recipe, so use decimals.
    if not written or abs(written - value) / value > tolerance:
        return f"{value:.2g}"
    return f"{whole or ''} {glyph}".strip()


def _scaled(amount: str, factor: float, metric: bool) -> str:
    numbers = re.findall(_NUMBER, amount)
    between = re.split(_NUMBER, amount)
    return between[0] + "".join(
        _written(_value(number) * factor, metric) + rest
        for number, rest in zip(numbers, between[1:])
    )


_SPOONS_RE = re.compile(
    rf"(?<![\d/.,{_G}–-])({_NUMBER})\s*(cups?|tbsps?|tablespoons?|tsps?|teaspoons?)\b(?!\s*(?:-|–|to)\s*\d)",
    re.IGNORECASE,
)


def _spoons(match: re.Match) -> str:
    """Change a measure too small for its cup or spoon: 0.05 cup is ¾ tbsp."""
    value, unit = _value(match[1]), match[2].lower()
    smaller = False
    if unit.startswith("c") and value < 0.24:
        value, unit, smaller = value * 16, "tbsp", True
    if unit.startswith("t") and "b" in unit and value < 0.45:
        value, unit, smaller = value * 3, "tsp", True
    if unit.startswith(("ts", "te")) and value < 0.11:
        return "a pinch of"
    if unit.startswith(("ts", "te")) and ("." in match[1] or value < 0.2):
        # There is no spoon between ⅛ and ¼, and seasoning needn't be exact.
        smaller, value = True, 0.125 if value < 0.19 else round(value * 4) / 4
    return f"{_written(value, False)} {unit}" if smaller else match[0]


def scale_line(line: str, factor: float) -> str:
    """Multiply the amounts in one ingredient line, leaving sizes alone."""
    if abs(factor - 1) < 0.01:
        return line
    return _SPOONS_RE.sub(_spoons, _multiply(line, factor))


# Baking stops working with a tenth of an egg, so this is the smallest batch.
_SMALLEST_BAKE = 1 / 4
_RISING_RE = re.compile(r"\b(?:baking (?:powder|soda)|bicarbonate|yeast|self[- ]rais\w+|self[- ]rising)\b", re.I)


def batch(original: int, wanted: int, ingredients: list[str]) -> tuple[float, int]:
    """How much to scale a recipe by, and how many it then serves."""
    factor = wanted / original
    text = " ".join(ingredients)
    baked = _RISING_RE.search(text) or (
        re.search(r"\bflour\b", text, re.I) and re.search(r"\beggs?\b", text, re.I)
    )
    if baked and factor < _SMALLEST_BAKE:
        return _SMALLEST_BAKE, max(wanted, math.ceil(original * _SMALLEST_BAKE))
    return factor, wanted


def _multiply(line: str, factor: float) -> str:
    start = ""
    if match := _LEADING_RE.match(line):
        rest = line[match.end():]
        start = match[1] + _scaled(match[2], factor, bool(_METRIC_RE.match(rest)))
        line = rest
    # Look for the container right after the number, past any brackets.
    if start and _CONTAINER_RE.search(re.sub(r"\([^)]*\)", "", line)[:25]):
        return start + line
    line = _OTHERWISE_RE.sub(lambda m: m[1] + _scaled(m[2], factor, False), line)
    return start + _MEASURED_RE.sub(
        lambda m: _scaled(m[1], factor, bool(_METRIC_RE.match(line[m.end(1):]))) + m[2], line
    )
