"""
Who is asking.

Visitors sign in with Google through Supabase, which gives the browser a token
for about an hour at a time. The token is checked here with Supabase's public
keys, so a request can't claim to be somebody else.
"""

from __future__ import annotations

import logging
from functools import lru_cache
from typing import Annotated

import jwt
from fastapi import Depends, Header, HTTPException

from app.config import settings

logger = logging.getLogger(__name__)


@lru_cache(maxsize=1)
def _keys() -> jwt.PyJWKClient:
    return jwt.PyJWKClient(f"{settings.SUPABASE_URL}/auth/v1/.well-known/jwks.json", timeout=10)


def visitor(authorization: Annotated[str, Header()] = "") -> str | None:
    """The account id of a signed-in visitor, or None for one who isn't.

    A bad token is refused. Treating it as "not signed in" would save things
    outside the account without saying so.
    """
    if not authorization:
        return None
    token = authorization.removeprefix("Bearer ").strip()
    try:
        claims = jwt.decode(
            token,
            _keys().get_signing_key_from_jwt(token).key,
            algorithms=["ES256", "RS256"],
            audience="authenticated",
            issuer=f"{settings.SUPABASE_URL}/auth/v1",
            options={"require": ["exp", "sub"]},
            leeway=10,
        )
    except jwt.PyJWKClientConnectionError as exc:
        logger.error("Could not fetch the sign-in keys: %s", exc)
        raise HTTPException(503, "Accounts are unavailable. Try again in a minute.") from exc
    except jwt.PyJWTError as exc:
        raise HTTPException(401, "Your sign-in has expired. Sign in again.") from exc
    return claims["sub"]


def account(user_id: Annotated[str | None, Depends(visitor)]) -> str:
    """The account id, for things that only accounts have."""
    if user_id is None:
        raise HTTPException(401, "Sign in first.")
    return user_id


Visitor = Annotated[str | None, Depends(visitor)]
Account = Annotated[str, Depends(account)]
