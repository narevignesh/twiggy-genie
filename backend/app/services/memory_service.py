"""User-scoped preference memory service (advisory context only)."""

from __future__ import annotations

from datetime import datetime, timezone
import re
from typing import Any, Dict, List, Optional

from pymongo import ASCENDING
from pymongo.database import Database
from pymongo.errors import PyMongoError

from app.database import get_database
from app.schemas.memory import AgentMemoryPatchRequest, _clean_string_list
from app.services.exceptions import ForbiddenError, ServiceError

_MAX_MEMORY_ITEMS = 10


def _resolve_db(db: Optional[Database]) -> Database:
    return db if db is not None else get_database()


def _assert_memory_ownership(user_id: str, actor_user_id: Optional[str]) -> None:
    if actor_user_id is not None and actor_user_id != user_id:
        raise ForbiddenError("Access denied for another user's preference memory.")


def ensure_memory_indexes(db: Optional[Database] = None) -> None:
    """Create unique index on agent_memories.user_id."""
    target_db = _resolve_db(db)
    target_db["agent_memories"].create_index(
        [("user_id", ASCENDING)], unique=True, name="uq_memory_user_id"
    )


def _empty_memory(user_id: str) -> Dict[str, Any]:
    return {
        "user_id": user_id,
        "favorite_cuisines": [],
        "preferred_spice_max": None,
        "favorite_dishes": [],
        "recent_restaurants": [],
        "custom_notes": [],
        "total_orders_learned": 0,
        "updated_at": datetime.now(timezone.utc),
    }


def _serialize_memory(doc: Optional[Dict[str, Any]], user_id: str) -> Dict[str, Any]:
    if doc is None:
        return _empty_memory(user_id)
    return {
        "user_id": doc["user_id"],
        "favorite_cuisines": list(doc.get("favorite_cuisines") or []),
        "preferred_spice_max": doc.get("preferred_spice_max"),
        "favorite_dishes": list(doc.get("favorite_dishes") or []),
        "recent_restaurants": list(doc.get("recent_restaurants") or []),
        "custom_notes": list(doc.get("custom_notes") or []),
        "total_orders_learned": int(doc.get("total_orders_learned") or 0),
        "updated_at": doc.get("updated_at") or datetime.now(timezone.utc),
    }


def get_user_memory(
    user_id: str,
    actor_user_id: Optional[str] = None,
    db: Optional[Database] = None,
) -> Dict[str, Any]:
    """Return learned/saved preference memory for the authenticated user."""
    _assert_memory_ownership(user_id, actor_user_id)
    try:
        target_db = _resolve_db(db)
        doc = target_db["agent_memories"].find_one({"user_id": user_id}, {"_id": 0})
        return _serialize_memory(doc, user_id)
    except PyMongoError as exc:
        raise ServiceError(
            "Database query failed while retrieving preference memory.",
            status_code=503,
        ) from exc


def patch_user_memory(
    user_id: str,
    payload: AgentMemoryPatchRequest,
    actor_user_id: Optional[str] = None,
    db: Optional[Database] = None,
) -> Dict[str, Any]:
    """Update editable fields of the authenticated user's preference memory."""
    _assert_memory_ownership(user_id, actor_user_id)
    try:
        target_db = _resolve_db(db)
        ensure_memory_indexes(target_db)
        existing = target_db["agent_memories"].find_one({"user_id": user_id}, {"_id": 0})
        base = _serialize_memory(existing, user_id)

        updates = payload.model_dump(exclude_unset=True)
        for key, value in updates.items():
            base[key] = value
        base["updated_at"] = datetime.now(timezone.utc)

        target_db["agent_memories"].update_one(
            {"user_id": user_id},
            {"$set": base},
            upsert=True,
        )
        return base
    except PyMongoError as exc:
        raise ServiceError(
            "Database query failed while updating preference memory.",
            status_code=503,
        ) from exc


def clear_user_memory(
    user_id: str,
    actor_user_id: Optional[str] = None,
    db: Optional[Database] = None,
) -> Dict[str, Any]:
    """Erase all learned preference memory for the authenticated user."""
    _assert_memory_ownership(user_id, actor_user_id)
    try:
        target_db = _resolve_db(db)
        target_db["agent_memories"].delete_one({"user_id": user_id})
        return _empty_memory(user_id)
    except PyMongoError as exc:
        raise ServiceError(
            "Database query failed while clearing preference memory.",
            status_code=503,
        ) from exc


