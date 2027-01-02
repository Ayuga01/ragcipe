"""Offline tests: every model, database and web call is replaced."""

import asyncio
import json
import tempfile
import time
import unittest
import uuid
from pathlib import Path
from unittest.mock import MagicMock, Mock, patch

import httpx
import jwt
from cryptography.hazmat.primitives.asymmetric import ec
from fastapi.testclient import TestClient
from langchain_core.documents import Document
from langchain_core.messages import AIMessage

import import_recipes
from app import accounts, cache, limits
from app.agents import graph, llm
from app.amounts import batch, scale_line
from app.cooking_time import fits_time
from app.agents.nodes import (
    image_analysis,
    method_adapter,
    recipe_chat,
    recipe_generator,
    recipe_retrieval,
    swap_finder,
    web_search,
)
from app.agents.nodes.recipe_retrieval import _build_metadata_filter
from app.api import routes
from app.config import settings
from app.dietary import step_violations, violations
from app.limits import MAX_BODY_BYTES, limiter
from app.main import app
from app.models.schemas import DietaryProfile, FindSwapsRequest, RecipeChatRequest
from app.services import ingestion
from app.services.database import DatabaseService
from app.services.ingestion import IngestionService, recipes_to_documents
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
            ("200 g firm chickpea tofu", {"allergies": ["soy"]}, False),
            ("200 g firm tofu", {"allergies": ["soy"]}, True),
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
            {"line": 1, "substitute": "water with a touch of butter"},
            {"line": "1", "substitute": "oat milk", "reason": "Just as creamy."},
            {"line": 2, "substitute": "Salt"},
            {"line": 3, "substitute": ""},
            {"line": 9, "substitute": "basil"},
        ])
        request = FindSwapsRequest(
            recipe={**routes._to_recipe(RECIPE).model_dump(),
                    "missing_ingredients": ["1 cup milk", "1 tsp salt", "basil"]},
            ingredients=["egg"],
            dietary_profile={"intolerances": ["lactose"]},
        )
        with patch.object(swap_finder, "ask", return_value=reply) as ask:
            found = swap_finder.find_swaps(request)
        self.assertEqual(
            found, [{"original": "1 cup milk", "substitute": "oat milk", "reason": "Just as creamy."}]
        )
        self.assertIn("lactose", ask.call_args[0][0][1].content)

    def test_chat_knows_the_profile_and_checks_the_answer(self):
        def chat(answer, profile):
            request = RecipeChatRequest(
                recipe=routes._to_recipe(RECIPE), question="?", dietary_profile=profile
            )
            with patch.object(recipe_chat, "ask", return_value=answer) as ask:
                return recipe_chat.recipe_chat_agent(request)["answer"], ask.call_args[0][0][0].content

        def reply(answer, *foods):
            return json.dumps({"answer": answer, "foods": foods})

        dairy = {"allergies": ["dairy"]}
        answer, prompt = chat(reply("Finish with butter.", "butter", "basil"), dairy)
        self.assertIn("allergic to dairy", prompt)
        self.assertIn("it suggests butter. Make sure", answer)
        # An allergen the name doesn't give away.
        answer, _ = chat(reply("Add oyster sauce.", "oyster sauce"), {"allergies": ["soy"]})
        self.assertIn("it suggests oyster sauce", answer)
        # Warning someone off a food is not suggesting it.
        safe = "You should **not** add butter, as it conflicts with your dairy allergy."
        self.assertEqual(chat(reply(safe, "vegan butter"), dairy)[0], safe)
        self.assertEqual(chat(reply("Finish with butter.", "butter"), {})[0], "Finish with butter.")
        # A reply in the wrong shape is still shown, and checked word by word.
        for broken in ("Finish with butter.", '["Finish with butter."]', '{"answer": "Add butter."}'):
            self.assertIn("it suggests butter", chat(broken, dairy)[0])

    def test_generator_drops_conflicting_recipes(self):
        documents = recipes_to_documents([RECIPE, {**RECIPE, "title": "Satay", "ingredients": ["peanuts"]}])
        reply = json.dumps([{"recipe": 1}, {"recipe": 2}])
        with patch.object(recipe_generator, "ask", return_value=reply):
            result = recipe_generator.recipe_generator_node({
                "user_ingredients": ["lentil"],
                "dietary_profile": {"cuisines": ["middle_eastern"], "allergies": ["peanuts"]},
                "retrieved_recipes": [{"content": d.page_content} for d in documents],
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


class StorageTests(unittest.TestCase):
    def test_recipes_are_saved_once_with_their_embedding(self):
        store = service([doc(t, "thai", "vegan") for t in ("old", "rice", "soup")])
        store.supabase = MagicMock()
        store._embeddings = Mock()
        store._embeddings.embed_documents.side_effect = lambda texts: [[len(t)] for t in texts]
        new = doc("dal", "indian", "vegan")
        store.add_documents([new, new, doc("old", "thai", "vegan")])

        rows = store.supabase.table.return_value.upsert.call_args[0][0]
        self.assertEqual([(r["content"], r["embedding"]) for r in rows], [("dal", [3]), ("old", [3])])
        self.assertEqual(rows[0]["metadata"], new.metadata)
        # The id comes from the text, so saving it again updates the same row.
        self.assertEqual(rows[0]["id"], "bd70ec63-c1d6-58c7-bbd3-ecdf9d11a5ea")
        self.assertEqual(len(store._all_documents), 4)
        self.assertEqual(store._get_bm25_retriever().invoke("dal")[0], new)

    def test_a_failed_save_is_reported(self):
        store = service([])
        store.supabase = MagicMock()
        store._embeddings = Mock(embed_documents=Mock(return_value=[[1]]))
        store.supabase.table.return_value.upsert.return_value.execute.return_value.data = []
        with self.assertRaises(RuntimeError):
            store.add_documents([doc("dal", "indian", "vegan")])
        self.assertEqual(store._all_documents, [])

    def test_text_and_pdf_files_are_read(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder, "dal.txt")
            path.write_text("½ onion", encoding="utf-8")
            self.assertEqual(IngestionService._load_txt(path)[0].page_content, "½ onion")
        pages = [Mock(extract_text=Mock(return_value=text)) for text in ("Dal \n ", "Rice")]
        with patch.object(ingestion, "PdfReader", return_value=Mock(pages=pages)):
            found = IngestionService._load_pdf(Path("book.pdf"))
        self.assertEqual([(d.page_content, d.metadata["page"]) for d in found], [("Dal", 0), ("Rice", 1)])


class WebSearchTests(unittest.TestCase):
    def search(self, **answer):
        with patch.object(settings, "TAVILY_API_KEY", "key"), patch.object(
            web_search, "TavilyClient"
        ) as client, patch.object(web_search, "ask", return_value='[{"title": "Dal", "page": 1}]') as ask:
            client.return_value.search.configure_mock(**answer)
            return web_search.web_search_node({"user_ingredients": ["lentils"]}), ask

    def test_pages_become_recipes(self):
        page = {"title": "Best dal", "content": "Boil lentils.", "url": "https://dal.example"}
        result, ask = self.search(return_value={"results": [page]})
        self.assertEqual([r["title"] for r in result["web_recipes"]], ["Dal"])
        self.assertIn("[Page 1]\nTitle: Best dal\nContent: Boil lentils.", ask.call_args[0][0][1].content)

    def test_a_failed_search_does_not_pay_for_the_model(self):
        for answer in ({"side_effect": TimeoutError("secret detail")}, {"return_value": {"results": []}}):
            result, ask = self.search(**answer)
            self.assertEqual(result["web_recipes"], [])
            self.assertNotIn("secret", result.get("error") or "")
            ask.assert_not_called()


class SourceLinkTests(unittest.TestCase):
    def test_facts_come_from_the_source_not_the_model(self):
        document = recipes_to_documents([{**RECIPE, "source_url": "https://book/1"}])[0]
        web = {**RECIPE, "title": "Web dal", "source_url": "https://a.com/1", "cook_time": "20 minutes"}
        state = {
            "user_ingredients": ["lentil"],
            "retrieved_recipes": [{"content": document.page_content, "metadata": document.metadata}],
            "web_recipes": [web],
        }
        made_up = {"source_url": "https://made-up", "cook_time": "1 minute", "source": "web"}
        reply = json.dumps([{"recipe": n, **made_up} for n in (2, 1, 1, 7, None)])
        with patch.object(recipe_generator, "ask", return_value=reply) as ask:
            recipes = recipe_generator.recipe_generator_node(state)["final_recipes"]
        self.assertEqual(
            [(r["title"], r["source"], r["source_url"], r["cook_time"]) for r in recipes],
            [("Web dal", "web", "https://a.com/1", "20 minutes"),
             (RECIPE["title"], "recipe book", "https://book/1", "30 minutes")],
        )
        self.assertNotIn("a.com", ask.call_args[0][0][1].content)

    def test_web_link_needs_the_recipe_to_be_on_the_page(self):
        pages = [
            {"url": "https://a.com", "title": "Fried rice", "content": "2 cups rice, 1 onion, soy sauce"},
            {"url": "https://b.com", "title": "Cake", "content": "flour, butter, sugar"},
            {"url": "javascript:alert(1)", "title": "Rice", "content": "rice onion sauce"},
            {"url": "https://c.com", "title": "Rice pudding", "content": "rice, milk, sauce"},
        ]
        recipes = [
            {"ingredients": ["2 cups rice", "1 onion", "soy sauce"], "page": p}
            for p in (1, "1", 2, 3, 4, 7, 0, None)
        ]
        web_search._add_links(recipes, pages)
        self.assertEqual(
            [r["source_url"] for r in recipes], ["https://a.com"] * 2 + [""] * 6
        )
        self.assertNotIn("page", recipes[0])

    def test_link_is_stored_but_not_searched(self):
        document = recipes_to_documents([{**RECIPE, "source_url": "https://book/1"}])[0]
        self.assertEqual(document.metadata["source_url"], "https://book/1")
        self.assertNotIn("https", document.page_content)


class TimeAndServingsTests(unittest.TestCase):
    def test_time_limits(self):
        for time, steps, limit, fits in [
            ("15 minutes", [], "under_15_min", True),
            ("20 minutes", [], "under_15_min", False),
            ("1 hour", [], "under_60_min", True),
            ("1 hour 5 minutes", [], "under_60_min", False),
            ("1.5 hours", [], "under_60_min", False),
            ("25-35 minutes", [], "under_30_min", True),
            ("Unknown", [], "under_60_min", False),
            ("3 days", [], "no_limit", True),
            # The stated time leaves out the waiting.
            ("30 minutes", ["Marinate for 24 hours."], "under_30_min", False),
            ("30 minutes", ["Chill overnight."], "under_30_min", False),
            ("30 minutes", ["Fry for 5 minutes.", "Bake for 20 minutes."], "under_30_min", True),
            ("10 minutes", ["Rest 12 minutes.", "Bake 15 minutes."], "under_15_min", False),
        ]:
            with self.subTest(time=time, steps=steps, limit=limit):
                self.assertEqual(fits_time(time, steps, {"cooking_time": limit}), fits)

    def test_amounts_are_scaled_and_sizes_are_not(self):
        for line, factor, expected in [
            ("2 cups (250 g) flour", 2, "4 cups (500 g) flour"),
            ("1 ½ tsp salt", 0.5, "¾ tsp salt"),
            ("1/2 tsp paprika", 3, "1 ½ tsp paprika"),
            ("2 to 3 cloves garlic", 2, "4 to 6 cloves garlic"),
            ("¼ cup milk", 0.25, "1 tbsp milk"),
            ("1 can (15 oz) peas", 2, "2 can (15 oz) peas"),
            ("2 (14 oz) cans tomatoes", 0.5, "1 (14 oz) cans tomatoes"),
            ("500 g beef, cut into 1-inch cubes", 0.5, "250 g beef, cut into 1-inch cubes"),
            ("1-inch piece ginger", 2, "1-inch piece ginger"),
            ("2 cups 1% milk", 0.5, "1 cups 1% milk"),
            ("1 large or 2 small onions", 2, "2 large or 4 small onions"),
            ("Zest and juice of 1 lemon", 2, "Zest and juice of 2 lemon"),
            ("Salt to taste", 3, "Salt to taste"),
            ("1 l oil, heated to 190 C", 2, "2 l oil, heated to 190 C"),
            ("3 eggs", 1, "3 eggs"),
            ("½ cup (120 ml) sugar", 0.1, "¾ tbsp (12 ml) sugar"),
            ("1 tbsp oil", 0.25, "¾ tsp oil"),
            ("4 cups (1 kg/2.2 lb) custard", 0.5, "2 cups (½ kg/1 ⅛ lb) custard"),
            ("1 cup (250 ml/½ pint) milk", 2, "2 cup (500 ml/1 pint) milk"),
            ("1 onion", 1 / 6, "⅙ onion"),
            ("½ tsp salt", 1 / 3, "⅛ tsp salt"),
            ("1 ¾ cup flour", 0.25, "½ cup flour"),
            ("½ tsp salt", 0.1, "a pinch of salt"),
            ("1–2 tbsp oil", 0.25, "¼–½ tbsp oil"),
        ]:
            with self.subTest(line=line, factor=factor):
                self.assertEqual(scale_line(line, factor), expected)

    def test_baking_has_a_smallest_batch(self):
        cookies, stew = ["2 cups flour", "1 egg"], ["1 kg beef", "4 carrots"]
        self.assertEqual(batch(20, 2, cookies), (0.25, 5))
        self.assertEqual(batch(20, 2, stew), (0.1, 2))
        self.assertEqual(batch(6, 2, cookies), (2 / 6, 2))
        self.assertEqual(batch(4, 8, cookies), (2, 8))
        recipe = recipe_generator._from_web({**RECIPE, "servings": 20, "ingredients": cookies}, 2)
        self.assertEqual((recipe["servings"], bool(recipe["note"])), (5, True))
        recipe = recipe_generator._from_web({**RECIPE, "servings": "4 people"}, 2)
        self.assertEqual((recipe["servings"], recipe["note"]), (2, ""))

    def generate(self, changes, profile, **recipe):
        document = recipes_to_documents([{**RECIPE, "servings": 4, **recipe}])[0]
        state = {
            "user_ingredients": ["lentil"], "dietary_profile": profile,
            "retrieved_recipes": [{"content": document.page_content, "metadata": document.metadata}],
        }
        reply = json.dumps([{"recipe": 1, **changes}])
        with patch.object(recipe_generator, "ask", return_value=reply) as ask:
            self.ask = ask
            return recipe_generator.recipe_generator_node(state)["final_recipes"]

    def test_model_gets_scaled_amounts_and_can_not_change_the_time(self):
        changes = {"cook_time": "5 minutes", "servings": 9}
        [recipe] = self.generate(changes, {"serving_size": 2, "cooking_time": "under_30_min"})
        self.assertEqual((recipe["cook_time"], recipe["servings"]), ("30 minutes", 2))
        self.assertIn("1. ½ cup lentils", self.ask.call_args[0][0][1].content)
        self.assertIn("in the steps by 0.5", self.ask.call_args[0][0][1].content)
        # A recipe that is too slow isn't even sent to the model.
        self.assertEqual(self.generate(changes, {"cooking_time": "under_15_min"}), [])
        self.ask.assert_not_called()

    def test_model_knows_every_choice_the_cook_made(self):
        chosen = {
            "diet_type": "vegetarian", "spice_level": "extra_spicy", "allergies": ["soy"],
            "intolerances": ["lactose"], "religious_restrictions": ["jain"],
            "disliked_ingredients": ["okra"], "protein_preference": "high_protein",
            "calorie_preference": "low_calorie", "carb_preference": "keto",
            "sweetness": "savory_only", "skill_level": "beginner", "additional_notes": "No oven.",
        }
        self.generate({}, chosen)
        prompt = self.ask.call_args[0][0][1].content
        for word in (
            "vegetarian", "extra spicy", "soy", "lactose", "jain", "okra", "high in protein",
            "low in calories", "keto", "savoury", "beginner", "No oven.",
        ):
            self.assertIn(word, prompt)
        self.generate({}, DietaryProfile().model_dump())
        self.assertNotIn("They", self.ask.call_args[0][0][1].content)

    def test_only_the_changed_lines_change(self):
        lines = {"ingredients": ["1 cup lentils", "2 tbsp butter", "1 leek"], "instructions": ["Boil.", "Add butter.", "Rest."]}
        changes = {
            "missing": [2, "4"], "dietary_tags": ["vegan"],
            "ingredients": {"2": "2 tbsp olive oil", "3": None, "9": "1 lemon", "x": "?", "0": "?"},
            "steps": {"2": "Add olive oil."},
        }
        [recipe] = self.generate(changes, {"serving_size": 4, "allergies": ["dairy"]}, **lines)
        self.assertEqual(recipe["ingredients"], ["1 cup lentils", "2 tbsp olive oil", "1 lemon"])
        self.assertEqual(recipe["instructions"], ["Boil.", "Add olive oil.", "Rest."])
        self.assertEqual(recipe["missing_ingredients"], ["2 tbsp olive oil", "1 lemon"])
        self.assertEqual((recipe["title"], recipe["dietary_tags"]), (RECIPE["title"], ["vegan"]))
        # The rules point out the lines, as the model can overlook them.
        self.assertIn("needs: ingredient 2, step 2.", self.ask.call_args[0][0][1].content)
        # A step that was forgotten still names the butter, so the recipe is not safe to show.
        del changes["steps"]
        self.assertEqual(self.generate(changes, {"allergies": ["dairy"]}, **lines), [])
        # Without a list of what is missing, the ingredients are compared instead.
        [recipe] = self.generate({}, {"serving_size": 4}, **lines)
        self.assertEqual(recipe["missing_ingredients"], ["2 tbsp butter", "1 leek"])

    def test_slow_recipes_are_not_retrieved_and_few_results_search_the_web(self):
        docs = recipes_to_documents([
            {**RECIPE, "title": f"Dal {minutes}", "cook_time": f"{minutes} minutes"}
            for minutes in (10, 15, 40)
        ])
        store = MagicMock()
        store.get_hybrid_retriever.return_value.invoke.return_value = docs
        state = {"user_ingredients": ["lentils"], "dietary_profile": {"cooking_time": "under_15_min"}}
        with patch.object(recipe_retrieval, "get_vectorstore_service", return_value=store):
            found = recipe_retrieval.recipe_retrieval_node(state)["retrieved_recipes"]
        self.assertEqual(len(found), 2)
        self.assertEqual(graph._route_after_retrieval({**state, "retrieved_recipes": found}), "web_search")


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
        limiter.reset()
        for answers in (cache.searches, cache.swaps, cache.methods):
            answers.clear()

    def generate(self, state):
        async def run(**_):
            return state

        with patch.object(routes, "run_recipe_graph", run):
            return self.client.post("/api/generate-recipes", json={"ingredients": ["onion"]})

    def test_side_failure_keeps_recipes(self):
        response = self.generate({"final_recipes": [dict(RECIPE)], "error": "Web search failed"})
        self.assertEqual(response.status_code, 200)
        recipe = response.json()["recipes"][0]
        self.assertEqual((recipe["source"], recipe["servings"]), ("recipe book", 4))

    def test_no_match_is_empty_but_failure_is_an_error(self):
        self.assertEqual(self.generate({"final_recipes": []}).json()["recipes"], [])
        failed = self.generate({"final_recipes": [], "error": "boom"})
        self.assertEqual(failed.status_code, 502)

    def progress(self, run):
        with patch.object(routes, "run_recipe_graph", run):
            response = self.client.post(
                "/api/generate-recipes",
                json={"ingredients": ["onion"]},
                headers={"accept": "application/x-ndjson"},
            )
        self.assertEqual(response.status_code, 200)
        return [json.loads(line) for line in response.text.splitlines()]

    def test_search_reports_its_steps_then_the_result(self):
        async def run(on_step, **_):
            on_step("book")
            on_step("choose")
            return {"final_recipes": [dict(RECIPE)]}

        *steps, last = self.progress(run)
        self.assertEqual(steps, [{"step": "book"}, {"step": "choose"}])
        self.assertEqual(last["result"]["recipes"][0]["servings"], 4)

    def test_search_reports_an_error_after_it_has_started(self):
        async def run(on_step, **_):
            on_step("book")
            return {"final_recipes": [], "error": "boom"}

        self.assertEqual(self.progress(run), [{"step": "book"}, {"error": "boom"}])

    def test_refused_search_is_refused_before_it_starts(self):
        with patch.object(settings, "LIMIT_SEARCHES_PER_HOUR", 0):
            self.assertEqual(self.search(accept="application/x-ndjson").status_code, 429)

    def test_graph_names_each_step_as_it_starts(self):
        seen = []

        async def astream(state, stream_mode):
            yield "values", state
            for name in ("input_parser", "recipe_retrieval", "recipe_generator"):
                yield "tasks", {"name": name, "input": {}}
                yield "tasks", {"name": name, "result": {}}
            yield "values", {**state, "final_recipes": [RECIPE]}

        with patch.object(graph, "recipe_graph", Mock(astream=astream)):
            result = asyncio.run(graph.run_recipe_graph(["onion"], on_step=seen.append))
        self.assertEqual(seen, ["book", "choose"])
        self.assertEqual(result["final_recipes"], [RECIPE])

    def search(self, ip="1.1.1.1", **headers):
        cache.searches.clear()  # or the same search would be free

        async def run(**_):
            return {"final_recipes": [dict(RECIPE)]}

        with patch.object(routes, "run_recipe_graph", run):
            return self.client.post(
                "/api/generate-recipes",
                json={"ingredients": ["onion"]},
                headers={"cf-connecting-ip": ip, **headers},
            )

    def test_one_visitor_is_limited_and_others_are_not(self):
        with patch.object(settings, "LIMIT_SEARCHES_PER_HOUR", 2):
            self.assertEqual([self.search().status_code for _ in range(3)], [200, 200, 429])
            refused = self.search(**{"x-forwarded-for": "9.9.9.9"})
            self.assertEqual(refused.status_code, 429)
            self.assertEqual(refused.json()["detail"], "You've searched a lot. Try again in 1 hour.")
            self.assertGreater(int(refused.headers["retry-after"]), 3500)
            self.assertEqual(self.search("2.2.2.2").status_code, 200)
            # One home shares an IPv6 network, so a new address in it is the same visitor.
            codes = [self.search(f"2001:db8::{i}").status_code for i in range(3)]
            self.assertEqual(codes, [200, 200, 429])

    def test_visitor_can_search_again_after_waiting(self):
        with patch.object(settings, "LIMIT_SEARCHES_PER_HOUR", 1), patch.object(
            limits, "time"
        ) as clock:
            codes = []
            for now in (0, 3599, 3601):
                clock.monotonic.return_value = 10_000 + now
                codes.append(self.search().status_code)
            self.assertEqual(codes, [200, 429, 200])

    def test_site_has_a_daily_limit_and_refused_searches_do_not_count(self):
        with patch.object(settings, "LIMIT_SEARCHES_PER_HOUR", 1), patch.object(
            settings, "SITE_SEARCHES_PER_DAY", 2
        ):
            codes = [self.search(ip).status_code for ip in ("1.1.1.1", "1.1.1.1", "2.2.2.2")]
            self.assertEqual(codes, [200, 429, 200])
            refused = self.search("3.3.3.3")
            self.assertEqual(refused.status_code, 429)
            self.assertIn("daily limit", refused.json()["detail"])
            # Saved recipes cost nothing and keep working.
            with patch.object(routes, "get_database_service") as db:
                db.return_value.get_saved_recipes.return_value = []
                saved = self.client.get("/api/recipes/saved?session_id=s")
            self.assertEqual(saved.status_code, 200)

    def test_same_search_is_only_paid_for_once(self):
        runs = []

        async def run(**kwargs):
            runs.append(kwargs)
            return {"final_recipes": [dict(RECIPE)], "error": self.error}

        def search(ingredients, **profile):
            return self.client.post(
                "/api/generate-recipes", json={"ingredients": ingredients, "dietary_profile": profile}
            )

        with patch.object(routes, "run_recipe_graph", run), patch.object(
            settings, "LIMIT_SEARCHES_PER_HOUR", 3
        ):
            self.error = "Web search failed"
            search(["egg", "rice"])  # a partly failed search isn't kept
            self.error = None
            first = search(["egg", "rice"], allergies=["nuts", "soy"]).json()
            self.assertEqual(search(["Rice ", "egg"], allergies=["soy", "nuts"]).json(), first)
            self.assertEqual(len(runs), 2)
            self.assertEqual(search(["egg", "rice"], allergies=["nuts"]).status_code, 200)
            self.assertEqual(search(["egg"]).status_code, 429)
            # Still free once the visitor has reached their limit.
            self.assertEqual(search(["egg", "rice"], allergies=["nuts"]).status_code, 200)
        self.assertEqual(len(runs), 3)

    def test_memory_forgets_old_and_oldest_answers(self):
        with patch.object(cache, "time") as clock:
            clock.monotonic.return_value = 0
            memory = cache.Cache(size=2, seconds=10)
            for key in "abc":
                memory.put(key, key)
            self.assertEqual([memory.get(k) for k in "abc"], [None, "b", "c"])
            clock.monotonic.return_value = 11
            self.assertIsNone(memory.get("c"))

    def test_swaps_are_found_once_per_recipe(self):
        recipe = {**routes._to_recipe(RECIPE).model_dump(), "missing_ingredients": ["1 cup milk"]}
        swap = {"original": "1 cup milk", "substitute": "oat milk", "reason": ""}

        def find(**change):
            return self.client.post("/api/find-swaps", json={"recipe": {**recipe, **change}})

        with patch.object(routes, "find_swaps", side_effect=[RuntimeError("busy"), [swap]]) as ask:
            self.assertEqual(find().status_code, 502)
            self.assertEqual([find().json()["substitutions"] for _ in range(2)], [[swap], [swap]])
            self.assertEqual(find(missing_ingredients=[]).json()["substitutions"], [])
            self.assertEqual(ask.call_count, 2)
            with patch.object(settings, "LIMIT_SWAPS_PER_HOUR", 2):
                self.assertEqual(find(title="Another").status_code, 429)

    def test_photo_and_chat_are_limited(self):
        recipe = routes._to_recipe(RECIPE).model_dump()
        with patch.object(settings, "LIMIT_PHOTOS_PER_HOUR", 1), patch.object(
            settings, "LIMIT_CHATS_PER_HOUR", 1
        ), patch.object(
            routes, "image_analysis_node", return_value={"detected_ingredients": ["egg"]}
        ) as photo, patch.object(
            routes, "recipe_chat_agent", return_value={"answer": "Yes."}
        ) as chat:
            for path, body in (
                ("detect-ingredients", {"image_data": "abc"}),
                ("recipe-chat", {"recipe": recipe, "question": "?"}),
            ):
                codes = [self.client.post(f"/api/{path}", json=body).status_code for _ in range(2)]
                self.assertEqual(codes, [200, 429])
        self.assertEqual((photo.call_count, chat.call_count), (1, 1))

    def adapt(self, reply, profile=None):
        recipe = {
            **routes._to_recipe(RECIPE).model_dump(),
            "ingredients": ["2 cloves garlic", "1 tbsp oil"],
            "instructions": ["Heat the oil.", "Fry the garlic."],
        }
        body = {
            "recipe": recipe,
            "swaps": [{"ingredient": "2 cloves garlic", "substitute": "shallot"}],
            "dietary_profile": profile or {},
        }
        with patch.object(method_adapter, "ask", return_value=json.dumps(reply)):
            return self.client.post("/api/adapt-method", json=body)

    def test_method_follows_a_swap(self):
        response = self.adapt({"amounts": ["1 shallot"], "steps": {"2": "Fry the shallot."}})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {
            "amounts": ["1 shallot"], "instructions": ["Heat the oil.", "Fry the shallot."],
        })

    def test_unusable_or_unsafe_method_is_refused(self):
        steps, dairy = {"2": "Fry the shallot."}, {"allergies": ["dairy"]}
        for reply in (
            ["not an object"],
            {"amounts": ["1 shallot"]},
            {"amounts": ["1 shallot"], "steps": {"2": None}},
            {"amounts": ["1 shallot"], "steps": {**steps, "3": "Serve."}},
            {"amounts": [], "steps": steps},
            {"amounts": ["1 shallot"], "steps": {"2": "Fry in butter."}},
            {"amounts": ["1 shallot in butter"], "steps": steps},
        ):
            with self.subTest(reply=reply):
                self.assertEqual(self.adapt(reply, dairy).status_code, 502)

    def test_oversized_requests_are_refused(self):
        big = b"x" * (MAX_BODY_BYTES + 1)
        for content in (big, iter([big])):  # with and without a length header
            response = self.client.post(
                "/api/detect-ingredients", content=content, headers={"origin": "https://a.b"}
            )
            self.assertEqual(response.status_code, 413)
            self.assertIn("too large", response.json()["detail"])
            self.assertEqual(response.headers["access-control-allow-origin"], "*")
        many = self.client.post("/api/generate-recipes", json={"ingredients": ["a"] * 41})
        self.assertEqual(many.status_code, 422)

    def test_chat_request_is_kept_short(self):
        recipe = routes._to_recipe(RECIPE).model_dump()
        history = [{"role": "user", "content": str(i) + "x" * 5000} for i in range(12)]
        request = RecipeChatRequest(recipe=recipe, question="?", chat_history=history)
        self.assertEqual(len(request.chat_history), 10)
        self.assertEqual(request.chat_history[-1].content[:2], "11")
        self.assertEqual(len(request.chat_history[0].content), 4000)
        for change in ({"question": "x" * 501}, {"recipe": {**recipe, "instructions": ["x" * 20_001]}}):
            with self.assertRaises(ValueError):
                RecipeChatRequest(**{"recipe": recipe, "question": "?", **change})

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


class FakeTable:
    """Just enough of a Supabase query to keep rows and filter them."""

    def __init__(self, rows, unique):
        self.rows, self.unique, self.tests, self.act = rows, unique, [], lambda found: found

    def select(self, _columns):
        return self

    def match(self, values):
        self.tests.append(lambda r: all(r.get(k) == v for k, v in values.items()))
        return self

    def in_(self, column, values):
        self.tests.append(lambda r: r[column] in values)
        return self

    def order(self, *_args, **_options):
        return self

    def insert(self, row):
        new = {"id": str(len(self.rows) + 1), "created_at": "now", **row}
        self.act = lambda _found: self.rows.append(new) or [new]
        return self

    def update(self, values):
        self.act = lambda found: [r.update(values) or r for r in found]
        return self

    def delete(self):
        def act(found):
            self.rows[:] = [r for r in self.rows if r not in found]
            return found
        self.act = act
        return self

    def upsert(self, rows, on_conflict, ignore_duplicates=False):
        def act(_found):
            for row in rows:
                same = [r for r in self.rows if all(r[c] == row[c] for c in on_conflict.split(","))]
                if not same:
                    self.rows.append(dict(row))
                elif not ignore_duplicates:
                    same[0].update(row)
        self.act = act
        return self

    def execute(self):
        return Mock(data=self.act([r for r in self.rows if all(t(r) for t in self.tests)]))


class AccountTests(unittest.TestCase):
    ANN, BEN = str(uuid.uuid4()), str(uuid.uuid4())
    RECIPE = {**RECIPE, "servings": 4, "source": "web", "missing_ingredients": []}

    def setUp(self):
        self.key = ec.generate_private_key(ec.SECP256R1())
        self.tables = {"saved_recipes": [], "shopping_items": []}
        db = DatabaseService.__new__(DatabaseService)
        db._client = Mock(table=lambda name: FakeTable(self.tables[name], name))
        self.db = db
        keys = Mock()
        keys.get_signing_key_from_jwt.return_value.key = self.key.public_key()
        for patcher in (
            patch.object(settings, "SUPABASE_URL", "https://db.example"),
            patch.object(accounts, "_keys", return_value=keys),
            patch.object(routes, "get_database_service", return_value=db),
        ):
            patcher.start()
            self.addCleanup(patcher.stop)
        self.client = TestClient(app)

    def token(self, user, key=None, algorithm="ES256", **changes):
        claims = {
            "sub": user, "aud": "authenticated", "iss": "https://db.example/auth/v1",
            "exp": time.time() + 600, **changes,
        }
        return jwt.encode({k: v for k, v in claims.items() if v is not None}, self.key if key is None else key, algorithm)

    def call(self, method, path, user=None, token=None, **body):
        token = token or (self.token(user) if user else None)
        headers = {"Authorization": f"Bearer {token}"} if token else {}
        return self.client.request(method, f"/api{path}", headers=headers, json=body or None)

    def item(self, text, done=False):
        return {"id": json.dumps(["Stew", text]), "text": text, "from": "Stew", "done": done}

    def test_only_a_genuine_token_is_accepted(self):
        bad = {
            "expired": self.token(self.ANN, exp=time.time() - 60),
            "never expires": self.token(self.ANN, exp=None),
            "no account": self.token(None),
            "another project": self.token(self.ANN, iss="https://other.example/auth/v1"),
            "not signed in": self.token(self.ANN, aud="anon"),
            "another key": self.token(self.ANN, key=ec.generate_private_key(ec.SECP256R1())),
            "shared secret": self.token(self.ANN, key="x" * 40, algorithm="HS256"),
            "unsigned": self.token(self.ANN, key="", algorithm="none"),
            "nonsense": "abc",
        }
        for name, token in bad.items():
            with self.subTest(name):
                # Not even with a browser's id: it must not fall back to that.
                for path in ("/recipes/saved?session_id=s", "/shopping"):
                    self.assertEqual(self.call("GET", path, token=token).status_code, 401)
        self.assertEqual(self.call("GET", "/shopping", self.ANN).status_code, 200)
        for method, path in (("GET", "/shopping"), ("POST", "/shopping"), ("DELETE", "/account")):
            self.assertEqual(self.call(method, path, items=[]).status_code, 401)

    def test_nobody_reaches_another_accounts_data(self):
        saved = self.call("POST", "/recipes/save", self.ANN, session_id="b", recipe=self.RECIPE)
        self.call("POST", "/shopping", self.ANN, items=[self.item("1 onion")])
        number = saved.json()["id"]
        self.assertNotIn("user_id", saved.json())

        for user in (self.BEN, None):
            self.assertEqual(self.call("GET", "/recipes/saved?session_id=b", user).json(), [])
            gone = self.call("POST", "/recipes/delete", user, session_id="b", recipe_id=number)
            self.assertEqual(gone.status_code, 404)
        self.call("POST", "/shopping", self.BEN, removed=[self.item("1 onion")["id"]])
        self.call("POST", "/shopping", self.BEN, items=[self.item("1 onion", done=True)])
        self.assertEqual(self.call("GET", "/shopping", self.ANN).json()["items"], [self.item("1 onion")])
        self.assertEqual(len(self.call("GET", "/recipes/saved", self.ANN).json()), 1)

    def test_signing_in_moves_what_the_browser_kept(self):
        for browser in ("b", "other"):
            self.call("POST", "/recipes/save", session_id=browser, recipe=self.RECIPE)
        self.call("POST", "/shopping", self.ANN, items=[self.item("2 eggs", done=True)])
        for _ in range(2):  # a repeat must not add anything twice
            claimed = self.call("POST", "/account/claim", self.ANN, session_id="b",
                                items=[self.item("1 onion"), self.item("2 eggs")])
        self.assertEqual(
            claimed.json()["items"], [self.item("2 eggs", done=True), self.item("1 onion")]
        )
        self.assertEqual(len(self.call("GET", "/recipes/saved", self.ANN).json()), 1)
        self.assertEqual(self.call("GET", "/recipes/saved?session_id=b").json(), [])
        self.assertEqual(len(self.call("GET", "/recipes/saved?session_id=other").json()), 1)

    def test_shopping_changes_touch_only_the_items_sent(self):
        send = lambda **body: self.call("POST", "/shopping", self.ANN, **body).json()["items"]
        send(items=[self.item("1 onion"), self.item("2 eggs"), self.item("salt")])
        send(items=[self.item("1 onion", done=True)])
        left = send(removed=[self.item("2 eggs")["id"]])
        self.assertEqual(left, [self.item("1 onion", done=True), self.item("salt")])

    def test_deleting_an_account(self):
        self.assertEqual(self.call("DELETE", "/account", self.ANN).status_code, 200)
        self.db._client.auth.admin.delete_user.assert_called_once_with(self.ANN)

        # Another device may still have a valid token for it.
        gone = Exception("violates foreign key constraint")
        gone.code = "23503"
        with patch.object(self.db, "change_shopping", side_effect=gone):
            response = self.call("POST", "/shopping", self.ANN, items=[self.item("salt")])
        self.assertEqual(response.status_code, 401)


if __name__ == "__main__":
    unittest.main()
