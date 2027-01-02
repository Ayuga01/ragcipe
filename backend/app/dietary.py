"""
Rule-based dietary checks on recipe ingredients.

A safety net behind the LLM prompt: keyword rules catch obvious conflicts but
cannot see hidden ingredients in processed food. Fructose and histamine
intolerance have no rule here and rely on the prompt.
"""

from __future__ import annotations

import re

from app.ingredients import food_words, tokenise


def _phrases(text: str) -> tuple[str, ...]:
    return tuple(" ".join(tokenise(part)) for part in text.split(","))


_PORK = "pork, ham, bacon, prosciutto, pancetta, lard, pepperoni, salami, chorizo, gelatin, gelatine, jello, jell-o, marshmallow"
_WHEAT = (
    "wheat, flour, bread, breadcrumb, pasta, spaghetti, noodle, couscous, semolina, "
    "bulgur, seitan, macaroni, lasagna, lasagne, cracker, orzo, ziti, rigatoni, penne, "
    "fettuccine, linguine, ravioli, tortellini, vermicelli, panko, tortilla, bun, roll, "
    "baguette, pita, bagel, croissant, biscuit, pastry, crouton, phyllo, filo, naan, "
    "roti, chapati, cake, cookie, pretzel, pie crust, pie shell, pizza crust, "
    "pizza dough, soy sauce, teriyaki, hoisin, oyster sauce, ponzu, gochujang, farro, "
    "spelt, freekeh, matzo, matzah, udon, ramen, wonton, brioche, roux, farina, graham"
)
_WHEAT_SAFE = (
    "rice noodle, glass noodle, rice vermicelli, rice flour, corn flour, almond flour, "
    "coconut flour, chickpea flour, gram flour, tapioca flour, potato flour, oat flour, "
    "corn tortilla, rice cake"
)
_TREE_NUT = (
    "nut, almond, walnut, pecan, cashew, pistachio, hazelnut, macadamia, chestnut, "
    "praline, marzipan, nutella, pesto"
)

# group -> (words that signal it, phrases that look like it but are not)
_GROUPS: dict[str, tuple[str, str]] = {
    "pork": (_PORK, "turkey bacon, turkey ham, beef bacon, chicken ham"),
    "meat": (
        _PORK + ", chicken, beef, turkey, lamb, mutton, veal, duck, goat, venison, "
        "bison, rabbit, sausage, steak, meat, meatball, hamburger, frankfurter, "
        "hot dog, brisket, liver, suet, pastrami, bologna, oxtail",
        "goat cheese, goat milk, crab meat, lobster meat, clam meat, coconut meat",
    ),
    "fish": (
        "fish, salmon, tuna, cod, anchovy, tilapia, trout, halibut, sardine, haddock, "
        "mackerel, snapper, catfish, flounder, swordfish, caviar, worcestershire, surimi, caesar dressing, "
        "imitation crab",
        "",
    ),
    "shellfish": (
        "shellfish, shrimp, prawn, crab, crabmeat, lobster, clam, mussel, oyster, "
        "scallop, crawfish, crayfish, squid, calamari, octopus, scampi, langoustine",
        "oyster mushroom, oyster cracker",
    ),
    "dairy": (
        "milk, butter, cheese, cream, creme, yogurt, yoghurt, ghee, paneer, curd, "
        "buttermilk, whey, casein, mozzarella, parmesan, cheddar, ricotta, feta, "
        "mascarpone, brie, gouda, provolone, velveeta, custard, half and half, pesto, "
        "bechamel, kefir, quark, halloumi, camembert, gruyere, pecorino, romano, asiago, "
        "parmigiano, dulce de leche, hollandaise, caesar dressing, ranch dressing",
        "coconut milk, coconut cream, coconut butter, coconut yogurt, almond milk, "
        "soy milk, oat milk, rice milk, cashew milk, nut milk, peanut butter, "
        "almond butter, cashew butter, nut butter, cocoa butter, apple butter, "
        "sunflower butter, cream of tartar, cream of coconut, butter lettuce, "
        "butter bean, bean curd, romano bean, romano pepper, romano tomato",
    ),
    # "Egg substitute" is not safe: it is usually egg whites.
    "egg": ("egg, mayonnaise, mayo, meringue, aioli, hollandaise, bearnaise, custard, "
            "brioche, caesar dressing, ranch dressing", "egg replacer, flax egg, chia egg, custard powder"),
    "honey": ("honey", ""),
    "peanut": ("peanut, groundnut", ""),
    "tree_nut": (_TREE_NUT, "water chestnut"),
    "soy": (
        "soy, soya, soybean, tofu, edamame, tempeh, miso, tamari, shoyu, teriyaki, "
        "hoisin, bean curd, oyster sauce, ponzu, gochujang, doenjang, natto, "
        "black bean sauce, bean paste, worcestershire",
        "chickpea tofu, soy free tofu, pumpkin seed tofu",
    ),
    "wheat": (_WHEAT, _WHEAT_SAFE),
    "gluten": (_WHEAT + ", barley, rye, malt, beer", _WHEAT_SAFE + ", ginger beer, root beer"),
    "sesame": ("sesame, tahini, hummus, halva", ""),
    "alcohol": (
        "wine, beer, rum, vodka, brandy, whiskey, whisky, bourbon, sherry, liqueur, "
        "tequila, cognac, champagne",
        "wine vinegar, sherry vinegar, champagne vinegar, ginger beer, root beer",
    ),
    "allium": ("onion, garlic, leek, shallot, scallion, chive", ""),
    "root": ("potato, carrot, radish, beet, turnip, ginger", ""),
    "mushroom": ("mushroom", ""),
}
# The same foods, but lactose-free milk is fine here and not for an allergy.
_GROUPS["lactose"] = _GROUPS["dairy"]
_RULES = {
    name: (_phrases(words), _phrases(safe) if safe else ())
    for name, (words, safe) in _GROUPS.items()
}

