"""Pydantic schemas for order preview, confirmation, placement, tracking, and history."""

from datetime import datetime
from typing import List, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.cart import CartItemResponse, CartRestaurantInfo
from app.schemas.restaurant import ETAInfo

OrderStatus = Literal[
    "PLACED",
    "ACCEPTED",
    "PREPARING",
    "OUT_FOR_DELIVERY",
    "DELIVERED",
    "CANCELLED",
]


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


class OrderPlaceRequest(BaseModel):
    """Payload to place an order using an unexpired, single-use confirmation ID."""

    model_config = ConfigDict(extra="forbid")

    confirmation_id: str = Field(..., min_length=1, max_length=128)
    explicit_confirmed: bool = False


class OrderCancelRequest(BaseModel):
    """Optional cancellation reason payload."""

    model_config = ConfigDict(extra="forbid")

    reason: Optional[str] = Field(default=None, max_length=300)


class OrderStatusUpdateRequest(BaseModel):
    """Payload to advance an order through its simulated lifecycle."""

    model_config = ConfigDict(extra="forbid")

    status: OrderStatus
    note: Optional[str] = Field(default=None, max_length=300)


class OrderStatusHistoryEntry(BaseModel):
    """Single immutable status transition entry in order_status_history."""

    status: OrderStatus
    from_status: Optional[OrderStatus] = None
    note: Optional[str] = None
    changed_at: datetime


class OrderResponse(BaseModel):
    """Persisted immutable order snapshot and current status."""

    order_id: str
    user_id: str
    confirmation_id: str
    restaurant_id: str
    restaurant_name: str
    restaurant_city: str
    restaurant_cuisine: str
    items: List[CartItemResponse]
    item_count: int
    total_quantity: int
    subtotal: float
    delivery_fee: float
    grand_total: float
    currency: str
    delivery_address: Optional[str] = None
    eta: ETAInfo
    status: OrderStatus
    simulated_tracking: bool = True
    refund_supported: bool = False
    created_at: datetime
    updated_at: datetime
    cancelled_at: Optional[datetime] = None
    cancellation_reason: Optional[str] = None


class OrderTrackingResponse(OrderResponse):
    """Order details enriched with full persisted status transition history."""

    status_history: List[OrderStatusHistoryEntry]


class OrderHistoryResponse(BaseModel):
    """Paginated list of orders belonging to the authenticated user."""

    items: List[OrderResponse]
    total: int
    page: int
    page_size: int
    total_pages: int
