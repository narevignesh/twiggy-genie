"""Pydantic schemas for user-scoped cart management and pricing."""

from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel, ConfigDict, Field


class CartAddItemRequest(BaseModel):
    """Payload for adding a dish to the authenticated user's cart."""

    model_config = ConfigDict(extra="forbid")

    dish_id: str = Field(..., min_length=1, max_length=32)
    restaurant_id: Optional[str] = Field(default=None, min_length=1, max_length=32)
    quantity: int = Field(..., ge=1, le=50)
    replace_quantity: bool = False
    replace_cart: bool = False


class CartUpdateItemRequest(BaseModel):
    """Payload for updating the quantity of an existing cart item."""

    model_config = ConfigDict(extra="forbid")

    quantity: int = Field(..., ge=1, le=50)


class CartRestaurantInfo(BaseModel):
    """Summary of the single restaurant associated with a populated cart."""

    id: str
    name: str
    city: str
    cuisine: str
    is_open: bool


class CartItemResponse(BaseModel):
    """Line item inside a user's cart with server-computed pricing."""

    dish_id: str
    name: str
    veg_type: str
    jain_friendly: bool
    allergens: List[str]
    quantity: int
    unit_price: float
    item_subtotal: float


class CartResponse(BaseModel):
    """Full cart representation with decimal-safe totals and currency."""

    cart_id: str
    user_id: str
    restaurant: Optional[CartRestaurantInfo] = None
    items: List[CartItemResponse]
    item_count: int
    total_quantity: int
    subtotal: float
    delivery_fee: float
    grand_total: float
    currency: str
    version: int = 1
    updated_at: datetime
