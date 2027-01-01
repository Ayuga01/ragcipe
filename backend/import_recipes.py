"""
Build data/recipes_tagged.json from the Wikibooks Cookbook.

Only complete recipes are kept: a stated cooking time, servings and difficulty,
measured ingredients, and numbered steps. Nothing is filled in with defaults.
An LLM adds the cuisine and diet labels, which are checked against the
ingredient rules in app/dietary.py.

Wikibooks text is licensed CC BY-SA 4.0, so every recipe keeps a link to its page.

    uv run python import_recipes.py
"""

from __future__ import annotations

import argparse
import html
import json
import re
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import httpx
from langchain_core.messages import HumanMessage, SystemMessage

from app.agents.llm import ask, parse_json_list
from app.dietary import cuisine_key, violations

OUTPUT = Path(__file__).resolve().parent / "data" / "recipes_tagged.json"
API = "https://en.wikibooks.org/w/api.php"
BATCH = 40
CUISINES = [
    "indian", "italian", "chinese", "japanese", "mexican", "thai", "mediterranean",
    "french", "korean", "american", "middle eastern", "african", "caribbean", "other",
]
DIETS = ["vegan", "vegetarian", "eggetarian", "pescatarian", "non-vegetarian"]
DIFFICULTY = {"1": "easy", "2": "easy", "3": "medium", "4": "hard", "5": "hard"}

# Wikibooks categories, used when the model finds no cuisine.
CATEGORY_CUISINES = {
    "italian": "italian", "indian": "indian", "chinese": "chinese", "japanese": "japanese",
    "mexican": "mexican", "thai": "thai", "french": "french", "korean": "korean",
    "greek": "mediterranean", "spanish": "mediterranean", "nigerian": "african",
    "african": "african", "middle eastern": "middle eastern", "caribbean": "caribbean",
}
_STOCK = re.compile(r"\b(?:broth|stock|bouillon|seasoning cubes?|gravy)\b", re.I)
_MEATLESS_STOCK = re.compile(r"\b(?:vegetable|veggie|vegetarian|vegan|mushroom|water)\b", re.I)
_FISH_STOCK = re.compile(r"\b(?:fish|clam|seafood|shrimp)\b", re.I)

PROMPT = f"""Classify each recipe. Return ONLY a JSON array with one object per recipe:
{{"i": <index>, "food": <true|false>, "cuisine": <one of {CUISINES}>, "diet_type": <one of {DIETS}>}}

- food: false for drinks, pet food, and anything that is not eaten.
- Use "other" when no listed cuisine clearly fits. Generic US home cooking is "american".
- Greek, Spanish, Turkish and Maltese food is "mediterranean".
- vegan: no animal products. vegetarian: dairy allowed, no eggs.
- eggetarian: dairy and eggs allowed. pescatarian: also fish or shellfish.
- non-vegetarian: contains meat, poultry, gelatin or meat stock."""


# ── Download ────────────────────────────────────────────────────────


def download() -> dict[str, dict]:
    """Fetch every cookbook page, pausing between requests and when told to."""
    params = {
        "format": "json", "formatversion": 2, "action": "query", "maxlag": 5,
        "generator": "categorymembers", "gcmtitle": "Category:Recipes",
        "gcmtype": "page", "gcmlimit": 50,
        "prop": "revisions|info", "rvprop": "content", "rvslots": "main", "inprop": "url",
    }
    pages: dict[str, dict] = {}
    position: dict = {}
    failures = 0
    with httpx.Client(headers={"User-Agent": "recipe-import-script/1.0"}, timeout=60) as client:
        while True:
            reply = client.get(API, params={**params, **position})
            if reply.status_code != 200 or "error" in reply.json():
                failures += 1
                if failures > 6:
                    raise SystemExit(f"Wikibooks kept refusing: {reply.text[:200]}")
                time.sleep(max(int(reply.headers.get("retry-after") or 0), 20 * failures))
                continue
            failures = 0
            data = reply.json()
            for page in data.get("query", {}).get("pages", []):
                if revisions := page.get("revisions"):
                    pages[page["title"]] = {
                        "url": page["fullurl"],
                        "text": revisions[0]["slots"]["main"]["content"],
                    }
            if not (position := data.get("continue")):
                return pages
            time.sleep(3)


