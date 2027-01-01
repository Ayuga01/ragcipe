"""
Label each recipe with a cuisine and diet so the app's filters work.

Reads ../sample_recipes.json and writes data/recipes_tagged.json.
The source file is not modified.

    uv run python tag_recipes.py [--limit 20]
"""

from __future__ import annotations

import argparse
import json
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from langchain_core.messages import HumanMessage, SystemMessage

from app.agents.llm import ask, parse_json_list
from app.dietary import cuisine_key, violations

HERE = Path(__file__).resolve().parent
SOURCE = HERE.parent / "sample_recipes.json"
OUTPUT = HERE / "data" / "recipes_tagged.json"
BATCH = 25

CUISINES = [
    "indian", "italian", "chinese", "japanese", "mexican", "thai", "mediterranean",
    "french", "korean", "american", "middle eastern", "african", "caribbean", "other",
]
DIETS = ["vegan", "vegetarian", "eggetarian", "pescatarian", "non-vegetarian"]

PROMPT = f"""Classify each recipe. Return ONLY a JSON array with one object per recipe:
{{"i": <index>, "cuisine": <one of {CUISINES}>, "diet_type": <one of {DIETS}>}}
- Use "other" when no listed cuisine clearly fits. Generic US home cooking is "american".
- vegan: no animal products. vegetarian: dairy allowed, no eggs.
- eggetarian: dairy and eggs allowed. pescatarian: also fish or shellfish.
- non-vegetarian: contains meat, poultry, gelatin or meat stock."""


def classify(batch: list[dict]) -> dict[int, dict]:
    listing = "\n".join(
        f"{i}. {r['title']} | {'; '.join(r['ingredients'])}" for i, r in enumerate(batch)
    )
    for attempt in range(3):
        try:
            reply = ask([SystemMessage(content=PROMPT), HumanMessage(content=listing)], 0)
            tags = {t["i"]: t for t in parse_json_list(reply) if isinstance(t.get("i"), int)}
            if all(i in tags for i in range(len(batch))):
                return tags
        except Exception as exc:
            print(f"  attempt {attempt + 1} failed: {str(exc)[:150]}")
    return {}


def apply_tags(recipe: dict, tag: dict) -> dict:
    cuisine = cuisine_key(str(tag.get("cuisine")))
    diet = tag.get("diet_type")
    start = DIETS.index(diet) if diet in DIETS else len(DIETS) - 1
    # Step to a less strict label if the ingredients contradict the model's.
    diet = next(
        d for d in DIETS[start:] if not violations(recipe["ingredients"], {"diet_type": d})
    )
    return {
        **recipe,
        "cuisine": (cuisine if cuisine in CUISINES else "other").title(),
        "diet_type": diet,
        "dietary_tags": [] if diet == "non-vegetarian" else [diet],
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--limit", type=int)
    parser.add_argument("--output", type=Path, default=OUTPUT)
    args = parser.parse_args()

    recipes = json.loads(SOURCE.read_text(encoding="utf-8"))[: args.limit]
    recipes = [r for r in recipes if r.get("ingredients") and r.get("instructions")]
    batches = [recipes[i : i + BATCH] for i in range(0, len(recipes), BATCH)]
    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(classify, batches))

    failed = sum(not tags for tags in results)
    if failed:
        raise SystemExit(f"{failed} of {len(batches)} batches failed; nothing written.")

    tagged = [
        apply_tags(recipe, tags[i])
        for batch, tags in zip(batches, results)
        for i, recipe in enumerate(batch)
    ]
    args.output.write_text(
        json.dumps(tagged, indent=1, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    print(f"Wrote {len(tagged)} recipes to {args.output}")
    print(Counter(r["cuisine"] for r in tagged).most_common())
    print(Counter(r["diet_type"] for r in tagged).most_common())


if __name__ == "__main__":
    main()
