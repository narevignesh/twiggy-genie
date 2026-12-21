"""User-scoped profile REST API routes."""

from typing import Any, Dict

from fastapi import APIRouter, Depends
from pymongo.database import Database

from app.api.dependencies import get_current_user, get_db
from app.schemas.profile import (
    UserProfilePatchRequest,
    UserProfileResponse,
    UserProfileUpdateRequest,
)
from app.services.profile_service import (
    get_user_profile,
    patch_user_profile,
    upsert_user_profile,
)

router = APIRouter(prefix="/api/profile", tags=["profile"])


@router.get("", response_model=UserProfileResponse)
def read_profile(
    current_user: Dict[str, Any] = Depends(get_current_user),
    db: Database = Depends(get_db),
):
    """Get the authenticated user's dietary, allergen, budget, and delivery profile."""
    user_id = current_user["id"]
    return get_user_profile(user_id=user_id, actor_user_id=user_id, db=db)


@router.put("", response_model=UserProfileResponse)
def replace_profile(
    payload: UserProfileUpdateRequest,
    current_user: Dict[str, Any] = Depends(get_current_user),
    db: Database = Depends(get_db),
):
    """Replace the authenticated user's profile preferences."""
    user_id = current_user["id"]
    return upsert_user_profile(
        user_id=user_id,
        payload=payload,
        actor_user_id=user_id,
        db=db,
    )


@router.patch("", response_model=UserProfileResponse)
def update_profile(
    payload: UserProfilePatchRequest,
    current_user: Dict[str, Any] = Depends(get_current_user),
    db: Database = Depends(get_db),
):
    """Partially update the authenticated user's profile preferences."""
    user_id = current_user["id"]
    return patch_user_profile(
        user_id=user_id,
        payload=payload,
        actor_user_id=user_id,
        db=db,
    )
