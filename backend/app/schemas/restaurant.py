"""Pydantic schemas for restaurant discovery, availability, and ETA estimation."""

from typing import List, Literal, Optional

from pydantic import BaseModel, Field


class ETAInfo(BaseModel):
    """Estimated preparation, travel, and total delivery time."""

    prep_minutes: int = Field(..., ge=0)
    travel_minutes: int = Field(..., ge=0)
    distance_km: Optional[float] = Field(default=None, ge=0.0)
    eta_minutes: int = Field(..., ge=0)
    eta_basis: Literal["distance_based", "default_estimate"]


class RestaurantSummary(BaseModel):
    """Restaurant representation returned in search and listing responses."""

    id: str
    name: str
    city: str
    cuisine: str
    description: str
    lat: float
    lng: float
    rating: float
    open_hours: str
    is_open: bool
    price_band: int
    has_veg: bool
    veg_dish_count: int
    jain_friendly_count: int
    total_dishes: int
    eta: ETAInfo


class RestaurantDetailResponse(RestaurantSummary):
    """Detailed restaurant metadata including menu prep stats and order eligibility."""

    min_prep_minutes: Optional[int] = None
    max_prep_minutes: Optional[int] = None
    avg_prep_minutes: float
    accepting_orders: bool


class RestaurantAvailabilityResponse(BaseModel):
    """Restaurant availability, vegetarian dish summary, and ETA breakdown."""

    restaurant_id: str
    name: str
    is_open: bool
    accepting_orders: bool
    open_hours: str
    total_dishes: int
    veg_dish_count: int
    jain_friendly_count: int
    has_veg: bool
    eta: ETAInfo
    unavailable_reason: Optional[str] = None


class RestaurantListResponse(BaseModel):
    """Paginated list of restaurants matching search and filter criteria."""

    items: List[RestaurantSummary]
    total: int
    page: int
    page_size: int
    total_pages: int