_FLESH = {"pork", "meat", "fish", "shellfish"}
_ANIMAL = _FLESH | {"dairy", "lactose", "egg", "honey"}
_VEGAN_RE = re.compile(
    r" (?:vegan|plant based|(?:oat|soy|coconut|rice|pea) based)(?: \w+){1,2}"
)
# Oat cream, cashew cheese, coconut whipped cream and so on contain no dairy.
_PLANT_DAIRY_RE = re.compile(
    r" (?:oat|soy|coconut|rice|pea|hemp|cashew|almond|hazelnut|macadamia|nut)"
    r"(?: (?:cooking|whipped|whipping|heavy|sour))?"
    r" (?:milk|cream|creme|yogurt|yoghurt|cheese|butter)(?= )"
)
_MEATLESS_RE = re.compile(r" (?:vegetarian|meatless)(?: \w+){1,2}")

# "Nut-free" labels that clear a group.
_FREE_LABELS: dict[str, tuple[str, ...]] = {
    "dairy": ("dairy",), "lactose": ("lactose", "dairy"), "egg": ("egg",),
    "peanut": ("peanut", "nut"), "tree_nut": ("nut",), "soy": ("soy",),
    "wheat": ("wheat",), "gluten": ("gluten",), "sesame": ("sesame",), "fish": ("fish",),
    "shellfish": ("shellfish",), "alcohol": ("alcohol",), "meat": ("meat",), "pork": ("pork",),
}
# "chicken, in place of the shrimp" has no shrimp.
_REPLACED_RE = re.compile(
    r"\b(?:in place of|instead of|replac(?:es|ing)|substitute for|without)"
    r"(?:\s+(?!use\b|or\b|and\b|with\b)[\w-]+){1,3}",
    re.IGNORECASE,
)
# "nut-free and dairy-free pesto" is one food with two labels...
_LABEL_JOIN_RE = re.compile(r"([- ]free)\s*(?:,|and|or|&|\s)+\s*(?=[\w-]+[- ]free\b)", re.IGNORECASE)
# ...but "butter or dairy-free margarine" is two foods.
_ALTERNATIVES_RE = re.compile(r"\bor\b|\bwith\b|\bplus\b|[/;]", re.IGNORECASE)

