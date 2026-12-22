"""Pydantic schemas for user-scoped AI preference memory."""

from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator


def _clean_string_list(values: Optional[List[str]], max_items: int = 12) -> Optional[List[str]]:
    if values is None:
        return None
    seen = set()
    cleaned: List[str] = []
    for raw in values:
        item = str(raw).strip()
        lowered = item.lower()
        if item and lowered not in seen:
            seen.add(lowered)
            cleaned.append(item[:80])
            if len(cleaned) >= max_items:
                break
    return cleaned


class AgentMemoryPatchRequest(BaseModel):
    """Partial update payload for user-editable preference memory (PATCH /api/memory)."""

    model_config = ConfigDict(extra="forbid")

    favorite_cuisines: Optional[List[str]] = None
    preferred_spice_max: Optional[int] = Field(default=None, ge=1, le=5)
    favorite_dishes: Optional[List[str]] = None
    custom_notes: Optional[List[str]] = None

    @field_validator("favorite_cuisines", "favorite_dishes", "custom_notes")
    @classmethod
    def sanitize_lists(cls, v: Optional[List[str]]) -> Optional[List[str]]:
        return _clean_string_list(v)


class AgentMemoryResponse(BaseModel):
    """User-scoped preference memory returned by GET/PATCH/DELETE /api/memory."""

    user_id: str
    favorite_cuisines: List[str] = Field(default_factory=list)
    preferred_spice_max: Optional[int] = None
    favorite_dishes: List[str] = Field(default_factory=list)
    recent_restaurants: List[str] = Field(default_factory=list)
    custom_notes: List[str] = Field(default_factory=list)
    total_orders_learned: int = 0
    updated_at: datetime
