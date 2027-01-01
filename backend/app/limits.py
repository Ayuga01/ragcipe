"""
Limits that keep the cost of a public API under control.

Counts live in this process's memory, so they start again when the server
restarts. The spending cap in Google AI Studio is the final safety net.
"""

from __future__ import annotations

import ipaddress
import math
import time
from collections import deque
from threading import Lock

from fastapi import HTTPException, Request
from starlette.responses import JSONResponse

from app.config import settings

_HOUR = 3600
_DAY = 24 * _HOUR

# Big enough for a 5 MB photo, which grows by a third when sent as text.
MAX_PHOTO_CHARS = 7_000_000
MAX_BODY_BYTES = 8_000_000

_PERSON_MESSAGE = {
    "search": "You've searched a lot. Try again in {wait}.",
    "photo": "You've sent a lot of photos. Try again in {wait}.",
    "chat": "You've asked a lot of questions. Try again in {wait}.",
    "swap": "You've opened a lot of recipes. Try again in {wait}.",
    "method": "You've used a lot of swaps. Try again in {wait}.",
}
_SITE_MESSAGE = {
    "search": "Ragcipe has reached its daily limit for recipe searches. Try again in {wait}.",
    "photo": "Ragcipe has reached its daily limit for photos. Try again in {wait}, or type your food.",
    "chat": "Ragcipe has reached its daily limit for questions. Try again in {wait}.",
    "swap": "Ragcipe has reached its daily limit for finding swaps. Try again in {wait}.",
    "method": "Ragcipe has reached its daily limit for swaps. Try again in {wait}.",
}


def _rules(action: str, person: str) -> list[tuple[tuple, int, int, str]]:
    """(counter, most allowed, seconds, message) for each limit on an action."""
    per_hour, per_day, site = {
        "search": (
            settings.LIMIT_SEARCHES_PER_HOUR,
            settings.LIMIT_SEARCHES_PER_DAY,
            settings.SITE_SEARCHES_PER_DAY,
        ),
        "photo": (settings.LIMIT_PHOTOS_PER_HOUR, None, settings.SITE_PHOTOS_PER_DAY),
        "chat": (settings.LIMIT_CHATS_PER_HOUR, None, settings.SITE_CHATS_PER_DAY),
        "swap": (settings.LIMIT_SWAPS_PER_HOUR, None, settings.SITE_SWAPS_PER_DAY),
        "method": (settings.LIMIT_METHODS_PER_HOUR, None, settings.SITE_METHODS_PER_DAY),
    }[action]
    rules = [((action, person, _HOUR), per_hour, _HOUR, _PERSON_MESSAGE[action])]
    if per_day is not None:
        rules.append(((action, person, _DAY), per_day, _DAY, _PERSON_MESSAGE[action]))
    rules.append(((action, "site", _DAY), site, _DAY, _SITE_MESSAGE[action]))
    return rules


def _wait(seconds: float) -> str:
    minutes = max(1, math.ceil(seconds / 60))
    if minutes < 60:
        return "1 minute" if minutes == 1 else f"{minutes} minutes"
    hours = math.ceil(minutes / 60)
    return "1 hour" if hours == 1 else f"{hours} hours"


def _person(request: Request) -> str:
    """The visitor's network address.

    Cloudflare, in front of Render, sets this header itself and replaces any
    value a visitor sends. X-Forwarded-For can be faked, so it is not used.
    """
    address = request.headers.get("cf-connecting-ip") or (
        request.client.host if request.client else "unknown"
    )
    try:
        ip = ipaddress.ip_address(address)
    except ValueError:
        return address
    # One home or phone gets a whole /64 of IPv6 addresses.
    return str(ipaddress.ip_network((ip, 64), strict=False)) if ip.version == 6 else str(ip)


class Limiter:
    def __init__(self) -> None:
        self._used: dict[tuple, deque[float]] = {}
        self._lock = Lock()
        self._next_tidy = 0.0

    def reset(self) -> None:
        with self._lock:
            self._used.clear()

    def charge(self, action: str, request: Request) -> None:
        """Count one use of ``action``, or refuse it with a 429."""
        now = time.monotonic()
        rules = _rules(action, _person(request))
        with self._lock:
            self._tidy(now)
            for key, most, seconds, message in rules:
                used = self._used.get(key, deque())
                while used and used[0] <= now - seconds:
                    used.popleft()
                if len(used) >= most:
                    wait = used[0] + seconds - now if used else seconds
                    raise HTTPException(
                        status_code=429,
                        detail=message.format(wait=_wait(wait)),
                        headers={"Retry-After": str(math.ceil(wait))},
                    )
            # Only count it once every limit has allowed it.
            for key, *_ in rules:
                self._used.setdefault(key, deque()).append(now)

    def _tidy(self, now: float) -> None:
        """Forget visitors who have not been back, so memory stays small."""
        if now < self._next_tidy:
            return
        self._next_tidy = now + _HOUR
        for key in [k for k, used in self._used.items() if not used or used[-1] <= now - k[2]]:
            del self._used[key]


limiter = Limiter()


class BodyLimitMiddleware:
    """Refuse oversized requests before they are read into memory."""

    def __init__(self, app) -> None:
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)

        detail = "That's too large to send. Photos can be up to 5 MB."
        length = dict(scope["headers"]).get(b"content-length", b"")
        if length.isdigit() and int(length) > MAX_BODY_BYTES:
            return await JSONResponse({"detail": detail}, status_code=413)(scope, receive, send)

        received = 0

        async def counted():
            # The length header can be missing, so count what really arrives.
            nonlocal received
            message = await receive()
            received += len(message.get("body", b""))
            if received > MAX_BODY_BYTES:
                raise HTTPException(status_code=413, detail=detail)
            return message

        await self.app(scope, counted, send)