# ── Parse ───────────────────────────────────────────────────────────


def _convert(match: re.Match) -> str:
    """{{convert|2|lb|g}} -> "2 lb"; {{convert|2|to|3|lb|g}} -> "2–3 lb"."""
    parts = [p.strip() for p in match[1].split("|") if "=" not in p]
    if len(parts) >= 4 and parts[1] in {"to", "-", "–", "and", "or"}:
        return f"{parts[0]}–{parts[2]} {parts[3]}"
    return " ".join(parts[:2])


def clean(text: str) -> str:
    """Turn wiki markup into plain text."""
    text = re.sub(r"<!--.*?-->|<ref[^>/]*/>|<ref.*?</ref>", "", text, flags=re.S | re.I)
    text = re.sub(r"\[\[(?:File|Image):(?:[^\[\]]|\[\[[^\]]*\]\])*\]\]", "", text, flags=re.I)
    text = re.sub(r"\{\{\s*(?:convert|cvt)\s*\|([^{}]*)\}\}", _convert, text, flags=re.I)
    text = re.sub(r"\{\{\s*frac\s*\|(\d+)\|(\d+)\}\}", r"\1/\2", text, flags=re.I)
    text = re.sub(r"\{\{\s*cb\s*\|(?:[^{}|]*\|)?([^{}|]*)\}\}", r"\1", text, flags=re.I)
    text = re.sub(r"\{\{[^{}]*\}\}", "", text)
    text = re.sub(r"\[\[:?(?:[^\[\]|]*\|)?([^\[\]|]*)\]\]", r"\1", text)
    text = re.sub(r"\[?\[https?://\S+\s+([^\]]*)\]\]?", r"\1", text)
    text = re.sub(r"</?br\s*/?>", "; ", text, flags=re.I)
    text = html.unescape(re.sub(r"<[^>]+>", "", text)).replace("'''", "").replace("''", "")
    text = re.sub(r"\bCookbook:\s*", "", text)
    return re.sub(r"\s+([,.;)])", r"\1", re.sub(r"\s+", " ", text)).strip(" ;,")


def _section(text: str, names: str) -> str:
    """The body of a level-two section, including its subsections."""
    match = re.search(
        rf"^==\s*(?:{names})\s*:?\s*==\s*$(.*?)(?=^==[^=]|\Z)", text, re.S | re.M | re.I
    )
    return match[1] if match else ""


def _table_rows(section: str) -> list[str]:
    """Ingredient table rows as "4 cups (800 g) rice"."""
    rows: list[str] = []
    for table in re.findall(r"^\{\|(.*?)^\|\}", section, re.S | re.M):
        heads = [clean(h).lower() for h in re.findall(r"(?:^!|!!)\s*([^!\n]*)", table, re.M)]
        for raw in re.split(r"^\|-.*$", table, flags=re.M)[1:]:
            cells = [clean(c) for c in re.split(r"^\||\|\|", raw.strip(), flags=re.M)[1:]]
            if len(cells) < 2 or len(cells) > len(heads):
                continue
            row = dict(zip(heads, cells))
            amounts = [
                row[h] for h in ("count", "volume", "weight")
                if re.search(r"\d|[¼-¾⅐-⅞]", row.get(h, ""))
            ]
            name = cells[0]
            if re.search(r"^(?:total|sum)\b", name, re.I):
                continue
            amount = amounts[0] + (f" ({amounts[1]})" if len(amounts) > 1 else "") if amounts else ""
            rows.append(f"{amount} {name}".strip())
    return rows


