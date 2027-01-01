"""Remembers recent answers, so the same question isn't paid for twice."""

from __future__ import annotations

import json
import time
from collections import OrderedDict
from threading import Lock
from typing import Any

_DAY = 24 * 3600


def _plain(value: Any) -> Any:
    """The same value for the same choices, whatever order they were made in."""
    if isinstance(value, dict):
        return {k: _plain(v) for k, v in value.items()}
    if isinstance(value, list) and all(isinstance(v, str) for v in value):
        return sorted({v.strip().lower() for v in value})
    return value


def search_key(ingredients: list[str], profile: dict) -> str:
    return json.dumps([_plain(ingredients), _plain(profile)], sort_keys=True)


class Cache:
    """Answers kept in memory for a day. The oldest go first when it is full."""

    def __init__(self, size: int = 200, seconds: float = _DAY) -> None:
        self._size, self._seconds = size, seconds
        self._answers: OrderedDict[str, tuple[float, Any]] = OrderedDict()
        self._lock = Lock()

    def get(self, key: str) -> Any | None:
        with self._lock:
            kept = self._answers.get(key)
            if kept and time.monotonic() - kept[0] < self._seconds:
                return kept[1]
            self._answers.pop(key, None)
            return None

    def put(self, key: str, answer: Any) -> None:
        with self._lock:
            self._answers.pop(key, None)
            self._answers[key] = (time.monotonic(), answer)
            while len(self._answers) > self._size:
                self._answers.popitem(last=False)

    def clear(self) -> None:
        with self._lock:
            self._answers.clear()


searches = Cache()
swaps = Cache()
methods = Cache()
