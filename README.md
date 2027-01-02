# Ragcipe

[![Tests](https://github.com/Ayuga01/ragcipe/actions/workflows/tests.yml/badge.svg)](https://github.com/Ayuga01/ragcipe/actions/workflows/tests.yml)

Recipes from what you already have. Type your ingredients or take a photo, say what you can't eat, and get real recipes that use them.

**Try it:** [ragcipe.vercel.app](https://ragcipe.vercel.app/)

[![The kitchen page: ingredients in a pan, a shelf of foods to add, and settings for diet, allergies, time and servings](docs/screenshots/kitchen.webp)](https://ragcipe.vercel.app/)

## What it does

- Finds ingredients in a photo.
- Understands other names for a food, such as "aloo", "brinjal" or "courgette".
- Searches 767 real recipes, and the web when too few of them fit.
- Respects allergies, diet, religious rules, cuisine and cooking time with fixed rules, not only the AI's word.
- Scales the amounts to the number of people.
- Suggests swaps for what you don't have, and rewrites the method when you use one.
- Keeps a shopping list of what's missing, sorted by aisle, that you can tick off or send to a phone.
- Answers questions about a recipe.
- Saves recipes, with your swaps.
- Keeps saved recipes and the shopping list on all your devices if you sign in with Google. You don't need an account for anything else.
- Links recipes to the page they came from.

Allergy checks can miss things. Always read the label.

## Screenshots

| Watch the search work | Pick a recipe |
| --- | --- |
| ![The pan over flames while the page shows which step the search is on](docs/screenshots/progress.webp) | ![Recipe cards showing the time, servings and how many ingredients are missing](docs/screenshots/recipes.webp) |
| **See what to get, and swap what you don't have** | **Cook with steps that match your swaps** |
| ![A recipe with swaps for missing ingredients, and a button that adds them to the shopping list](docs/screenshots/recipe.webp) | ![The method, updated for the swap, next to a box for questions](docs/screenshots/method.webp) |

It works on phones too:

<p>
  <img src="docs/screenshots/phone-kitchen.webp" width="260" alt="The kitchen page on a phone">
  <img src="docs/screenshots/phone-recipe.webp" width="260" alt="A recipe on a phone">
  <img src="docs/screenshots/phone-shopping.webp" width="260" alt="The shopping list on a phone, sorted by aisle, with one item ticked off">
</p>

## How it works

```text
photo ──> ingredients ──> recipe book search ──> (web search) ──> recipes ──> swaps, when one is opened
          (Gemini)        (keywords + meaning)   (Tavily)         (Gemini)    (Gemini)
```

The backend is FastAPI with a LangGraph flow, and the frontend is React with Vite. Recipes and their embeddings are stored in Supabase. The time, servings, amounts and links come from the recipe book and plain code, and every recipe and swap is checked against the user's restrictions before it is shown.

Saved recipes, shopping lists and accounts are in Supabase too. The browser signs in with Google through Supabase, and the backend checks that sign-in on every request before it reads or changes anything.

## Does the search work?

Search mixes keywords (BM25) with meaning (embeddings) using reciprocal rank fusion. `backend/benchmark_search.py` compares the mix with each half on its own. It takes random recipes, searches for up to five foods from each one, and checks whether that recipe comes back among the first 6 of 767.

| Searching by | Names used in the app, such as "spinach" (200 searches) | Other names, such as "palak" (69 searches) |
| --- | --- | --- |
| Keywords only | 88.5% | 100% |
| Meaning only | 75.5% | 79.7% |
| **Both, as in the app** | **84.0%** | **91.3%** |

The first run of this test showed that other names were a problem. `backend/app/food_names.py` now turns 144 of them into the usual one:

| Other names, in the app | Before | Now |
| --- | --- | --- |
| Right recipe among the first 6 found | 59.4% | 91.3% |
| Right recipe shown to the user | 26.1% | 56.5% |

Fewer are shown than found because the app then removes recipes that need more than five other foods. For names used in the app, 65% are shown.

With names the app knows, keywords alone do best. The mix is there for the names it doesn't know: before the list was added, keywords alone found 34.8% of the second group and the mix 59.4%. The list and the test share most of their names, so the second column shows that known names work, not how the app copes with new ones.

The scores are for comparing methods. A miss isn't always a bad result, as other recipes can suit the same foods.

## Project Layout

```text
backend/
  app/                  FastAPI app, LangGraph nodes, ingestion services
  data/recipes_tagged.json  the recipe book
  import_recipes.py     builds the recipe book from the Wikibooks Cookbook
  pyproject.toml        uv project metadata
  uv.lock
  supabase_*.sql        the database tables
  benchmark_search.py   measures the search
  tests/
frontend/
  src/                  React app and components
  tests/
.github/workflows/      runs the tests on every pull request
docs/screenshots/       the pictures in this file
```

## Backend Setup

```bash
cd backend
cp .env.example .env
uv sync
```

Fill in `backend/.env`:

```text
TAVILY_API_KEY=...
GOOGLE_API_KEY=...
SUPABASE_URL=...
SUPABASE_KEY=...
ADMIN_TOKEN=...
```

`GOOGLE_API_KEY` is required. It is used for recipes, swaps, chat, photos and embeddings. `TAVILY_API_KEY` is optional; if it is missing, the backend skips web search and still generates from local retrieval plus the user's ingredients.

`SUPABASE_KEY` must be the `service_role` key; keep it on the server. If Supabase is unreachable or empty, the backend searches `data/recipes_tagged.json` by keyword instead, and saved recipes are unavailable.

`ADMIN_TOKEN` is a password you choose. Recipe uploads are disabled until it is set.

The models can be changed with `GEMINI_MAIN_MODEL` (recipes, swaps and chat), `GEMINI_FAST_MODEL` (photos and web results) and `GEMINI_BACKUP_MODEL`; the defaults are in `app/config.py`.

A search costs about 1 US cent. The model only returns the lines of a recipe that change, swaps are found when a recipe is opened, and the same search is remembered for a day.

To control costs, each visitor can make 10 searches, 20 photo reads and 30 chat questions an hour (15 searches a day), and the whole site 30 searches a day. Change these with `LIMIT_SEARCHES_PER_HOUR`, `SITE_SEARCHES_PER_DAY` and the other limits in `app/config.py`. Counts are kept in memory and start again when the server restarts, so also set a spending cap in Google AI Studio.

For a new Supabase project, run `supabase_schema.sql` and then `supabase_accounts.sql` in its SQL editor first.

Run the API:

```bash
uv run uvicorn app.main:app --reload
```

Run the tests:

```bash
uv run python -m unittest discover tests
```

Open:

```text
http://localhost:8000/docs
http://localhost:8000/api/health
```

## Frontend Setup

```bash
cd frontend
npm install
npm run dev
```

Open:

```text
http://localhost:5173
```

The frontend uses Vite's `/api` proxy to talk to `http://localhost:8000`.

### Accounts

Signing in is optional: without an account, saved recipes belong to the browser. To turn accounts on:

1. In the [Google Auth Platform](https://console.cloud.google.com/auth/overview), create an OAuth client of type "Web application". Its redirect address is `https://your-project.supabase.co/auth/v1/callback`.
2. In Supabase, go to Authentication → Sign In / Providers → Google and enter the client ID and secret.
3. Under Authentication → URL Configuration, set the site address and add `http://localhost:5173/account` and `https://your-site/account` to the redirect URLs.
4. Copy `frontend/.env.example` to `frontend/.env` and fill it in. On Vercel, add the same two variables and deploy again.

The browser only gets a token that says who the visitor is. The backend checks it and reads the data, so the tables stay closed to browsers.

Check and test it:

```bash
npm run lint
npm test
```

## Ingest Recipes

Start the backend first, then ingest the recipes through the API. Ingesting the same file again updates it instead of adding duplicates:

```bash
cd backend
curl -H "X-Admin-Token: $ADMIN_TOKEN" -F "file=@data/recipes_tagged.json" http://localhost:8000/api/ingest-recipes
```

Check the collection:

```bash
curl http://localhost:8000/api/collection-stats
```

You can also upload the file from the Library page in the frontend.

Cuisine and diet filters need each recipe to have `cuisine` and `diet_type`.

Google's free plan limits embeddings per minute, so uploading the whole file at once fails on it. Split it into files of about 50 recipes and upload one a minute, or use a paid key.

## Recipe Data

The recipes come from the [Wikibooks Cookbook](https://en.wikibooks.org/wiki/Cookbook:Table_of_Contents), by its contributors, under [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/). `data/recipes_tagged.json` is an adapted version under the same licence, and each recipe keeps a link to its page.

`uv run python import_recipes.py` rebuilds the file. It keeps only recipes that state a cooking time, servings and difficulty, then adds cuisine and diet labels with an LLM and checks the diet labels against the ingredient rules in `app/dietary.py`.

## Main Flow

1. Start the backend with `uv run uvicorn app.main:app --reload`.
2. Start the frontend with `npm run dev`.
3. On the Kitchen page, type ingredients, upload a photo or use the camera.
4. Remove anything the photo got wrong, and set your diet, allergies and cuisine.
5. Choose Find recipes.
6. Open a recipe to see what to buy, possible swaps and the method, or ask a question about it.
7. Add what's missing to the shopping list, and tick it off on the List page.

## Notes

- Vector embeddings are stored in your Supabase project.
- `backend/.venv/`, `frontend/node_modules/`, `.env`, and OS/editor files are ignored by Git.
- Keep `backend/pyproject.toml` and `backend/uv.lock` as the Python dependency source of truth.

## Licence

The code is under the [MIT licence](LICENSE). The recipes in `backend/data/recipes_tagged.json` are not: they stay under [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/), as described in [Recipe Data](#recipe-data).
