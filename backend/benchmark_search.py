"""
How well does search find a recipe from a few of its ingredients?

Each test takes a random recipe, picks up to five foods from it that are on the
app's shelf, and searches for them exactly as the app does. The recipe should
come back. Keyword search (BM25), search by meaning (embeddings) and the mix the
app uses are compared on the same searches.

Other recipes can suit the same foods just as well, so a miss is not always a
bad result. The scores are for comparing ways to search, not a mark out of 100.

Needs the keys in backend/.env. It only reads from the database.

    uv run python benchmark_search.py
"""

from __future__ import annotations

import random
import re
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import httpx

from app.agents.nodes.input_parser import input_parser_node
from app.agents.nodes.recipe_retrieval import (
    _INGREDIENT_LINE_RE,
    MAX_RECIPES,
    _build_search_query,
    _filter_by_ingredients,
)
from app.ingredients import tokenise
from app.services.vectorstore import HybridRetriever, get_vectorstore_service

SEED = 2027
CANDIDATES = 40  # what the app fetches before it checks the ingredients
SEARCHES = 200
SHELF = Path(__file__).resolve().parents[1] / "frontend" / "src" / "utils" / "foods.js"

# What people in India or Britain may call a food on the shelf.
OTHER_NAMES = {
    "bell pepper": "capsicum", "eggplant": "brinjal", "cilantro": "coriander",
    "shrimp": "prawns", "yogurt": "curd", "chickpeas": "chana", "lentils": "dal",
    "corn": "maize", "potato": "aloo", "cumin": "jeera", "spinach": "palak",
    "paneer": "cottage cheese", "peanuts": "groundnuts", "noodles": "vermicelli",
    "stock": "broth", "oats": "porridge oats", "chili": "mirchi", "ginger": "adrak",
}


def shelf_foods() -> list[str]:
    shelves = SHELF.read_text(encoding="utf-8").split("export const SHELVES")[1].split("\n];")[0]
    return [food for row in re.findall(r"', \[(.*?)\]\]", shelves) for food in re.findall(r"'([^']+)'", row)]


def words(text: str) -> set[str]:
    # Not the app's own matching, so that changing it doesn't change the test.
    return {word for word in tokenise(text) if not word.isdigit()}


def foods_in(content: str, shelf: list[str]) -> list[str]:
    lines = [words(line) for line in _INGREDIENT_LINE_RE.findall(content)]
    return [food for food in shelf if any(words(food) <= line for line in lines)]


def build_searches(contents: list[str]) -> dict[str, list[tuple[list[str], str]]]:
    """(foods to search for, the recipe they came from) for each test."""
    rng = random.Random(SEED)
    shelf = shelf_foods()
    shelf_tests, renamed_tests = [], []
    for content in rng.sample(contents, len(contents)):
        foods = foods_in(content, shelf)
        if len(foods) < 4:
            continue
        picked = rng.sample(foods, min(5, len(foods)))
        if len(shelf_tests) < SEARCHES:
            shelf_tests.append((picked, content))
        # A separate test, for recipes with at least two foods that go by another name.
        if sum(food in OTHER_NAMES for food in picked) >= 2:
            renamed_tests.append(([OTHER_NAMES.get(food, food) for food in picked], content))
    return {"Foods from the shelf": shelf_tests, "Foods by another name": renamed_tests[:SEARCHES]}


def tidied(foods: list[str]) -> list[str]:
    return input_parser_node({"user_ingredients": foods})["user_ingredients"]


def patiently(ask):
    """Try again after a dropped connection. Leaving a search out would skew the scores."""
    for wait in (1, 3, 6):
        try:
            return ask()
        except httpx.TransportError:
            time.sleep(wait)
    return ask()


def margin(rng: random.Random, differences: list[float]) -> tuple[float, float]:
    """The 95% range of the average difference, by resampling the searches."""
    means = sorted(
        sum(rng.choices(differences, k=len(differences))) / len(differences) for _ in range(2000)
    )
    return means[50], means[1949]


def main() -> None:
    service = get_vectorstore_service()
    contents = [d.page_content for d in service._all_documents]
    by_meaning = service.get_retriever(k=CANDIDATES)
    by_keyword = service._get_bm25_retriever()
    print(f"{len(contents)} recipes, seed {SEED}")

    def search(test: tuple[list[str], str]) -> dict[str, list[str]]:
        query = _build_search_query(tidied(test[0]), {})
        keyword = by_keyword.invoke(query)[:CANDIDATES]
        meaning = patiently(lambda: by_meaning.invoke(query))
        mixed = HybridRetriever._reciprocal_rank_fusion([(keyword, 0.5), (meaning, 0.5)], CANDIDATES)
        found = {"keywords": keyword, "meaning": meaning, "both (the app)": mixed}
        return {name: [d.page_content for d in docs] for name, docs in found.items()}

    for title, tests in build_searches(contents).items():
        with ThreadPoolExecutor(6) as pool:
            results = list(pool.map(search, tests))
        print(f"\n{title}: {len(tests)} searches, for example: {', '.join(tests[0][0])}")
        print(f"{'':16}{'in first 6':>12}{'in first 40':>13}{'shown':>8}{'recipes shown':>16}")
        hits: dict[str, list[int]] = {}
        for name in results[0]:
            top, deep, shown, full = [], [], [], []
            for (foods, target), result in zip(tests, results, strict=True):
                found = result[name]
                top.append(target in found[:MAX_RECIPES])
                deep.append(target in found)
                # What the app keeps: recipes that need at most five other things.
                kept = _filter_by_ingredients([{"content": c} for c in found], tidied(foods))[:MAX_RECIPES]
                shown.append(target in [r["content"] for r in kept])
                full.append(len(kept))
            hits[name] = top
            n = len(tests)
            print(f"{name:16}{sum(top) / n:>12.1%}{sum(deep) / n:>13.1%}{sum(shown) / n:>8.1%}{sum(full) / n:>11.1f} of 6")
        for other in ("keywords", "meaning"):
            gains = [a - b for a, b in zip(hits["both (the app)"], hits[other], strict=True)]
            low, high = margin(random.Random(SEED), gains)
            print(f"both, compared with {other}: {sum(gains) / len(gains) * 100:+.1f} points in the first 6 (95% range {low * 100:+.1f} to {high * 100:+.1f})")


if __name__ == "__main__":
    main()
