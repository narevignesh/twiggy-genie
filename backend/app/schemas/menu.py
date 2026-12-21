"""Pydantic schemas for restaurant menu retrieval and dish details."""

from typing import List, Literal, Union

from pydantic import BaseModel, Field

VegType = Literal["veg", "egg", "nonveg"]


class DishResponse(BaseModel):
    """Dish metadata returned in restaurant menus and dish detail lookups."""

    id: str
    restaurant_id: str
    name: str
    veg_type: VegType
    jain_friendly: bool
    spice_level: int = Field(..., ge=0, le=5)
    allergens: List[str]
    has_allergens: bool
    price: Union[int, float]
    prep_minutes: int = Field(..., ge=0)
    rating: float


class DishDetailResponse(DishResponse):
    """Dish details enriched with parent restaurant status context."""

    restaurant_name: str
    restaurant_city: str
    restaurant_is_open: bool


class RestaurantMenuResponse(BaseModel):
    """Paginated restaurant menu response with restaurant context."""

    restaurant_id: str
    restaurant_name: str
    city: str
    cuisine: str
    is_open: bool
    items: List[DishResponse]
    total: int
    page: int
    page_size: int
    total_pages: int