def _merge_recent(existing: List[str], additions: List[str]) -> List[str]:
    combined = [item for item in additions if item] + list(existing or [])
    return _clean_string_list(combined, max_items=_MAX_MEMORY_ITEMS) or []


def learn_from_placed_order(
    user_id: str,
    order_doc: Dict[str, Any],
    db: Optional[Database] = None,
) -> None:
    """Best-effort update of preference memory from a successfully placed order."""
    try:
        target_db = _resolve_db(db)
        ensure_memory_indexes(target_db)
        existing = _serialize_memory(
            target_db["agent_memories"].find_one({"user_id": user_id}, {"_id": 0}),
            user_id,
        )

        restaurant_id = order_doc.get("restaurant_id")
        restaurant_name = order_doc.get("restaurant_name")
        cuisines: List[str] = []
        if restaurant_id:
            rest = target_db["restaurants"].find_one({"id": restaurant_id}, {"_id": 0, "cuisine": 1})
            if rest and rest.get("cuisine"):
                cuisines.append(str(rest["cuisine"]))

        dish_names: List[str] = []
        spice_levels: List[int] = []
        for item in order_doc.get("items") or []:
            if item.get("name"):
                dish_names.append(str(item["name"]))
            if item.get("dish_id"):
                dish = target_db["dishes"].find_one({"id": item["dish_id"]}, {"_id": 0, "spice_level": 1})
                if dish and isinstance(dish.get("spice_level"), int):
                    spice_levels.append(int(dish["spice_level"]))

        preferred_spice = existing.get("preferred_spice_max")
        if spice_levels:
            max_order_spice = max(spice_levels)
            preferred_spice = (
                max_order_spice
                if preferred_spice is None
                else round((int(preferred_spice) + max_order_spice) / 2)
            )

        updated = {
            "user_id": user_id,
            "favorite_cuisines": _merge_recent(existing["favorite_cuisines"], cuisines),
            "preferred_spice_max": preferred_spice,
            "favorite_dishes": _merge_recent(existing["favorite_dishes"], dish_names),
            "recent_restaurants": _merge_recent(
                existing["recent_restaurants"],
                [str(restaurant_name)] if restaurant_name else [],
            ),
            "custom_notes": existing["custom_notes"],
            "total_orders_learned": int(existing["total_orders_learned"]) + 1,
            "updated_at": datetime.now(timezone.utc),
        }
        target_db["agent_memories"].update_one(
            {"user_id": user_id},
            {"$set": updated},
            upsert=True,
        )
    except PyMongoError:
        return


def learn_from_user_message(
    user_id: str,
    user_message: str,
    db: Optional[Database] = None,
) -> None:
    """Capture explicit soft taste notes from chat (never modifies diet/allergens/budget)."""
    cleaned = (user_message or "").strip()
    if not cleaned:
        return

    note: Optional[str] = None
    lowered = cleaned.lower()
    if re.search(r"\b(not too spicy|less spicy|mild spice|low spice|no spice)\b", lowered):
        note = "Prefers mild or less spicy food"
    elif re.search(r"\b(extra spicy|very spicy|love spicy|spicy food)\b", lowered):
        note = "Enjoys spicy dishes"
    elif re.search(r"\b(i usually like|i prefer|my favorite cuisine is|remember that i like)\b", lowered):
        note = cleaned[:80]

    if note is None:
        return

    try:
        target_db = _resolve_db(db)
        ensure_memory_indexes(target_db)
        existing = _serialize_memory(
            target_db["agent_memories"].find_one({"user_id": user_id}, {"_id": 0}),
            user_id,
        )
        updated_notes = _merge_recent(existing["custom_notes"], [note])
        updated_spice = existing["preferred_spice_max"]
        if note == "Prefers mild or less spicy food":
            updated_spice = 2
        elif note == "Enjoys spicy dishes":
            updated_spice = 5

        existing["custom_notes"] = updated_notes
        existing["preferred_spice_max"] = updated_spice
        existing["updated_at"] = datetime.now(timezone.utc)
        target_db["agent_memories"].update_one(
            {"user_id": user_id},
            {"$set": existing},
            upsert=True,
        )
    except PyMongoError:
        return
