"""Shared authentication service functions for REST routes and future MCP tools."""

from datetime import datetime, timezone
import secrets
from typing import Any, Dict, Optional
import uuid

from pymongo import ASCENDING
from pymongo.database import Database
from pymongo.errors import DuplicateKeyError

from app.database import get_database
from app.schemas.auth import EvalTokenRequest, UserLoginRequest, UserRegisterRequest
from app.schemas.profile import normalize_allergens
from app.services.exceptions import ConflictError, UnauthorizedError
from app.utils.security import (
    create_access_token,
    decode_access_token,
    hash_password,
    verify_password,
)


def _resolve_db(db: Optional[Database]) -> Database:
    return db if db is not None else get_database()


def ensure_auth_indexes(db: Optional[Database] = None) -> None:
    """Create unique indexes on users.id, users.email, and user_profiles.user_id."""
    target_db = _resolve_db(db)
    target_db["users"].create_index([("id", ASCENDING)], unique=True, name="uq_user_id")
    target_db["users"].create_index([("email", ASCENDING)], unique=True, name="uq_user_email")
    target_db["user_profiles"].create_index(
        [("user_id", ASCENDING)], unique=True, name="uq_profile_user_id"
    )


def _public_user(doc: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "id": doc["id"],
        "name": doc["name"],
        "email": doc["email"],
        "created_at": doc["created_at"],
    }


def register_user(
    payload: UserRegisterRequest,
    db: Optional[Database] = None,
) -> Dict[str, Any]:
    """Register a new user, initialize their profile, and issue a JWT access token."""
    target_db = _resolve_db(db)
    users_col = target_db["users"]
    profiles_col = target_db["user_profiles"]
    ensure_auth_indexes(target_db)

    email = payload.email.strip().lower()
    if users_col.find_one({"email": email}, {"_id": 1}) is not None:
        raise ConflictError("An account with this email already exists.")

    now = datetime.now(timezone.utc)
    user_id = f"U{uuid.uuid4().hex[:12]}"
    user_doc = {
        "id": user_id,
        "name": payload.name.strip(),
        "email": email,
        "password_hash": hash_password(payload.password),
        "created_at": now,
    }

    try:
        users_col.insert_one(user_doc)
    except DuplicateKeyError as exc:
        raise ConflictError("An account with this email already exists.") from exc

    profile_doc = {
        "user_id": user_id,
        "diet": payload.diet,
        "allergens": normalize_allergens(payload.allergens),
        "budget": payload.budget,
        "city": payload.city.strip() if payload.city else None,
        "delivery_address": (
            payload.delivery_address.strip() if payload.delivery_address else None
        ),
        "lat": None,
        "lng": None,
        "updated_at": now,
    }
    profiles_col.update_one(
        {"user_id": user_id},
        {"$set": profile_doc},
        upsert=True,
    )

    access_token, expires_in = create_access_token(
        subject=user_id,
        extra_claims={"email": email, "scopes": ["mcp:tools"]},
    )
    return {
        "access_token": access_token,
        "token_type": "bearer",
        "expires_in": expires_in,
        "user": _public_user(user_doc),
    }


def authenticate_user(
    payload: UserLoginRequest,
    db: Optional[Database] = None,
) -> Dict[str, Any]:
    """Authenticate an existing user by email and password and issue a JWT token."""
    target_db = _resolve_db(db)
    email = payload.email.strip().lower()
    user_doc = target_db["users"].find_one({"email": email})
    if user_doc is None or not verify_password(
        payload.password, user_doc.get("password_hash", "")
    ):
        raise UnauthorizedError("Invalid email or password.")

    access_token, expires_in = create_access_token(
        subject=user_doc["id"],
        extra_claims={"email": email, "scopes": ["mcp:tools"]},
    )
    return {
        "access_token": access_token,
        "token_type": "bearer",
        "expires_in": expires_in,
        "user": _public_user(user_doc),
    }


def get_user_by_id(
    user_id: str,
    db: Optional[Database] = None,
) -> Dict[str, Any]:
    """Fetch a public user record by user_id."""
    target_db = _resolve_db(db)
    user_doc = target_db["users"].find_one(
        {"id": user_id},
        {"_id": 0, "password_hash": 0},
    )
    if user_doc is None:
        raise UnauthorizedError("User account not found.")
    return user_doc


def get_user_from_token(
    token: str,
    db: Optional[Database] = None,
) -> Dict[str, Any]:
    """Decode a Bearer JWT and return the authenticated user record."""
    claims = decode_access_token(token)
    return get_user_by_id(claims["sub"], db=db)


def create_evaluation_token(
    payload: EvalTokenRequest,
    db: Optional[Database] = None,
) -> Dict[str, str]:
    """Create a fresh isolated evaluation user and profile, returning an MCP-ready JWT."""
    target_db = _resolve_db(db)
    users_col = target_db["users"]
    profiles_col = target_db["user_profiles"]
    ensure_auth_indexes(target_db)

    now = datetime.now(timezone.utc)
    user_id = f"Ueval{uuid.uuid4().hex[:10]}"
    email = f"eval_{user_id.lower()}@eval.twiggy-genie.local"

    user_doc = {
        "id": user_id,
        "name": "Evaluation User",
        "email": email,
        "password_hash": hash_password(secrets.token_urlsafe(24)),
        "is_eval": True,
        "created_at": now,
    }
    users_col.insert_one(user_doc)

    profile_doc = {
        "user_id": user_id,
        "diet": payload.diet,
        "allergens": normalize_allergens(payload.allergens),
        "budget": payload.budget,
        "city": payload.city.strip() if payload.city else None,
        "delivery_address": (
            payload.delivery_address.strip() if payload.delivery_address else None
        ),
        "lat": payload.lat,
        "lng": payload.lng,
        "updated_at": now,
    }
    profiles_col.update_one(
        {"user_id": user_id},
        {"$set": profile_doc},
        upsert=True,
    )

    token, _ = create_access_token(
        subject=user_id,
        extra_claims={"email": email, "scopes": ["mcp:tools"], "eval": True},
    )
    return {"token": token}
