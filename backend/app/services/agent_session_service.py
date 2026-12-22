"""User-scoped conversation session persistence for the Gemini AI agent."""

from __future__ import annotations

from datetime import datetime, timezone
import re
from typing import Any, Dict, List, Optional
import uuid

from pymongo import ASCENDING
from pymongo.database import Database
from pymongo.errors import PyMongoError

from app.database import get_database
from app.services.exceptions import (
    ForbiddenError,
    NotFoundError,
    ServiceError,
    ValidationServiceError,
)

_SESSION_ID_PATTERN = re.compile(r"^[A-Za-z0-9_-]{1,64}$")
_MAX_HISTORY_MESSAGES = 40


def _resolve_db(db: Optional[Database]) -> Database:
    return db if db is not None else get_database()


def validate_session_id(session_id: str) -> str:
    """Validate session_id format to prevent malformed or injection inputs."""
    cleaned = session_id.strip()
    if not _SESSION_ID_PATTERN.match(cleaned):
        raise ValidationServiceError(
            "Invalid session_id format. Expected 1-64 alphanumeric, '-' or '_' characters."
        )
    return cleaned


def ensure_agent_session_indexes(db: Optional[Database] = None) -> None:
    """Ensure unique index on agent_sessions.session_id and user_id lookup index."""
    target_db = _resolve_db(db)
    target_db["agent_sessions"].create_index(
        [("session_id", ASCENDING)], unique=True, name="uq_agent_session_id"
    )
    target_db["agent_sessions"].create_index(
        [("user_id", ASCENDING)], name="idx_agent_session_user_id"
    )


def get_or_create_session(
    user_id: str,
    session_id: Optional[str] = None,
    db: Optional[Database] = None,
) -> Dict[str, Any]:
    """Load an existing user-owned session or create a new one cleanly."""
    try:
        target_db = _resolve_db(db)
        ensure_agent_session_indexes(target_db)
        now = datetime.now(timezone.utc)

        if session_id is None:
            new_id = f"S_{uuid.uuid4().hex[:12]}"
            doc = {
                "session_id": new_id,
                "user_id": user_id,
                "messages": [],
                "pending_confirmation": None,
                "budget_cap": None,
                "created_at": now,
                "updated_at": now,
            }
            target_db["agent_sessions"].insert_one(doc)
            return doc

        cleaned_id = validate_session_id(session_id)
        existing = target_db["agent_sessions"].find_one(
            {"session_id": cleaned_id}, {"_id": 0}
        )
        if existing is None:
            doc = {
                "session_id": cleaned_id,
                "user_id": user_id,
                "messages": [],
                "pending_confirmation": None,
                "budget_cap": None,
                "created_at": now,
                "updated_at": now,
            }
            target_db["agent_sessions"].insert_one(doc)
            return doc

        if existing.get("user_id") != user_id:
            raise ForbiddenError("Access denied for another user's conversation session.")
        return existing
    except (ForbiddenError, ValidationServiceError):
        raise
    except PyMongoError as exc:
        raise ServiceError(
            "Database query failed while loading conversation session.",
            status_code=503,
        ) from exc


def append_session_turn(
    user_id: str,
    session_id: str,
    user_message: str,
    assistant_reply: str,
    tools_called: List[Dict[str, Any]],
    pending_confirmation: Optional[Dict[str, Any]],
    budget_cap: Optional[float] = None,
    db: Optional[Database] = None,
) -> Dict[str, Any]:
    """Persist user and assistant messages (never storing JWTs or secrets)."""
    cleaned_id = validate_session_id(session_id)
    try:
        target_db = _resolve_db(db)
        existing = target_db["agent_sessions"].find_one(
            {"session_id": cleaned_id}, {"_id": 0}
        )
        if existing is None:
            raise NotFoundError(f"Conversation session '{cleaned_id}' was not found.")
        if existing.get("user_id") != user_id:
            raise ForbiddenError("Access denied for another user's conversation session.")

        now = datetime.now(timezone.utc)
        messages = list(existing.get("messages") or [])
        messages.append(
            {
                "role": "user",
                "content": user_message,
                "tools_called": [],
                "created_at": now,
            }
        )
        messages.append(
            {
                "role": "assistant",
                "content": assistant_reply,
                "tools_called": tools_called,
                "created_at": now,
            }
        )
        if len(messages) > _MAX_HISTORY_MESSAGES:
            messages = messages[-_MAX_HISTORY_MESSAGES:]

        target_db["agent_sessions"].update_one(
            {"session_id": cleaned_id, "user_id": user_id},
            {
                "$set": {
                    "messages": messages,
                    "pending_confirmation": pending_confirmation,
                    "budget_cap": budget_cap,
                    "updated_at": now,
                }
            },
        )
        return {
            **existing,
            "messages": messages,
            "pending_confirmation": pending_confirmation,
            "budget_cap": budget_cap,
            "updated_at": now,
        }
    except (ForbiddenError, NotFoundError, ValidationServiceError):
        raise
    except PyMongoError as exc:
        raise ServiceError(
            "Database query failed while saving conversation turn.",
            status_code=503,
        ) from exc


