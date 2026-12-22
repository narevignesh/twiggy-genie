"""Authenticated REST API routes for user-scoped AI preference memory."""

from typing import Any, Dict

from fastapi import APIRouter, Depends
from pymongo.database import Database

from app.api.dependencies import get_current_user, get_db
from app.schemas.memory import AgentMemoryPatchRequest, AgentMemoryResponse
from app.services.memory_service import (
    clear_user_memory,
    get_user_memory,
    patch_user_memory,
)

router = APIRouter(prefix="/api/memory", tags=["memory"])


@router.get("", response_model=AgentMemoryResponse)
def read_preference_memory(
    current_user: Dict[str, Any] = Depends(get_current_user),
    db: Database = Depends(get_db),
):
    """Retrieve learned preference memory for the authenticated user."""
    return get_user_memory(
        user_id=current_user["id"],
        actor_user_id=current_user["id"],
        db=db,
    )


@router.patch("", response_model=AgentMemoryResponse)
def update_preference_memory(
    payload: AgentMemoryPatchRequest,
    current_user: Dict[str, Any] = Depends(get_current_user),
    db: Database = Depends(get_db),
):
    """Partially update preference memory for the authenticated user."""
    return patch_user_memory(
        user_id=current_user["id"],
        payload=payload,
        actor_user_id=current_user["id"],
        db=db,
    )


@router.delete("", response_model=AgentMemoryResponse)
def reset_preference_memory(
    current_user: Dict[str, Any] = Depends(get_current_user),
    db: Database = Depends(get_db),
):
    """Clear all stored preference memory for the authenticated user."""
    return clear_user_memory(
        user_id=current_user["id"],
        actor_user_id=current_user["id"],
        db=db,
    )
