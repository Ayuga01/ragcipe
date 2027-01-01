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
from app.agents.nodes import (
    image_analysis,
    recipe_chat,
    recipe_generator,
    recipe_retrieval,
    substitute_agent,
)
from app.agents.nodes.recipe_retrieval import _build_metadata_filter
from app.api import routes
from app.config import settings
from app.dietary import risky_advice, step_violations, violations
from app.main import app
from app.models.schemas import DietaryProfile, RecipeChatRequest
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
            # Lactose-free milk is still milk.
            ("lactose-free milk", {"allergies": ["dairy"]}, True),
            ("8 oz crab meat", {"diet_type": "pescatarian"}, False),
            ("lactose-free milk", {"diet_type": "vegan"}, True),
            ("butter or dairy-free margarine", {"allergies": ["dairy"]}, True),
            ("dairy-free bread with butter", {"allergies": ["dairy"]}, True),
            ("vegetarian parmesan", {"diet_type": "vegan"}, True),
            ("vegetarian sausage", {"diet_type": "vegetarian"}, False),
            ("imitation crab", {"allergies": ["shellfish"]}, True),
            ("imitation crab", {"allergies": ["fish"]}, True),
            # Egg substitute is usually made from egg whites; egg replacer is not.
            ("1/4 cup egg substitute", {"allergies": ["eggs"]}, True),
            ("1 tbsp egg replacer", {"allergies": ["eggs"]}, False),
            ("1 flax egg", {"allergies": ["eggs"]}, False),
            ("2 eggs or egg replacer", {"allergies": ["eggs"]}, True),
            ("nut-free and dairy-free pesto", {"allergies": ["nuts"]}, False),
            ("dairy-free pesto", {"allergies": ["nuts"]}, True),
            ("oat-based cooking cream", {"allergies": ["dairy"]}, False),
            ("1 cup oat cream", {"allergies": ["dairy"]}, False),
            ("coconut whipped cream", {"diet_type": "vegan"}, False),
            ("cashew cream", {"allergies": ["nuts"]}, True),
            ("rice, milk and sugar", {"allergies": ["dairy"]}, True),
            ("vanilla ice cream", {"allergies": ["dairy"]}, True),
            # Allergens the name doesn't give away.
            ("1 tbsp oyster sauce", {"allergies": ["soy"]}, True),
            ("1 tbsp oyster sauce", {"allergies": ["gluten"]}, True),
            ("2 tbsp pesto", {"allergies": ["dairy"]}, True),
            ("hollandaise", {"allergies": ["eggs"]}, True),
            ("4 tbsp custard powder", {"allergies": ["eggs"]}, False),
            ("200 g oyster mushrooms", {"allergies": ["soy"]}, False),
            ("1 romano bean", {"allergies": ["dairy"]}, False),
            ("mushrooms (replacing onions)", {"disliked_ingredients": ["onion"]}, False),
            ("chicken, in place of the shrimp", {"allergies": ["shellfish"]}, False),
            ("instead of cream use milk", {"allergies": ["dairy"]}, True),
        ]:
            self.check(ingredient, profile, bad)

    def test_steps_are_checked(self):
        dairy, gluten = {"allergies": ["dairy"]}, {"allergies": ["gluten"]}
        for step, ingredients, profile, bad in [
            ("Butter a baking dish.", ["4 eggs"], dairy, True),
            ("Melt the butter.", ["1 tbsp vegan butter"], dairy, False),
            ("Cream the sugar and oil together.", ["1 cup sugar"], dairy, False),
            ("Use oil instead of butter.", ["1 tbsp oil"], dairy, False),
            ("Roll into balls and place on a cookie sheet.", ["1 cup oats"], gluten, False),
            ("Cut in the oil with two butter knives.", ["1 tbsp oil"], dairy, False),
            ("Dust with flour.", ["1 cup oats"], gluten, True),
        ]:
            with self.subTest(step=step):
                self.assertEqual(bool(step_violations([step], ingredients, profile)), bad)

    def test_unsafe_and_pointless_swaps_are_dropped(self):
        reply = json.dumps([
            {"original": "milk", "substitute": "water with a touch of butter"},
            {"original": "milk", "substitute": "oat milk"},
            {"original": "1 tsp salt", "substitute": "Salt"},
            {"original": "basil", "substitute": ""},
        ])
        with patch.object(substitute_agent, "ask", return_value=reply) as ask:
            result = substitute_agent.substitute_agent_node({
                "missing_ingredients": ["milk", "1 tsp salt"],
                "user_ingredients": ["egg"],
                "dietary_profile": {"intolerances": ["lactose"]},
            })
        self.assertEqual([s["substitute"] for s in result["substitutions"]], ["oat milk"])
        self.assertIn("lactose", ask.call_args[0][0][1].content)

    def test_chat_knows_the_profile_and_checks_the_answer(self):
        def chat(answer, profile):
            request = RecipeChatRequest(
                recipe=routes._to_recipe(RECIPE), question="?", dietary_profile=profile
            )
            with patch.object(recipe_chat, "ask", return_value=answer) as ask:
                return recipe_chat.recipe_chat_agent(request)["answer"], ask.call_args[0][0][0].content

        answer, prompt = chat("Finish with butter.", {"allergies": ["dairy"]})
        self.assertIn("allergic to dairy", prompt)
        self.assertIn("mentions butter", answer)
        self.assertEqual(chat("Use oil instead of butter.", {"allergies": ["dairy"]})[0],
                         "Use oil instead of butter.")
        self.assertEqual(chat("Finish with butter.", {})[0], "Finish with butter.")

    def test_chat_warnings_are_not_mistaken_for_suggestions(self):
        profile = {"allergies": ["dairy", "gluten", "shellfish"]}
        for answer, risky in [
            ("You should avoid adding parmesan to this.", []),
            ("Regular wheat pasta contains gluten, which conflicts with your allergy.", []),
            ("Butter is not safe for you.", []),
            ("Cook the pasta for longer.", []),  # the recipe lists gluten-free pasta
            ("Avoid cream, and stir in butter.", ["butter"]),
            ("Avoid cream and use butter.", ["butter"]),
            ("Avoid overcooking the shrimp.", ["shrimp"]),
            ("You are allergic to dairy. A little butter is fine.", ["butter"]),
            ("Don't forget the butter.", ["butter"]),
        ]:
            with self.subTest(answer=answer):
                self.assertEqual(risky_advice(answer, ["200 g gluten-free pasta"], profile), risky)
        # If the recipe itself is unsafe, its ingredients are still pointed out.
        self.assertEqual(risky_advice("Melt the butter.", ["butter"], profile), ["butter"])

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
    def test_backup_model_answers_when_the_first_fails(self):
        for fast, first in ((False, settings.GEMINI_MAIN_MODEL), (True, settings.GEMINI_FAST_MODEL)):
            busy, backup = MagicMock(), MagicMock()
            busy.invoke.side_effect = RuntimeError("busy")
            backup.invoke.return_value = AIMessage(content=[{"type": "text", "text": " hi "}])
            with patch.object(settings, "GOOGLE_API_KEY", "b"), patch.object(
                llm, "ChatGoogleGenerativeAI", side_effect=[busy, backup]
            ) as model:
                self.assertEqual(llm.ask([], fast=fast), "hi")
            used = [call.kwargs["model"] for call in model.call_args_list]
            self.assertEqual(used, [first, settings.GEMINI_BACKUP_MODEL])

    def test_image_node_accepts_content_blocks(self):
        model = MagicMock()
        model.invoke.return_value = AIMessage(content=[
            {"type": "text", "text": '```json\n[{"name": "Tomato", "confidence": 0.9}]\n```'}
        ])
        with patch.object(settings, "GOOGLE_API_KEY", "b"), patch.object(
            llm, "ChatGoogleGenerativeAI", return_value=model
        ):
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
