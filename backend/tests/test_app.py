"""Offline tests: every model, database and web call is replaced."""

import json
import unittest
from unittest.mock import MagicMock, patch

import httpx
from fastapi.testclient import TestClient
from langchain_core.documents import Document
from langchain_core.messages import AIMessage

import import_recipes
from app.agents import llm
from app.agents.nodes import image_analysis, recipe_generator, recipe_retrieval
from app.agents.nodes.recipe_retrieval import _build_metadata_filter
from app.api import routes
from app.config import settings
from app.dietary import violations
from app.main import app
from app.models.schemas import DietaryProfile
from app.services.ingestion import recipes_to_documents
from app.services.vectorstore import HybridRetriever, VectorStoreService

RECIPE = {
    "title": "Dal", "ingredients": ["1 cup lentils", "1 onion"], "instructions": ["Boil."],
    "cook_time": "30 minutes", "difficulty": "easy", "servings": "4-6",
    "cuisine": "Middle Eastern", "source": "recipe_book", "missing_ingredients": None,
}


def service(documents):
    with patch.object(settings, "SUPABASE_URL", ""), patch.object(
        VectorStoreService, "_load_all_documents", return_value=documents
    ):
        return VectorStoreService()


def doc(text, cuisine, diet):
    return Document(page_content=text, metadata={"cuisine": cuisine, "diet_type": diet})


class DietaryTests(unittest.TestCase):
    def check(self, ingredient, profile, bad):
        with self.subTest(ingredient=ingredient, profile=profile):
            self.assertEqual(bool(violations([ingredient], profile)), bad)

    def test_rules(self):
        for ingredient, profile, bad in [
            ("2 chicken breasts", {"diet_type": "vegetarian"}, True),
            ("3 oz. raspberry Jell-O", {"diet_type": "vegetarian"}, True),
            ("1 eggplant", {"diet_type": "vegan"}, False),
            ("1 can coconut milk", {"allergies": ["dairy"]}, False),
            ("vegan butter", {"diet_type": "vegan"}, False),
            ("butter or vegan butter", {"allergies": ["dairy"]}, True),
            ("peanut butter", {"allergies": ["dairy"]}, False),
            ("peanut butter", {"allergies": ["nuts"]}, True),
            ("butternut squash", {"allergies": ["nuts"]}, False),
            ("nutmeg", {"allergies": ["nuts"]}, False),
            ("soy sauce", {"allergies": ["gluten"]}, True),
            ("gluten-free flour", {"allergies": ["gluten"]}, False),
            ("lactose-free milk", {"intolerances": ["lactose"]}, False),
            ("bacon", {"religious_restrictions": ["halal"]}, True),
            ("fresh cilantro", {"disliked_ingredients": ["cilantro"]}, True),
            ("2 chicken breasts", DietaryProfile().model_dump(), False),
        ]:
            self.check(ingredient, profile, bad)

    def test_generator_drops_conflicting_recipes(self):
        reply = json.dumps([RECIPE, {**RECIPE, "title": "Satay", "ingredients": ["peanuts"]}])
        with patch.object(recipe_generator, "ask", return_value=reply):
            result = recipe_generator.recipe_generator_node({
                "user_ingredients": ["lentil"],
                "dietary_profile": {"cuisines": ["middle_eastern"], "allergies": ["peanuts"]},
                "retrieved_recipes": [{"content": "x"}],
            })
        self.assertEqual([r["title"] for r in result["final_recipes"]], ["Dal"])


