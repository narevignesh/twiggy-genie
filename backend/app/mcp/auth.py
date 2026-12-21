"""Bearer JWT authentication and concurrency-safe user context for FastMCP."""

from __future__ import annotations

from typing import Callable

from mcp.server.auth.middleware.auth_context import get_access_token
from mcp.server.auth.provider import AccessToken, TokenVerifier
from pymongo.database import Database
from pymongo.errors import PyMongoError

from app.services.auth_service import get_user_by_id
from app.services.exceptions import UnauthorizedError
from app.utils.security import decode_access_token


class TwiggyTokenVerifier(TokenVerifier):
    """Verify Bearer JWT tokens using the shared backend security utilities."""

    def __init__(self, db_resolver: Callable[[], Database]) -> None:
        self._db_resolver = db_resolver

    async def verify_token(self, token: str) -> AccessToken | None:
        """Validate JWT signature, expiration, and backing user existence."""
        if not token or not token.strip():
            return None
        try:
            claims = decode_access_token(token.strip())
            user = get_user_by_id(claims["sub"], db=self._db_resolver())
        except (UnauthorizedError, PyMongoError, ValueError, RuntimeError):
            return None

        raw_scopes = claims.get("scopes")
        if isinstance(raw_scopes, list):
            scopes = [str(s) for s in raw_scopes if isinstance(s, str) and s.strip()]
        elif isinstance(claims.get("scope"), str):
            scopes = [s for s in claims["scope"].split() if s]
        else:
            scopes = []

        return AccessToken(
            token=token.strip(),
            client_id=user["id"],
            subject=user["id"],
            scopes=scopes,
            expires_at=int(claims["exp"]),
            claims={
                "email": user["email"],
                "name": user["name"],
            },
        )


def get_authenticated_user_id() -> str:
    """Read the authenticated user_id from the per-request MCP auth context."""
    access_token = get_access_token()
    if access_token is None or not access_token.subject:
        raise UnauthorizedError("Authentication required.")
    return access_token.subject
