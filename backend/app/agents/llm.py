"""Shared chat-model access: OpenAI first, Gemini if OpenAI fails."""

from __future__ import annotations

import json
import logging
from typing import Any

from langchain_core.messages import BaseMessage
from langchain_google_genai import ChatGoogleGenerativeAI
from langchain_openai import ChatOpenAI

from app.config import settings

logger = logging.getLogger(__name__)


def ask(messages: list[BaseMessage], temperature: float) -> str:
    """Return the text reply from the first configured model that answers."""
    models: list[tuple[str, Any]] = []
    if settings.OPENAI_API_KEY:
        models.append((settings.OPENAI_MODEL, lambda: ChatOpenAI(
            model=settings.OPENAI_MODEL,
            api_key=settings.OPENAI_API_KEY,
            temperature=temperature,
            timeout=120,
            max_retries=1,
        )))
    if settings.GOOGLE_API_KEY:
        models.append((settings.GEMINI_MODEL, lambda: ChatGoogleGenerativeAI(
            model=settings.GEMINI_MODEL,
            google_api_key=settings.GOOGLE_API_KEY,
            temperature=temperature,
            timeout=120,
        )))
    if not models:
        raise RuntimeError("Set OPENAI_API_KEY or GOOGLE_API_KEY.")

    for position, (name, build) in enumerate(models, start=1):
        try:
            # ``.text`` also handles replies made of content blocks.
            return str(build().invoke(messages).text).strip()
        except Exception as exc:
            if position == len(models):
                raise
            logger.warning("%s failed, trying the next model: %s", name, exc)
    raise AssertionError("unreachable")


def parse_json_list(text: str) -> list[dict]:
    """Parse a JSON array of objects, tolerating a markdown code fence."""
    if "```" in text:
        text = text.split("```")[1].removeprefix("json").strip()
    data = json.loads(text)
    if not isinstance(data, list):
        raise ValueError("Expected a JSON array from the model.")
    return [item for item in data if isinstance(item, dict)]