class RetrievalTests(unittest.TestCase):
    def setUp(self):
        self.docs = [doc(f"- onion {i}", "american", "non-vegetarian") for i in range(50)]
        self.docs += [
            doc("- onion\n- rice\n- saffron", "middle eastern", "vegan"),
            doc("- onion\n- lamb", "middle eastern", "non-vegetarian"),
        ]

    def test_filter_applies_before_truncation(self):
        filters = _build_metadata_filter(
            {"cuisines": ["middle_eastern", "thai"], "diet_type": "vegetarian"}
        )
        found = service(self.docs).get_hybrid_retriever(k=5, filters=filters).invoke("onion")
        self.assertEqual([d.page_content for d in found], ["- onion\n- rice\n- saffron"])

    def test_semantic_failure_falls_back_to_bm25(self):
        semantic = MagicMock()
        semantic.invoke.side_effect = ConnectionError("down")
        retriever = HybridRetriever(
            bm25_retriever=service(self.docs)._get_bm25_retriever(),
            semantic_retriever=semantic,
        )
        self.assertEqual(len(retriever.invoke("onion")), 5)

    def test_ingredient_filter(self):
        def kept(*ingredients):
            content = "\n".join(f"- {i}" for i in ingredients)
            return bool(recipe_retrieval._filter_by_ingredients([{"content": content}], ["onion"]))

        staples = ["1 tsp salt", "2 cups water", "1 tbsp olive oil", "black pepper"]
        others = ["rice", "beef", "milk", "lentils", "basil"]
        self.assertTrue(kept("1 onion", *others, *staples))
        self.assertFalse(kept("1 onion", *others, *staples, "1 red bell pepper"))
        self.assertFalse(kept("1 cup sugar", "1 tsp salt"))

    def test_retrieval_failure_is_not_fatal(self):
        with patch.object(recipe_retrieval, "get_vectorstore_service", side_effect=OSError):
            result = recipe_retrieval.recipe_retrieval_node({"user_ingredients": ["rice"]})
        self.assertEqual(result["retrieved_recipes"], [])

    def test_supabase_is_read_page_by_page(self):
        rows = [{"content": str(i), "metadata": {}} for i in range(2300)]
        vs = service([])
        query = MagicMock()
        vs.supabase = MagicMock()
        vs.supabase.table.return_value.select.return_value.order.return_value = query
        query.range.side_effect = lambda a, b: MagicMock(
            execute=lambda: MagicMock(data=rows[a : b + 1])
        )
        self.assertEqual(len(vs._load_supabase_documents()), 2300)

    def test_local_file_used_when_supabase_is_down(self):
        with patch.object(settings, "SUPABASE_URL", ""):
            stats = VectorStoreService().get_collection_stats()
        self.assertGreater(stats["document_count"], 500)
        self.assertIn("Local", stats["persist_directory"])


class SourceLinkTests(unittest.TestCase):
    def test_links_come_from_the_book_not_the_model(self):
        retrieved = [{"metadata": {"source_url": "https://book/1"}}, {"metadata": {}}]
        recipes = [
            {"book_recipe": 1, "source_url": "https://made-up"},
            {"book_recipe": 2}, {"book_recipe": None, "source_url": "https://made-up"}, {},
        ]
        recipe_generator._add_source_links(recipes, retrieved)
        self.assertEqual([r["source_url"] for r in recipes], ["https://book/1", "", "", ""])

    def test_link_is_stored_but_not_searched(self):
        document = recipes_to_documents([{**RECIPE, "source_url": "https://book/1"}])[0]
        self.assertEqual(document.metadata["source_url"], "https://book/1")
        self.assertNotIn("https", document.page_content)


class ImportTests(unittest.TestCase):
    PAGE = """{{recipesummary|category=Soup recipes|servings=4–6|time=%s|difficulty=3}}
== Ingredients ==
* 2 {{convert|3|lb|kg}} [[Cookbook:Beef|beef]]<ref>x</ref>
* ½ [[Cookbook:Cup|cup]] '''rice'''
* Salt
== Procedure ==
# Boil the [[Cookbook:Beef|beef]].
# Add rice.
"""

    def test_page_is_parsed(self):
        page = {"text": self.PAGE % "Prep: 15 minutes</br>Cooking: 1–1½ hours", "url": "u"}
        recipe = import_recipes.parse_page("Cookbook:Beef Soup II", page)
        self.assertEqual(recipe["title"], "Beef Soup")
        self.assertEqual(recipe["ingredients"], ["2 3 lb beef", "½ cup rice", "Salt"])
        self.assertEqual(recipe["instructions"], ["Boil the beef.", "Add rice."])
        self.assertEqual((recipe["cook_time"], recipe["servings"], recipe["difficulty"]),
                         ("1 hour 45 minutes", 4, "medium"))

    def test_unknown_time_is_not_guessed(self):
        for time in ("", "overnight", "Prep: 5 minutes, chill until set"):
            self.assertIsNone(import_recipes.parse_page("X", {"text": self.PAGE % time, "url": ""}))


    def test_labels_are_checked(self):
        def label(ingredient, cuisine="other", diet="vegan"):
            recipe = {"title": "X", "ingredients": [ingredient], "category_cuisine": "thai"}
            tagged = import_recipes.apply_tags(recipe, {"cuisine": cuisine, "diet_type": diet})
            self.assertNotIn("category_cuisine", tagged)
            return tagged["cuisine"], tagged["diet_type"]

        self.assertEqual(label("1 stock cube"), ("Thai", "non-vegetarian"))
        self.assertEqual(label("1 cup vegetable stock", "indian"), ("Indian", "vegan"))
        self.assertEqual(label("1 cup fish stock"), ("Thai", "pescatarian"))
        self.assertEqual(label("2 eggs"), ("Thai", "eggetarian"))


