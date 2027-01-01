"""
Application configuration using pydantic-settings.

Loads settings from environment variables and .env file.
"""

from pathlib import Path
from dotenv import load_dotenv

# Load variables into os.environ so LangChain (Tavily, etc.) can pick them up automatically
load_dotenv(Path(__file__).resolve().parent.parent / ".env")

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Central configuration for all API keys, model names, and paths."""

    model_config = SettingsConfigDict(
        env_file=str(Path(__file__).resolve().parent.parent / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # --- API Keys ---
    TAVILY_API_KEY: str = ""
    GOOGLE_API_KEY: str = ""

    # --- Model Defaults ---
    GEMINI_MAIN_MODEL: str = "gemini-helium"  # recipes, swaps and chat
    GEMINI_FAST_MODEL: str = "gemini-3.5-flash-lite"  # photos and web results
    GEMINI_BACKUP_MODEL: str = "gemini-3.8-flash"
    # Stored vectors only work with the model that made them: re-ingest after changing it.
    GEMINI_EMBEDDING_MODEL: str = "gemini-embedding-001"

    # --- Storage & DB ---
    SUPABASE_URL: str = ""
    SUPABASE_KEY: str = ""

    # --- Limits (see app/limits.py) ---
    # For one visitor. A search costs about 1 US cent.
    LIMIT_SEARCHES_PER_HOUR: int = 10
    LIMIT_SEARCHES_PER_DAY: int = 15
    LIMIT_PHOTOS_PER_HOUR: int = 20
    LIMIT_CHATS_PER_HOUR: int = 30
    LIMIT_SWAPS_PER_HOUR: int = 40  # recipes opened
    LIMIT_METHODS_PER_HOUR: int = 40  # steps rewritten for a swap
    # For everyone together.
    SITE_SEARCHES_PER_DAY: int = 30
    SITE_PHOTOS_PER_DAY: int = 300
    SITE_CHATS_PER_DAY: int = 300
    SITE_SWAPS_PER_DAY: int = 150
    SITE_METHODS_PER_DAY: int = 300

    # --- Admin ---
    # Recipe ingestion is disabled until this is set.
    ADMIN_TOKEN: str = ""

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        # Clean the Supabase URL if the user accidentally included the REST endpoint
        if self.SUPABASE_URL.endswith("/rest/v1/") or self.SUPABASE_URL.endswith("/rest/v1"):
            self.SUPABASE_URL = self.SUPABASE_URL.replace("/rest/v1/", "").replace("/rest/v1", "")
        self.SUPABASE_URL = self.SUPABASE_URL.rstrip("/")

# Singleton instance used throughout the application
settings = Settings()
