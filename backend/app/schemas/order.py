"""Pydantic schemas for order preview and confirmation workflows."""

from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.cart import CartItemResponse, CartRestaurantInfo
from app.schemas.restaurant import ETAInfo


class OrderPreviewRequest(BaseModel):
    """Optional delivery overrides for generating an order preview."""

    model_config = ConfigDict(extra="forbid")

    delivery_address: Optional[str] = Field(default=None, max_length=300)
    lat: Optional[float] = Field(default=None, ge=-90.0, le=90.0)
    lng: Optional[float] = Field(default=None, ge=-180.0, le=180.0)


class OrderPreviewResponse(BaseModel):
    """Itemized order preview with server-side totals, ETA, and confirmation token."""

    confirmation_id: str
    confirmation_expires_at: datetime
    requires_explicit_confirmation: bool
    confirmation_threshold_inr: float
    confirmation_reason: Optional[str] = None
    cart_id: str
    user_id: str
    restaurant: CartRestaurantInfo
    items: List[CartItemResponse]
    item_count: int
    total_quantity: int
    subtotal: float
    delivery_fee: float
    grand_total: float
    currency: str
    user_budget: Optional[float] = None
    delivery_address: Optional[str] = None
    eta: ETAInfo
    created_at: datetime
