"""FastAPI authentication and database dependencies for REST API routes."""

from typing import Any, Dict, Optional

from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pymongo.database import Database

from app.database import get_database
from app.services.auth_service import get_user_from_token
from app.services.exceptions import UnauthorizedError

_bearer_scheme = HTTPBearer(auto_error=False)


def get_db() -> Database:
    """FastAPI dependency providing the MongoDB database handle."""
    return get_database()


def get_current_user(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(_bearer_scheme),
    db: Database = Depends(get_db),
) -> Dict[str, Any]:
    """Authenticate the caller via Bearer JWT and return the user document."""
    if (
        credentials is None
        or credentials.scheme.lower() != "bearer"
        or not credentials.credentials
    ):
        raise UnauthorizedError("Missing Bearer authentication token.")
    return get_user_from_token(credentials.credentials, db=db)