class ModelTests(unittest.TestCase):
    def test_falls_back_to_gemini(self):
        gemini = MagicMock()
        gemini.invoke.return_value = AIMessage(content=[{"type": "text", "text": " hi "}])
        openai = MagicMock()
        openai.invoke.side_effect = RuntimeError("no credit")
        with patch.object(settings, "OPENAI_API_KEY", "a"), patch.object(
            settings, "GOOGLE_API_KEY", "b"
        ), patch.object(llm, "ChatOpenAI", return_value=openai), patch.object(
            llm, "ChatGoogleGenerativeAI", return_value=gemini
        ):
            self.assertEqual(llm.ask([], 0), "hi")

    def test_image_node_accepts_content_blocks(self):
        model = MagicMock()
        model.invoke.return_value = AIMessage(content=[
            {"type": "text", "text": '```json\n[{"name": "Tomato", "confidence": 0.9}]\n```'}
        ])
        with patch.object(image_analysis, "ChatGoogleGenerativeAI", return_value=model):
            result = image_analysis.image_analysis_node({"image_data": "abc"})
        self.assertEqual(result["detected_ingredients"], ["tomato"])


class ApiTests(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app)  # no lifespan, so nothing is loaded

    def generate(self, state):
        async def run(**_):
            return state

        with patch.object(routes, "run_recipe_graph", run):
            return self.client.post("/api/generate-recipes", json={"ingredients": ["onion"]})

    def test_substitution_failure_keeps_recipes(self):
        response = self.generate({"final_recipes": [dict(RECIPE)], "error": "Substitution failed"})
        self.assertEqual(response.status_code, 200)
        recipe = response.json()["recipes"][0]
        self.assertEqual((recipe["source"], recipe["servings"]), ("recipe book", 4))

    def test_no_match_is_empty_but_failure_is_an_error(self):
        self.assertEqual(self.generate({"final_recipes": []}).json()["recipes"], [])
        failed = self.generate({"final_recipes": [], "error": "boom"})
        self.assertEqual(failed.status_code, 502)

    def test_ingest_requires_admin_token(self):
        def post(token):
            return self.client.post(
                "/api/ingest-recipes",
                files={"file": ("r.json", b"[]")},
                headers={"X-Admin-Token": token},
            ).status_code

        with patch.object(routes, "IngestionService") as ingestion:
            ingestion.return_value.ingest_file.return_value = 0
            with patch.object(settings, "ADMIN_TOKEN", ""):
                self.assertEqual(post(""), 403)
            with patch.object(settings, "ADMIN_TOKEN", "secret"):
                self.assertEqual(post("wrong"), 401)
                self.assertEqual(post("secret"), 200)

    def test_deleting_unknown_recipe_is_404(self):
        with patch.object(routes, "get_database_service") as db:
            db.return_value.delete_recipe.return_value = False
            response = self.client.post(
                "/api/recipes/delete", json={"session_id": "s", "recipe_id": "1"}
            )
        self.assertEqual(response.status_code, 404)

    def test_unreachable_database_is_readable(self):
        with patch.object(routes, "get_database_service") as db:
            db.return_value.get_saved_recipes.side_effect = httpx.ConnectError("dns")
            response = self.client.get("/api/recipes/saved?session_id=s")
        self.assertEqual(response.status_code, 503)
        self.assertIn("unavailable", response.json()["detail"])


if __name__ == "__main__":
    unittest.main()
