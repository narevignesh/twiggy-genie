"""Pydantic schemas for authentication and user registration."""

from datetime import datetime
import re
from typing import List, Optional

from pydantic import BaseModel, Field, field_validator

from app.schemas.profile import (
    NormalizedDietType,
    _clean_optional_text,
    normalize_allergens,
)

_EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def _validate_email_value(value: str) -> str:
    normalized = value.strip().lower()
    if not _EMAIL_PATTERN.match(normalized):
        raise ValueError("Invalid email address format.")
    return normalized


class UserRegisterRequest(BaseModel):
    """Request payload for registering a new user."""

    name: str = Field(..., min_length=2, max_length=100)
    email: str = Field(..., min_length=5, max_length=254)
    password: str = Field(..., min_length=8, max_length=128)
    city: Optional[str] = Field(default=None, max_length=100)
    delivery_address: Optional[str] = Field(default=None, max_length=300)
    diet: NormalizedDietType = "veg"
    allergens: List[str] = Field(default_factory=list)
    budget: Optional[float] = Field(default=None, gt=0)

    @field_validator("allergens")
    @classmethod
    def clean_allergens(cls, v: List[str]) -> List[str]:
        return normalize_allergens(v)

    @field_validator("name")
    @classmethod
    def clean_name(cls, v: str) -> str:
        cleaned = v.strip()
        if len(cleaned) < 2:
            raise ValueError("Name must be at least 2 characters.")
        return cleaned

    @field_validator("email")
    @classmethod
    def clean_email(cls, v: str) -> str:
        return _validate_email_value(v)


class UserLoginRequest(BaseModel):
    """Request payload for user login."""

    email: str = Field(..., min_length=5, max_length=254)
    password: str = Field(..., min_length=1, max_length=128)

    @field_validator("email")
    @classmethod
    def clean_email(cls, v: str) -> str:
        return _validate_email_value(v)


class UserResponse(BaseModel):
    """Public representation of an authenticated user (never includes password_hash)."""

    id: str
    name: str
    email: str
    created_at: datetime


class TokenResponse(BaseModel):
    """JWT access token response returned on register and login."""

    access_token: str
    token_type: str = "bearer"
    expires_in: int
    user: UserResponse


class EvalTokenRequest(BaseModel):
    """Request payload for creating an isolated evaluation user and MCP bearer token."""

    diet: NormalizedDietType = "veg"
    allergens: List[str] = Field(default_factory=list)
    budget: Optional[float] = Field(default=None, gt=0)
    city: Optional[str] = Field(default=None, max_length=100)
    delivery_address: Optional[str] = Field(default=None, max_length=300)
    lat: Optional[float] = Field(default=None, ge=-90.0, le=90.0)
    lng: Optional[float] = Field(default=None, ge=-180.0, le=180.0)

    @field_validator("allergens")
    @classmethod
    def clean_allergens(cls, v: List[str]) -> List[str]:
        return normalize_allergens(v)

    @field_validator("city", "delivery_address")
    @classmethod
    def clean_text_fields(cls, v: Optional[str]) -> Optional[str]:
        return _clean_optional_text(v)


class EvalTokenResponse(BaseModel):
    """Response containing a scoped Bearer JWT token for REST and MCP access."""

    token: str
