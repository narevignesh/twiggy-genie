"""Pydantic schemas for user profile preferences and delivery settings."""

from datetime import datetime
from typing import Annotated, Any, List, Literal, Optional

from pydantic import BaseModel, BeforeValidator, Field, field_validator

DietType = Literal["veg", "egg", "nonveg", "jain"]

_DIET_SYNONYMS = {
    "vegetarian": "veg",
    "eggetarian": "egg",
    "eggitarian": "egg",
    "non-veg": "nonveg",
    "non_veg": "nonveg",
    "non veg": "nonveg",
    "non-vegetarian": "nonveg",
}


def normalize_diet(value: Any) -> Any:
    """Normalize diet aliases (e.g. 'eggetarian' -> 'egg') before Literal validation."""
    if value is None or not isinstance(value, str):
        return value
    cleaned = value.strip().lower()
    return _DIET_SYNONYMS.get(cleaned, cleaned)


NormalizedDietType = Annotated[DietType, BeforeValidator(normalize_diet)]


_ALLERGEN_SYNONYMS = {
    "peanuts": "peanut",
    "eggs": "egg",
    "tree_nuts": "tree_nut",
    "tree nuts": "tree_nut",
    "tree-nut": "tree_nut",
    "tree-nuts": "tree_nut",
    "shellfishes": "shellfish",
    "soybeans": "soy",
    "soya": "soy",
}


def normalize_allergens(values: List[str]) -> List[str]:
    """Normalize allergen strings to canonical lowercase tokens preserving order."""
    seen = set()
    cleaned: List[str] = []
    for item in values:
        token = item.strip().lower()
        token = _ALLERGEN_SYNONYMS.get(token, token)
        if token and token not in seen:
            seen.add(token)
            cleaned.append(token)
    return cleaned


def _clean_optional_text(value: Optional[str]) -> Optional[str]:
    if value is None:
        return None
    cleaned = value.strip()
    return cleaned if cleaned else None


class UserProfileUpdateRequest(BaseModel):
    """Full profile replacement payload (PUT /api/profile)."""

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


class UserProfilePatchRequest(BaseModel):
    """Partial profile update payload (PATCH /api/profile)."""

    diet: Optional[NormalizedDietType] = None
    allergens: Optional[List[str]] = None
    budget: Optional[float] = Field(default=None, gt=0)
    city: Optional[str] = Field(default=None, max_length=100)
    delivery_address: Optional[str] = Field(default=None, max_length=300)
    lat: Optional[float] = Field(default=None, ge=-90.0, le=90.0)
    lng: Optional[float] = Field(default=None, ge=-180.0, le=180.0)

    @field_validator("allergens")
    @classmethod
    def clean_allergens(cls, v: Optional[List[str]]) -> Optional[List[str]]:
        if v is None:
            return None
        return normalize_allergens(v)

    @field_validator("city", "delivery_address")
    @classmethod
    def clean_text_fields(cls, v: Optional[str]) -> Optional[str]:
        return _clean_optional_text(v)


class UserProfileResponse(BaseModel):
    """User profile document returned by profile endpoints and services."""

    user_id: str
    diet: DietType
    allergens: List[str]
    budget: Optional[float] = None
    city: Optional[str] = None
    delivery_address: Optional[str] = None
    lat: Optional[float] = None
    lng: Optional[float] = None
    updated_at: datetime
