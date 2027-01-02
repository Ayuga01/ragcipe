"""
Saved recipes, shopping lists and accounts in Supabase.

The backend's key can read every row, so each query here has to name the owner:
{"user_id": ...} for an account or {"session_id": ...} for a browser that isn't
signed in.
"""

import logging
import uuid

from supabase.client import Client, create_client

from app.config import settings

logger = logging.getLogger(__name__)

Owner = dict[str, str]


def _row(user_id: str, item: dict) -> dict:
    # Item ids hold quotes and commas, which are not safe in a filter.
    key = str(uuid.uuid5(uuid.NAMESPACE_URL, item["id"]))
    return {
        "user_id": user_id, "key": key, "item_id": item["id"],
        "text": item["text"], "recipe": item["from"], "done": item["done"],
    }


class DatabaseService:
    def __init__(self):
        if not settings.SUPABASE_URL or not settings.SUPABASE_KEY:
            logger.warning("Supabase URL or Key missing! Database operations will fail.")
            self._client: Client | None = None
        else:
            self._client = create_client(settings.SUPABASE_URL, settings.SUPABASE_KEY)

    @property
    def supabase(self) -> Client:
        if not self._client:
            raise ValueError("Supabase client not initialized.")
        return self._client

    # --- Saved recipes ---

    def save_recipe(self, owner: Owner, recipe: dict) -> dict:
        row = {**owner, "recipe_data": recipe, "title": recipe.get("title", "Untitled Recipe")}
        response = self.supabase.table("saved_recipes").insert(row).execute()
        return response.data[0] if response.data else {}

    def get_saved_recipes(self, owner: Owner) -> list[dict]:
        query = self.supabase.table("saved_recipes").select("*").match(owner)
        return query.order("created_at", desc=True).execute().data or []

    def delete_recipe(self, owner: Owner, recipe_id: str) -> bool:
        query = self.supabase.table("saved_recipes").delete().match({**owner, "id": recipe_id})
        return len(query.execute().data) > 0

    # --- Accounts ---

    def claim(self, user_id: str, session_id: str, items: list[dict]) -> None:
        """Move what a browser kept before signing in to the account."""
        self.supabase.table("saved_recipes").update(
            {"user_id": user_id, "session_id": None}
        ).match({"session_id": session_id}).execute()
        if items:
            # What the account already has stays as it is.
            self.supabase.table("shopping_items").upsert(
                [_row(user_id, item) for item in items],
                on_conflict="user_id,key", ignore_duplicates=True,
            ).execute()

    def delete_account(self, user_id: str) -> None:
        """Delete the account. The database deletes its recipes and list with it."""
        self.supabase.auth.admin.delete_user(user_id)

    # --- Shopping list ---

    def get_shopping(self, user_id: str) -> list[dict]:
        query = self.supabase.table("shopping_items").select("item_id, text, recipe, done")
        rows = query.match({"user_id": user_id}).order("created_at").order("key").execute().data
        return [
            {"id": r["item_id"], "text": r["text"], "from": r["recipe"], "done": r["done"]}
            for r in rows or []
        ]

    def change_shopping(self, user_id: str, items: list[dict], removed: list[str]) -> None:
        if items:
            self.supabase.table("shopping_items").upsert(
                [_row(user_id, item) for item in items], on_conflict="user_id,key"
            ).execute()
        if removed:
            keys = [str(uuid.uuid5(uuid.NAMESPACE_URL, item_id)) for item_id in removed]
            query = self.supabase.table("shopping_items").delete().match({"user_id": user_id})
            query.in_("key", keys).execute()


_instance: DatabaseService | None = None

def get_database_service() -> DatabaseService:
    global _instance
    if _instance is None:
        _instance = DatabaseService()
    return _instance