_FRACTIONS = {
    "¼": .25, "½": .5, "¾": .75, "⅓": 1 / 3, "⅔": 2 / 3, "⅛": .125, "⅜": .375, "⅝": .625, "⅞": .875,
}
_NUMBER = rf"(\d+(?:\.\d+)?)?\s*([{''.join(_FRACTIONS)}]|\d+/\d+)?"
_DURATION = re.compile(
    rf"(?:{_NUMBER}\s*(?:-|–|—|to)\s*)?{_NUMBER}\s*(days?|hours?|hrs?|h|minutes?|mins?|m)\b", re.I
)


def _number(whole: str | None, part: str | None) -> float:
    value = float(whole or 0)
    if part:
        top, _, bottom = part.partition("/")
        value += _FRACTIONS[part] if part in _FRACTIONS else int(top) / (int(bottom) or 1)
    return value


def parse_minutes(text: str) -> int | None:
    """Total minutes in a stated time: "Prep: 15 minutes; baking: 1–1½ hours" -> 105."""
    text = re.sub(r"\([^)]*\)", "", clean(text))
    if re.search(r"overnight|several|until|varies", text, re.I):
        return None  # the real total would be longer than the numbers given
    if stated := re.search(r"total[^;,]*", text, re.I):
        text = stated[0] if _DURATION.search(stated[0]) else text
    total = 0.0
    for match in _DURATION.finditer(text):
        unit = match[5][0].lower()
        total += _number(match[3], match[4]) * {"d": 1440, "h": 60, "m": 1}[unit]
    return round(total) or None


def format_minutes(minutes: int) -> str:
    hours, rest = divmod(minutes, 60)
    parts = [f"{hours} hour{'s' * (hours > 1)}"] if hours else []
    if rest:
        parts.append(f"{rest} minute{'s' * (rest > 1)}")
    return " ".join(parts)


def parse_page(title: str, page: dict) -> dict | None:
    """A complete recipe, or None if the page is missing something we need."""
    text = page["text"]
    if re.search(r"\{\{\s*incomplete recipe", text, re.I):
        return None

    def field(name: str) -> str:
        match = re.search(rf"\|\s*{name}\s*=((?:\{{\{{[^}}]*\}}\}}|\[\[[^\]]*\]\]|[^|}}\n])*)", text, re.I)
        return match[1].strip() if match else ""

    minutes = parse_minutes(field("time"))
    servings = re.match(r"(?:about|serves|approx\w*\.?)?\s*(\d+)(?!\s*[/\d])", clean(field("servings")), re.I)
    difficulty = DIFFICULTY.get(field("difficulty"))
    if not (minutes and servings and difficulty):
        return None

    section = _section(text, "ingredients?")
    ingredients = _table_rows(section) or [
        clean(line) for line in re.findall(r"^\*+(.*)$", section, re.M)
    ]
    ingredients = [
        re.sub(r"(?<=\d) ea\.?(?=[\s)])", "", i) for i in ingredients if i and not i.endswith(":")
    ]
    steps = [
        clean(line)
        for line in re.findall(
            r"^#+[:*]?(.*)$", _section(text, "procedures?|directions|method|preparation|instructions"), re.M
        )
    ]
    steps = [s[0].upper() + s[1:] for s in steps if len(s) > 3]

    measured = sum(bool(re.search(r"\d|[¼-¾⅐-⅞]", i)) for i in ingredients)
    leftovers = re.search(r"[\[\]{}|]|\(\)|https?:", " ".join(ingredients + steps))
    if (
        not 3 <= len(ingredients) <= 25 or not 2 <= len(steps) <= 30
        or measured < len(ingredients) / 2 or leftovers
        or max(map(len, ingredients)) > 160
        or minutes > 24 * 60 or not 1 <= int(servings[1]) <= 24
    ):
        return None

    name = title.removeprefix("Cookbook:").strip()
    return {
        "title": re.sub(r"\s+(?:[IVX]+|\d)$", "", name),
        "ingredients": ingredients,
        "instructions": steps,
        "cook_time": format_minutes(minutes),
        "difficulty": difficulty,
        "servings": int(servings[1]),
        "source_url": page["url"],
        "category_cuisine": next(
            (
                CATEGORY_CUISINES[key]
                for name in re.findall(r"\[\[Category:\s*([^\]|]+?)[ _]recipes", text, re.I)
                if (key := name.replace("_", " ").lower()) in CATEGORY_CUISINES
            ),
            "other",
        ),
    }


