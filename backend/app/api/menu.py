"""Menu and dish REST API routes."""

from typing import List, Optional

from fastapi import APIRouter, Depends, Query
from pymongo.database import Database

from app.api.dependencies import get_db
from app.schemas.menu import (
    DishDetailResponse,
    RestaurantMenuResponse,
    VegType,
)
from app.services.menu_service import (
    MenuSortField,
    MenuSortOrder,
    get_dish_detail,
    get_restaurant_menu,
)

router = APIRouter(tags=["menu"])


@router.get(
    "/api/restaurants/{restaurant_id}/menu",
    response_model=RestaurantMenuResponse,
)
def read_restaurant_menu(
    restaurant_id: str,
    q: Optional[str] = Query(default=None, min_length=1, max_length=100),
    veg_type: Optional[VegType] = Query(default=None),
    jain_friendly: Optional[bool] = Query(default=None),
    min_price: Optional[float] = Query(default=None, ge=0),
    max_price: Optional[float] = Query(default=None, ge=0),
    spice_level: Optional[int] = Query(default=None, ge=0, le=5),
    min_spice_level: Optional[int] = Query(default=None, ge=0, le=5),
    max_spice_level: Optional[int] = Query(default=None, ge=0, le=5),
    max_prep_minutes: Optional[int] = Query(default=None, ge=1, le=240),
    exclude_allergens: Optional[List[str]] = Query(default=None),
    sort_by: MenuSortField = Query(default="rating"),
    sort_order: MenuSortOrder = Query(default="desc"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
    db: Database = Depends(get_db),
):
    """Retrieve and filter a restaurant's menu by diet, price, spice, and allergens."""
    return get_restaurant_menu(
        restaurant_id=restaurant_id,
        q=q,
        veg_type=veg_type,
        jain_friendly=jain_friendly,
        min_price=min_price,
        max_price=max_price,
        spice_level=spice_level,
        min_spice_level=min_spice_level,
        max_spice_level=max_spice_level,
        max_prep_minutes=max_prep_minutes,
        exclude_allergens=exclude_allergens,
        sort_by=sort_by,
        sort_order=sort_order,
        page=page,
        page_size=page_size,
        db=db,
    )


@router.get("/api/dishes/{dish_id}", response_model=DishDetailResponse)
def read_dish_detail(
    dish_id: str,
    db: Database = Depends(get_db),
):
    """Retrieve detailed dish information including allergen and restaurant metadata."""
    return get_dish_detail(dish_id=dish_id, db=db)
