"""Run from backend/: uv run python -m unittest discover tests"""

import unittest

from langchain_core.documents import Document

from app.agents.nodes.input_parser import _normalise
from app.agents.nodes.recipe_retrieval import _filter_by_ingredients
from app.dietary import violations
from app.ingredients import is_available, tokenise
from app.services.vectorstore import VectorStoreService


class NormaliseTests(unittest.TestCase):
    def test_singular_forms(self):
        cases = {
            "olives": "olive",
            "chives": "chive",
            "cloves": "clove",
            "hummus": "hummus",
            "asparagus": "asparagus",
            "cheeses": "cheese",
            "radishes": "radish",
            "molasses": "molasses",
            "Cherry Tomatoes": "cherry tomato",
            "bay leaves": "bay leaf",
            "strawberries": "strawberry",
            "all-purpose flour": "all purpose flour",
            "jalapeño": "jalapeno",
            "2% milk": "milk",
            "123": "",
            "Aloo": "potato",
            "Shimla Mirch": "bell pepper",
            "red chillies": "red chili",
            "spring onions": "green onion",
            "coriander": "cilantro",
            "coriander powder": "coriander seed",
        }
        for raw, expected in cases.items():
            with self.subTest(raw=raw):
                self.assertEqual(_normalise(raw), expected)


class MatchingTests(unittest.TestCase):
    def test_available(self):
        for needed, have in [
            ("2 cups olives, pitted", "olive"),
            ("chicken breasts", "chicken"),
            ("rice", "brown rice"),
            ("bay leaves", "bay leaf"),
            ("all-purpose flour", "all purpose flour"),
        ]:
            with self.subTest(needed=needed, have=have):
                self.assertTrue(is_available(needed, [have]))

    def test_other_names_for_the_same_food(self):
        for needed, have in [
            ("3 large potatoes", "aloo"), ("1 aubergine, sliced", "brinjal"),
            ("2 eggplants", "aubergine"), ("400 g prawns", "shrimp"), ("1 cup yogurt", "curd"),
            ("2 green bell peppers", "capsicum"), ("1 can garbanzo beans", "chole"),
            ("4 scallions", "spring onions"), ("2 red chiles", "red chilli"),
            ("1 bunch cilantro", "dhania"), ("2 cups chicken broth", "chicken stock"),
        ]:
            with self.subTest(needed=needed, have=have):
                self.assertTrue(is_available(needed, [have]))

    def test_names_that_only_look_alike(self):
        for needed, have in [
            ("bean curd", "curd"), ("curd cheese", "dahi"), ("lemon curd", "yogurt"), ("coriander seeds", "cilantro"),
            ("24 ladyfingers", "okra"), ("cottage cheese", "paneer"), ("cabbage", "gobi"),
            ("chana dal", "chickpeas"), ("minced garlic", "beef"),
        ]:
            with self.subTest(needed=needed, have=have):
                self.assertFalse(is_available(needed, [have]))

    def test_ground_coriander_is_not_the_herb(self):
        recipe = [{"content": "- 1 tsp ground coriander\n- 2 potatoes\n- beef\n- rice\n- leek\n- pork\n- corn"}]
        self.assertEqual(_filter_by_ingredients(recipe, ["potato", "cilantro"]), [])
        self.assertEqual(_filter_by_ingredients(recipe, ["potato", "coriander powder"]), recipe)

    def test_dislikes_cover_other_names(self):
        for dislike, line in [("brinjal", "1 large eggplant"), ("coriander", "fresh cilantro")]:
            with self.subTest(dislike=dislike):
                self.assertTrue(violations([line], {"disliked_ingredients": [dislike]}))

    def test_partial_words_do_not_match(self):
        for needed, have in [
            ("eggplant", "egg"),
            ("butternut squash", "butter"),
            ("licorice", "rice"),
        ]:
            with self.subTest(needed=needed, have=have):
                self.assertFalse(is_available(needed, [have]))

    def test_blank_user_ingredient_matches_nothing(self):
        self.assertEqual(_filter_by_ingredients([{"content": "- beef\n- rice"}], [""]), [])


class Bm25Tests(unittest.TestCase):
    def test_tokenise_ignores_case_punctuation_and_plurals(self):
        self.assertEqual(tokenise("Tomatoes, ONION."), ["tomato", "onion"])

    def test_index_uses_tokeniser(self):
        service = VectorStoreService.__new__(VectorStoreService)
        service._bm25_retriever = None
        service._all_documents = [
            Document(page_content="- flour\n- sugar"),
            Document(page_content="- 2 Tomatoes, chopped\n- Onions"),
            Document(page_content="- beef\n- rice"),
        ]
        top = service._get_bm25_retriever().invoke("using: onion, tomato.")
        self.assertIn("Tomatoes", top[0].page_content)


if __name__ == "__main__":
    unittest.main()
