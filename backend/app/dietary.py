"""
Rule-based dietary checks on recipe ingredients.

A safety net behind the LLM prompt: keyword rules catch obvious conflicts but
cannot see hidden ingredients in processed food. Fructose and histamine
intolerance have no rule here and rely on the prompt.
"""

from __future__ import annotations

import re

from app.ingredients import tokenise


def _phrases(text: str) -> tuple[str, ...]:
    return tuple(" ".join(tokenise(part)) for part in text.split(","))


_PORK = "pork, ham, bacon, prosciutto, pancetta, lard, pepperoni, salami, chorizo, gelatin, gelatine, jello, jell-o, marshmallow"
_WHEAT = (
    "wheat, flour, bread, breadcrumb, pasta, spaghetti, noodle, couscous, semolina, "
    "bulgur, seitan, macaroni, lasagna, lasagne, cracker, orzo, ziti, rigatoni, penne, "
    "fettuccine, linguine, ravioli, tortellini, vermicelli, panko, tortilla, bun, roll, "
    "baguette, pita, bagel, croissant, biscuit, pastry, crouton, phyllo, filo, naan, "
    "roti, chapati, cake, cookie, pretzel, pie crust, pie shell, pizza crust, "
    "pizza dough, soy sauce, teriyaki, hoisin"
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
        "goat cheese, goat milk",
    ),
    "fish": (
        "fish, salmon, tuna, cod, anchovy, tilapia, trout, halibut, sardine, haddock, "
        "mackerel, snapper, catfish, flounder, swordfish, caviar, worcestershire",
        "",
    ),
    "shellfish": (
        "shellfish, shrimp, prawn, crab, crabmeat, lobster, clam, mussel, oyster, "
        "scallop, crawfish, crayfish, squid, calamari, octopus",
        "oyster mushroom, oyster cracker",
    ),
    "dairy": (
        "milk, butter, cheese, cream, creme, yogurt, yoghurt, ghee, paneer, curd, "
        "buttermilk, whey, casein, mozzarella, parmesan, cheddar, ricotta, feta, "
        "mascarpone, brie, gouda, provolone, velveeta, custard, half and half",
        "coconut milk, coconut cream, coconut butter, coconut yogurt, almond milk, "
        "soy milk, oat milk, rice milk, cashew milk, nut milk, peanut butter, "
        "almond butter, cashew butter, nut butter, cocoa butter, apple butter, "
        "sunflower butter, cream of tartar, cream of coconut, butter lettuce, "
        "butter bean, bean curd",
    ),
    "egg": ("egg, mayonnaise, mayo, meringue, aioli", ""),
    "honey": ("honey", ""),
    "peanut": ("peanut, groundnut", ""),
    "tree_nut": (_TREE_NUT, "water chestnut"),
    "soy": (
        "soy, soya, soybean, tofu, edamame, tempeh, miso, tamari, shoyu, teriyaki, "
        "hoisin, bean curd",
        "",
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
_RULES = {
    name: (_phrases(words), _phrases(safe) if safe else ())
    for name, (words, safe) in _GROUPS.items()
}

_ANIMAL = {"pork", "meat", "fish", "shellfish", "dairy", "egg", "honey"}
_PLANT_BASED_RE = re.compile(
    r" (?:vegan|plant based|vegetarian|meatless|eggless|imitation)(?: \w+){1,2}"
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
    "lactose": {"dairy"},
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


def _contains(ingredient: str, group: str) -> bool:
    words, safe = _RULES[group]
    text = f" {' '.join(tokenise(ingredient))} "
    if f" {group} free " in text or (group == "dairy" and " lactose free " in text):
        return False
    if group in _ANIMAL:
        text = _PLANT_BASED_RE.sub(" ", text)
    for phrase in safe:
        text = text.replace(f" {phrase} ", " ")
    return any(f" {word} " in text for word in words)


def violations(ingredients: list[str], profile: dict) -> list[str]:
    """List the ways these ingredients break the user's dietary profile."""
    banned: set[str] = set(_DIETS.get(profile.get("diet_type") or "", set()))
    for item in (profile.get("allergies") or []) + (profile.get("intolerances") or []):
        banned |= _ALLERGIES.get(item, set())
    for item in profile.get("religious_restrictions") or []:
        banned |= _RELIGIOUS.get(item, set())
    disliked = [set(tokenise(d)) for d in profile.get("disliked_ingredients") or []]

    found: list[str] = []
    for ingredient in ingredients:
        found += [f"{ingredient} ({g})" for g in sorted(banned) if _contains(ingredient, g)]
        words = set(tokenise(ingredient))
        if any(d and d <= words for d in disliked):
            found.append(f"{ingredient} (disliked)")
    return found
