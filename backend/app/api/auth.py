"""Authentication REST API routes."""

from typing import Any, Dict

from fastapi import APIRouter, Depends, status
from pymongo.database import Database

from app.api.dependencies import get_current_user, get_db
from app.schemas.auth import (
    TokenResponse,
    UserLoginRequest,
    UserRegisterRequest,
    UserResponse,
)
from app.services.auth_service import authenticate_user, register_user

router = APIRouter(prefix="/api/auth", tags=["auth"])


@router.post(
    "/register",
    response_model=TokenResponse,
    status_code=status.HTTP_201_CREATED,
)
def register(
    payload: UserRegisterRequest,
    db: Database = Depends(get_db),
):
    """Register a new user account and return a Bearer JWT token."""
    return register_user(payload, db=db)


@router.post("/login", response_model=TokenResponse)
def login(
    payload: UserLoginRequest,
    db: Database = Depends(get_db),
):
    """Authenticate a user and return a Bearer JWT token."""
    return authenticate_user(payload, db=db)


@router.get("/me", response_model=UserResponse)
def read_current_user(
    current_user: Dict[str, Any] = Depends(get_current_user),
):
    """Return the currently authenticated user's account metadata."""
    return current_user
