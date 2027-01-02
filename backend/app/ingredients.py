"""
Shared word handling for ingredient matching and BM25 tokenisation.

Everything compares whole, singularised words, so "egg" does not match
"eggplant" and "Tomatoes," does match "tomato".
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Iterable

from app.food_names import usual_names

_IRREGULAR: dict[str, str] = {
    "leaves": "leaf",
    "loaves": "loaf",
    "halves": "half",
    "knives": "knife",
    "cookies": "cookie",
    "brownies": "brownie",
    "veggies": "veggie",
    "molasses": "molasses",
}

_WORD_RE = re.compile(r"[^\W_]+")


def fold(text: str) -> str:
    """Lowercase, strip accents, and drop apostrophes."""
    decomposed = unicodedata.normalize("NFKD", text.lower())
    return "".join(
        c for c in decomposed if not unicodedata.combining(c) and c not in "'’"
    )


def singularise(word: str) -> str:
    """Naive English singularisation good enough for ingredient names."""
    if word in _IRREGULAR:
        return _IRREGULAR[word]
    if len(word) <= 3 or word.endswith(("ss", "us", "is")):
        return word
    if word.endswith("ies") and len(word) > 4:
        return word[:-3] + "y"
    if word.endswith(("sses", "xes", "zes", "ches", "shes", "oes")):
        return word[:-2]
    if word.endswith("s"):
        return word[:-1]
    return word


def tokenise(text: str) -> list[str]:
    """Split text into lowercase, punctuation-free, singular words."""
    return [singularise(word) for word in _WORD_RE.findall(fold(text))]


def food_words(text: str) -> list[str]:
    """Like tokenise, with one name for each food: "aloo" becomes "potato"."""
    return usual_names(tokenise(text))


def _ingredient_words(text: str) -> set[str]:
    return {word for word in food_words(text) if not word.isdigit()}


def is_available(ingredient: str, available: Iterable[str]) -> bool:
    """Return True if any available item covers the recipe ingredient.

    One side's words must all appear in the other, so "chicken" covers
    "chicken breast" and "brown rice" covers "rice".
    """
    needed = _ingredient_words(ingredient)
    if not needed:
        return False
    for item in available:
        have = _ingredient_words(item)
        if have and (have <= needed or needed <= have):
            return True
    return False