# Words that in a method mean the dish, a tool or an action.
_STEP_WORDS = {"roll", "bun", "cake", "cookie", "biscuit", "pastry", "pie crust"}
_NOT_FOOD_RE = re.compile(
    r"\bcream(?:ing)?\s+(?=the\b|together\b|until\b)|\bbutter kni(?:fe|ves)\b|\b\w+[- ]shaped?\b",
    re.IGNORECASE,
)

_DIETS: dict[str, set[str]] = {
    "vegan": {"meat", "fish", "shellfish", "dairy", "egg", "honey"},
    "vegetarian": {"meat", "fish", "shellfish", "egg"},
    "eggetarian": {"meat", "fish", "shellfish"},
    "pescatarian": {"meat"},
}
_ALLERGIES: dict[str, set[str]] = {
    "nuts": {"peanut", "tree_nut"},
    "peanuts": {"peanut"},
    "tree_nuts": {"tree_nut"},
    "dairy": {"dairy"},
    "lactose": {"lactose"},
    "eggs": {"egg"},
    "soy": {"soy"},
    "wheat": {"wheat"},
    "gluten": {"gluten"},
    "shellfish": {"shellfish"},
    "fish": {"fish"},
    "sesame": {"sesame"},
}
_RELIGIOUS: dict[str, set[str]] = {
    "halal": {"pork", "alcohol"},
    "kosher": {"pork", "shellfish"},
    "jain": {"meat", "fish", "shellfish", "egg", "honey", "allium", "root"},
    "sattvic": {"meat", "fish", "shellfish", "egg", "allium", "mushroom", "alcohol"},
}

# Diet labels a user can safely be served, by their own diet.
_COMPATIBLE: dict[str, list[str]] = {
    "vegan": ["vegan"],
    "vegetarian": ["vegan", "vegetarian"],
    "eggetarian": ["vegan", "vegetarian", "eggetarian"],
    "pescatarian": ["vegan", "vegetarian", "eggetarian", "pescatarian"],
}


def compatible_diets(diet_type: str | None) -> list[str] | None:
    """Recipe diet labels that suit the user, or None when anything does."""
    return _COMPATIBLE.get(diet_type or "")


def cuisine_key(value: str | None) -> str:
    """Normalise a cuisine name: "Middle_Eastern" -> "middle eastern"."""
    return " ".join((value or "").lower().replace("_", " ").split())


def target_cuisines(profile: dict) -> set[str]:
    """Cuisines the user asked for; empty means no restriction."""
    keys = {cuisine_key(c) for c in profile.get("cuisines") or []} - {""}
    return set() if "any" in keys else keys


def _banned_groups(profile: dict) -> set[str]:
    banned: set[str] = set(_DIETS.get(profile.get("diet_type") or "", set()))
    for item in (profile.get("allergies") or []) + (profile.get("intolerances") or []):
        banned |= _ALLERGIES.get(item, set())
    for item in profile.get("religious_restrictions") or []:
        banned |= _RELIGIOUS.get(item, set())
    return banned


def _found(text: str, group: str) -> list[str]:
    """The words in ``text`` that signal a food group."""
    words, safe = _RULES[group]
    found: list[str] = []
    for part in _ALTERNATIVES_RE.split(_LABEL_JOIN_RE.sub(r"\1 ", _REPLACED_RE.sub(" ", text))):
        # Keep commas, so "rice, milk" is not read as rice milk.
        part = f" {' | '.join(' '.join(tokenise(piece)) for piece in part.split(','))} "
        if any(f" {label} free " in part for label in _FREE_LABELS.get(group, ())):
            continue
        if group in _ANIMAL:
            part = _VEGAN_RE.sub(" ", part)
        if group in ("dairy", "lactose"):
            part = _PLANT_DAIRY_RE.sub(" ", part)
        if group in _FLESH:
            part = _MEATLESS_RE.sub(" ", part)
        for phrase in safe:
            part = part.replace(f" {phrase} ", " ")
        found += [word for word in words if f" {word} " in part]
    return found