# ── Label ───────────────────────────────────────────────────────────


def classify(batch: list[dict]) -> dict[int, dict]:
    listing = "\n".join(
        f"{i}. {r['title']} | {'; '.join(r['ingredients'])}" for i, r in enumerate(batch)
    )
    for attempt in range(4):
        try:
            reply = ask([SystemMessage(content=PROMPT), HumanMessage(content=listing)], fast=True, as_json=True)
            tags = {t["i"]: t for t in parse_json_list(reply) if isinstance(t.get("i"), int)}
            if all(i in tags for i in range(len(batch))):
                return tags
        except Exception as exc:
            print(f"  attempt {attempt + 1} failed: {str(exc)[:150]}")
            time.sleep(20 * (attempt + 1))  # free plans limit requests per minute
    return {}


def strictest_diet(ingredients: list[str]) -> str:
    """The strictest diet that stock allows; unnamed stock may be made from meat."""
    stock = [i for i in ingredients if _STOCK.search(i) and not _MEATLESS_STOCK.search(i)]
    if any(not _FISH_STOCK.search(i) for i in stock):
        return "non-vegetarian"
    fishy = stock or any(re.search("dashi", i, re.I) for i in ingredients)
    return "pescatarian" if fishy else "vegan"


def apply_tags(recipe: dict, tag: dict) -> dict:
    recipe = dict(recipe)
    category = recipe.pop("category_cuisine")
    cuisine = cuisine_key(str(tag.get("cuisine")))
    if cuisine not in CUISINES or cuisine == "other":
        cuisine = category
    diet = tag.get("diet_type")
    start = DIETS.index(diet) if diet in DIETS else len(DIETS) - 1
    start = max(start, DIETS.index(strictest_diet(recipe["ingredients"])))
    # Step to a less strict label if the ingredients contradict the model's.
    diet = next(
        d for d in DIETS[start:] if not violations(recipe["ingredients"], {"diet_type": d})
    )
    return {
        "title": recipe["title"],
        "cuisine": cuisine.title(),
        "diet_type": diet,
        "dietary_tags": [] if diet == "non-vegetarian" else [diet],
        **recipe,
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--pages", type=Path, help="use pages already downloaded as JSON")
    parser.add_argument("--dry-run", action="store_true", help="parse only, without labels")
    parser.add_argument("--output", type=Path, default=OUTPUT)
    args = parser.parse_args()

    pages = json.loads(args.pages.read_text("utf-8")) if args.pages else download()
    found: dict[str, dict] = {}
    for title, page in sorted(pages.items()):
        if recipe := parse_page(title, page):
            found.setdefault(recipe["title"].casefold(), recipe)
    recipes = list(found.values())
    print(f"{len(recipes)} complete recipes from {len(pages)} pages")

    if not args.dry_run:
        batches = [recipes[i : i + BATCH] for i in range(0, len(recipes), BATCH)]
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(classify, batches))
        if failed := sum(not tags for tags in results):
            raise SystemExit(f"{failed} of {len(batches)} batches failed; nothing written.")
        recipes = [
            apply_tags(recipe, tags[i])
            for batch, tags in zip(batches, results)
            for i, recipe in enumerate(batch)
            if tags[i].get("food") is not False
        ]
        for key in ("cuisine", "diet_type", "difficulty"):
            print(key, Counter(r[key] for r in recipes).most_common())

    args.output.write_text(json.dumps(recipes, indent=1, ensure_ascii=False) + "\n", "utf-8")
    print(f"Wrote {len(recipes)} recipes to {args.output}")


if __name__ == "__main__":
    main()
