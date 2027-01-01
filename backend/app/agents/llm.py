"""Shared access to the Gemini models, with a backup if the first choice fails."""

from __future__ import annotations

import json
import logging

from langchain_core.messages import BaseMessage
from langchain_google_genai import ChatGoogleGenerativeAI

from app.config import settings

logger = logging.getLogger(__name__)


def ask(
    messages: list[BaseMessage],
    *,
    fast: bool = False,
    as_json: bool = False,
    thinking: str = "low",
) -> str:
    """Return the model's text reply.

    Args:
        messages: The conversation.
        fast: Use the cheaper model, for reading photos and sorting data.
        as_json: Make the model reply with valid JSON.
        thinking: "minimal", "low", "medium" or "high". Thinking is billed like the reply.
    """
    if not settings.GOOGLE_API_KEY:
        raise RuntimeError("Set GOOGLE_API_KEY.")

    first = settings.GEMINI_FAST_MODEL if fast else settings.GEMINI_MAIN_MODEL
    for name in (first, settings.GEMINI_BACKUP_MODEL):
        try:
            model = ChatGoogleGenerativeAI(
                model=name,
                google_api_key=settings.GOOGLE_API_KEY,
                thinking_level=thinking,
                response_mime_type="application/json" if as_json else None,
                timeout=60,
                max_retries=1,
            )
            # ``.text`` also handles replies made of content blocks.
            return str(model.invoke(messages).text).strip()
        except Exception as exc:
            if name == settings.GEMINI_BACKUP_MODEL:
                raise
            logger.warning("%s failed, trying the backup model: %s", name, exc)
    raise AssertionError("unreachable")


def parse_json_list(text: str) -> list[dict]:
    """Parse a JSON array of objects, tolerating a markdown code fence."""
    if "```" in text:
        text = text.split("```")[1].removeprefix("json").strip()
    data = json.loads(text)
    if not isinstance(data, list):
        raise ValueError("Expected a JSON array from the model.")
    return [item for item in data if isinstance(item, dict)]