def violations(ingredients: list[str], profile: dict) -> list[str]:
    """List the ways these ingredients break the user's dietary profile."""
    banned = sorted(_banned_groups(profile))
    disliked = [set(food_words(d)) for d in profile.get("disliked_ingredients") or []]

    found: list[str] = []
    for ingredient in ingredients:
        found += [f"{ingredient} ({g})" for g in banned if _found(ingredient, g)]
        words = set(food_words(_REPLACED_RE.sub(" ", ingredient)))
        if any(d and d <= words for d in disliked):
            found.append(f"{ingredient} (disliked)")
    return found


def mentions(text: str, profile: dict) -> list[str]:
    """Foods the user avoids that appear in free text, such as a chat answer."""
    text = _NOT_FOOD_RE.sub(" ", text)
    words = [w for g in sorted(_banned_groups(profile)) for w in _found(text, g)]
    return [w for w in dict.fromkeys(words) if w not in _STEP_WORDS]


def step_violations(steps: list[str], ingredients: list[str], profile: dict) -> list[str]:
    """Steps that use a food the user avoids and the ingredients don't list.

    "Melt the butter" is fine when the ingredient is vegan butter, so words
    that appear in the (already checked) ingredients are not reported.
    """
    listed = f" {' '.join(word for i in ingredients for word in [*tokenise(i), '|'])} "
    return [
        f"{step} ({word})"
        for step in steps
        for word in mentions(step, profile)
        if f" {word} " not in listed
    ]


def _listing(items: list[str]) -> str:
    return ", ".join(str(i).replace("_", " ") for i in items if i and i != "none")


_DIET_MEANING = {
    "vegan": "vegan (no meat, fish, dairy, eggs or honey)",
    "vegetarian": "vegetarian (no meat, fish or eggs; dairy is fine)",
    "eggetarian": "vegetarian with eggs (no meat or fish)",
    "pescatarian": "pescatarian (no meat; fish is fine)",
}


def describe_needs(profile: dict) -> str:
    """The user's restrictions as sentences for a prompt; empty if there are none."""
    parts: list[str] = []
    if allergies := _listing(profile.get("allergies") or []):
        parts.append(f"They are allergic to {allergies}.")
    if intolerances := _listing(profile.get("intolerances") or []):
        parts.append(f"They cannot tolerate {intolerances}.")
    if diet := _DIET_MEANING.get(profile.get("diet_type") or ""):
        parts.append(f"They are {diet}.")
    if religious := _listing(profile.get("religious_restrictions") or []):
        parts.append(f"Their food must be {religious}.")
    if disliked := _listing(profile.get("disliked_ingredients") or []):
        parts.append(f"They don't eat {disliked}.")
    return " ".join(parts)


_PREFERENCES = {
    "protein_preference": {"high_protein": "high in protein", "low_protein": "low in protein"},
    "calorie_preference": {"low_calorie": "low in calories", "high_calorie": "high in calories"},
    "carb_preference": {"low_carb": "low in carbs", "keto": "keto (almost no carbs)"},
    "sweetness": {
        "savory_only": "savoury, not sweet", "slightly_sweet": "only slightly sweet",
        "sweet": "sweet", "dessert": "a dessert",
    },
    "skill_level": {
        "beginner": "easy for a beginner, with simple steps",
        "advanced": "interesting for an advanced cook",
    },
}


def describe_preferences(profile: dict) -> str:
    """What the user would like, but doesn't need; empty if they have no preference."""
    parts: list[str] = []
    liked = [names[v] for key, names in _PREFERENCES.items() if (v := profile.get(key)) in names]
    if liked:
        parts.append(f"They would like food that is {'; '.join(liked)}.")
    if notes := (profile.get("additional_notes") or "").strip():
        parts.append(f'They also wrote: "{notes}"')
    return " ".join(parts)