def list_user_sessions(
    user_id: str,
    db: Optional[Database] = None,
) -> Dict[str, Any]:
    """List conversation sessions belonging strictly to the authenticated user."""
    try:
        target_db = _resolve_db(db)
        docs = list(
            target_db["agent_sessions"].find({"user_id": user_id}, {"_id": 0})
        )
    except PyMongoError as exc:
        raise ServiceError(
            "Database query failed while listing conversation sessions.",
            status_code=503,
        ) from exc

    docs.sort(key=lambda d: (d["updated_at"], d["session_id"]), reverse=True)
    items = [
        {
            "session_id": doc["session_id"],
            "user_id": doc["user_id"],
            "message_count": len(doc.get("messages") or []),
            "pending_confirmation_id": (
                doc["pending_confirmation"].get("confirmation_id")
                if isinstance(doc.get("pending_confirmation"), dict)
                else None
            ),
            "created_at": doc["created_at"],
            "updated_at": doc["updated_at"],
        }
        for doc in docs
    ]
    return {"items": items, "total": len(items)}


def get_user_session(
    user_id: str,
    session_id: str,
    db: Optional[Database] = None,
) -> Dict[str, Any]:
    """Retrieve a user-owned session with its multi-turn message history."""
    cleaned_id = validate_session_id(session_id)
    try:
        target_db = _resolve_db(db)
        doc = target_db["agent_sessions"].find_one(
            {"session_id": cleaned_id}, {"_id": 0}
        )
    except PyMongoError as exc:
        raise ServiceError(
            "Database query failed while retrieving conversation session.",
            status_code=503,
        ) from exc

    if doc is None:
        raise NotFoundError(f"Conversation session '{cleaned_id}' was not found.")
    if doc.get("user_id") != user_id:
        raise ForbiddenError("Access denied for another user's conversation session.")

    return {
        "session_id": doc["session_id"],
        "user_id": doc["user_id"],
        "message_count": len(doc.get("messages") or []),
        "pending_confirmation_id": (
            doc["pending_confirmation"].get("confirmation_id")
            if isinstance(doc.get("pending_confirmation"), dict)
            else None
        ),
        "created_at": doc["created_at"],
        "updated_at": doc["updated_at"],
        "messages": doc.get("messages") or [],
    }


def delete_user_session(
    user_id: str,
    session_id: str,
    db: Optional[Database] = None,
) -> None:
    """Delete a user-owned conversation session."""
    cleaned_id = validate_session_id(session_id)
    try:
        target_db = _resolve_db(db)
        doc = target_db["agent_sessions"].find_one(
            {"session_id": cleaned_id}, {"_id": 0, "user_id": 1}
        )
        if doc is None:
            raise NotFoundError(f"Conversation session '{cleaned_id}' was not found.")
        if doc.get("user_id") != user_id:
            raise ForbiddenError("Access denied for deleting another user's session.")
        target_db["agent_sessions"].delete_one(
            {"session_id": cleaned_id, "user_id": user_id}
        )
    except (ForbiddenError, NotFoundError, ValidationServiceError):
        raise
    except PyMongoError as exc:
        raise ServiceError(
            "Database query failed while deleting conversation session.",
            status_code=503,
        ) from exc
