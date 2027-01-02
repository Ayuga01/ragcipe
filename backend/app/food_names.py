"""Other names for the same food, such as "aloo" for potato or "courgette" for zucchini.

The recipes mostly use American names, so the others are turned into those.
Only names for the same food belong here. "Cottage cheese" isn't paneer, even
though some shops call it that, and "ladyfinger" can be a biscuit.

Words are written as app.ingredients.tokenise leaves them: lowercase and singular.
The longest match wins, so a longer name can protect a food from a shorter one.
"""

from __future__ import annotations

_NAMES: dict[str, str] = {
    # Vegetables and herbs
    "potato": "aloo, alu, batata",
    "onion": "pyaz, pyaaz, kanda",
    "green onion": "scallion, spring onion",
    "garlic": "lehsun, lahsun",
    "ginger": "adrak",
    "tomato": "tamatar",
    "spinach": "palak",
    "eggplant": "aubergine, brinjal, baingan",
    "zucchini": "courgette",
    "okra": "bhindi",
    "cauliflower": "gobi, gobhi, phool gobi",
    "cabbage": "patta gobi, patta gobhi, band gobi",
    "carrot": "gajar",
    "pea": "matar, mattar, mutter",
    "corn": "maize, sweetcorn, makai",
    "beet": "beetroot",
    "cucumber": "kheera",
    "arugula": "rocket",
    "daikon": "mooli",
    "bitter melon": "bitter gourd, karela",
    "bottle gourd": "lauki, dudhi",
    "taro": "arbi",
    "bell pepper": "capsicum, shimla mirch, sweet pepper",
    "chili": "chilli, chile, chilis, chily, chilly, mirch, mirchi",
    "green chili": "green chilli, green chile, hari mirch",
    "red chili": "red chilli, red chile, lal mirch",
    "chili powder": "chilli powder, chile powder, lal mirch powder, mirchi powder",
    "black pepper": "kali mirch",
    "cilantro": "coriander, coriander leaf, fresh coriander, dhania, dhaniya, hara dhania, dhania patta",
    "mint": "pudina",
    # Spices and seasoning
    "coriander seed": "coriander seed, coriander powder, ground coriander, dhania powder, dhania seed",
    "cumin": "jeera",
    "cumin seed": "jeera seed",
    "turmeric": "haldi",
    "fenugreek": "methi",
    "mustard seed": "rai",
    "asafoetida": "hing",
    "cardamom": "elaichi",
    "cinnamon": "dalchini",
    "fennel seed": "saunf",
    "sesame seed": "til",
    "tamarind": "imli",
    "salt": "namak",
    # Pulses, grains and nuts
    "chickpea": "garbanzo, garbanzo bean, chana, channa, chole, kabuli chana",
    "kidney bean": "rajma",
    "lentil": "dal, daal, dhal",
    "chana lentil": "chana dal, chana daal, chana dhal, channa dal, channa dhal",
    "chickpea flour": "besan, gram flour, garbanzo flour",
    "green gram flour": "green gram flour",
    "all purpose flour": "maida, plain flour",
    "whole wheat flour": "atta, wholemeal flour",
    "semolina": "suji, sooji, rava",
    "cornstarch": "cornflour, corn starch",
    "rice": "chawal",
    "peanut": "groundnut, moongfali, mungfali",
    "cashew": "kaju",
    "almond": "badam",
    "coconut": "nariyal",
    # Dairy, eggs, meat and fish
    "yogurt": "yoghurt, curd, dahi",
    "bean curd": "bean curd",
    "lemon curd": "lemon curd",
    "cheese curd": "cheese curd",
    "curd cheese": "curd cheese",
    "milk": "doodh",
    "butter": "makhan",
    "heavy cream": "double cream",
    "egg": "anda",
    "chicken": "murgh, murg",
    "shrimp": "prawn, jhinga",
    "fish": "machli",
    # Fruit, sugar and baking
    "lemon": "nimbu",
    "mango": "aam",
    "banana": "kela",
    "raisin": "sultana, kishmish",
    "sugar": "cheeni, chini",
    "jaggery": "gur",
    "powdered sugar": "icing sugar, confectioner sugar",
    "baking soda": "bicarbonate of soda, bicarbonate soda",
    "stock": "broth",
}

_USUAL: dict[tuple[str, ...], list[str]] = {
    tuple(other.split()): usual.split()
    for usual, others in _NAMES.items()
    for other in others.split(", ")
}
_LONGEST = max(map(len, _USUAL))


def usual_names(words: list[str]) -> list[str]:
    """The same words, with other names for a food replaced by the usual one."""
    result: list[str] = []
    at = 0
    while at < len(words):
        for size in range(min(_LONGEST, len(words) - at), 0, -1):
            if usual := _USUAL.get(tuple(words[at : at + size])):
                result += usual
                at += size
                break
        else:
            result.append(words[at])
            at += 1
    return result
