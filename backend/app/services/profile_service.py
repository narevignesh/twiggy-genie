"""Shared user profile service enforcing strict user-scoped ownership."""

from datetime import datetime, timezone
from typing import Any, Dict, Optional

from pymongo.client_session import ClientSession
from pymongo.database import Database

from app.database import get_database
from app.schemas.profile import UserProfilePatchRequest, UserProfileUpdateRequest
from app.services.exceptions import ForbiddenError, NotFoundError


def _resolve_db(db: Optional[Database]) -> Database:
    return db if db is not None else get_database()


def _assert_ownership(user_id: str, actor_user_id: Optional[str]) -> None:
    if actor_user_id is not None and actor_user_id != user_id:
        raise ForbiddenError("Access denied for another user's profile.")


def _serialize_profile(doc: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "user_id": doc["user_id"],
        "diet": doc.get("diet", "veg"),
        "allergens": doc.get("allergens", []),
        "budget": doc.get("budget"),
        "city": doc.get("city"),
        "delivery_address": doc.get("delivery_address"),
        "lat": doc.get("lat"),
        "lng": doc.get("lng"),
        "updated_at": doc["updated_at"],
    }


def get_user_profile(
    user_id: str,
    actor_user_id: Optional[str] = None,
    db: Optional[Database] = None,
    session: Optional[ClientSession] = None,
) -> Dict[str, Any]:
    """Return the authenticated user's profile, creating defaults if missing."""
    _assert_ownership(user_id, actor_user_id)
    target_db = _resolve_db(db)

    user_exists = (
        target_db["users"].find_one({"id": user_id}, {"_id": 1}, session=session)
        if session is not None
        else target_db["users"].find_one({"id": user_id}, {"_id": 1})
    )
    if user_exists is None:
        raise NotFoundError("User not found.")

    profile = (
        target_db["user_profiles"].find_one({"user_id": user_id}, {"_id": 0}, session=session)
        if session is not None
        else target_db["user_profiles"].find_one({"user_id": user_id}, {"_id": 0})
    )
    if profile is None:
        now = datetime.now(timezone.utc)
        profile = {
            "user_id": user_id,
            "diet": "veg",
            "allergens": [],
            "budget": None,
            "city": None,
            "delivery_address": None,
            "lat": None,
            "lng": None,
            "updated_at": now,
        }
        target_db["user_profiles"].update_one(
            {"user_id": user_id},
            {"$setOnInsert": profile},
            upsert=True,
        )
        profile = target_db["user_profiles"].find_one({"user_id": user_id}, {"_id": 0})

    return _serialize_profile(profile)


def upsert_user_profile(
    user_id: str,
    payload: UserProfileUpdateRequest,
    actor_user_id: Optional[str] = None,
    db: Optional[Database] = None,
) -> Dict[str, Any]:
    """Replace the authenticated user's profile preferences and delivery details."""
    _assert_ownership(user_id, actor_user_id)
    target_db = _resolve_db(db)

    if target_db["users"].find_one({"id": user_id}, {"_id": 1}) is None:
        raise NotFoundError("User not found.")

    now = datetime.now(timezone.utc)
    updated_doc = {
        "user_id": user_id,
        "diet": payload.diet,
        "allergens": payload.allergens,
        "budget": payload.budget,
        "city": payload.city,
        "delivery_address": payload.delivery_address,
        "lat": payload.lat,
        "lng": payload.lng,
        "updated_at": now,
    }
    target_db["user_profiles"].update_one(
        {"user_id": user_id},
        {"$set": updated_doc},
        upsert=True,
    )
    return _serialize_profile(updated_doc)


def patch_user_profile(
    user_id: str,
    payload: UserProfilePatchRequest,
    actor_user_id: Optional[str] = None,
    db: Optional[Database] = None,
) -> Dict[str, Any]:
    """Partially update only provided fields of the authenticated user's profile."""
    _assert_ownership(user_id, actor_user_id)
    target_db = _resolve_db(db)

    existing = get_user_profile(user_id=user_id, actor_user_id=actor_user_id, db=target_db)
    updates = payload.model_dump(exclude_unset=True)
    if not updates:
        return existing

    updates["updated_at"] = datetime.now(timezone.utc)
    target_db["user_profiles"].update_one(
        {"user_id": user_id},
        {"$set": updates},
    )
    refreshed = target_db["user_profiles"].find_one({"user_id": user_id}, {"_id": 0})
    return _serialize_profile(refreshed)
