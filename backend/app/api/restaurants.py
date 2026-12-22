"""Restaurant discovery, filtering, availability, and ETA REST API routes."""

from typing import Optional

from fastapi import APIRouter, Depends, Query
from pymongo.database import Database

from app.api.dependencies import get_db
from app.schemas.restaurant import (
    RestaurantAvailabilityResponse,
    RestaurantDetailResponse,
    RestaurantListResponse,
)
from app.services.restaurant_service import (
    SortField,
    SortOrder,
    get_restaurant_availability,
    get_restaurant_detail,
    list_restaurants,
)

router = APIRouter(prefix="/api/restaurants", tags=["restaurants"])


@router.get("", response_model=RestaurantListResponse)
def search_restaurants(
    q: Optional[str] = Query(default=None, min_length=1, max_length=100),
    city: Optional[str] = Query(default=None, min_length=1, max_length=100),
    cuisine: Optional[str] = Query(default=None, min_length=1, max_length=100),
    min_rating: Optional[float] = Query(default=None, ge=0.0, le=5.0),
    price_band: Optional[int] = Query(default=None, ge=1, le=4),
    min_price_band: Optional[int] = Query(default=None, ge=1, le=4),
    max_price_band: Optional[int] = Query(default=None, ge=1, le=4),
    veg_only: Optional[bool] = Query(default=None),
    is_open: Optional[bool] = Query(default=None),
    max_eta: Optional[int] = Query(default=None, ge=1, le=300),
    max_prep_minutes: Optional[int] = Query(default=None, ge=1, le=240),
    max_distance_km: Optional[float] = Query(default=None, gt=0.0, le=500.0),
    lat: Optional[float] = Query(default=None, ge=-90.0, le=90.0),
    lng: Optional[float] = Query(default=None, ge=-180.0, le=180.0),
    sort_by: SortField = Query(default="rating"),
    sort_order: SortOrder = Query(default="desc"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    db: Database = Depends(get_db),
):
    """Search and filter restaurants with pagination, sorting, and delivery ETA."""
    return list_restaurants(
        q=q,
        city=city,
        cuisine=cuisine,
        min_rating=min_rating,
        price_band=price_band,
        min_price_band=min_price_band,
        max_price_band=max_price_band,
        veg_only=veg_only,
        is_open=is_open,
        max_eta=max_eta,
        max_prep_minutes=max_prep_minutes,
        max_distance_km=max_distance_km,
        user_lat=lat,
        user_lng=lng,
        sort_by=sort_by,
        sort_order=sort_order,
        page=page,
        page_size=page_size,
        db=db,
    )


@router.get("/{restaurant_id}", response_model=RestaurantDetailResponse)
def read_restaurant_detail(
    restaurant_id: str,
    lat: Optional[float] = Query(default=None, ge=-90.0, le=90.0),
    lng: Optional[float] = Query(default=None, ge=-180.0, le=180.0),
    db: Database = Depends(get_db),
):
    """Retrieve details, menu availability summary, and ETA for a restaurant."""
    return get_restaurant_detail(
        restaurant_id=restaurant_id,
        user_lat=lat,
        user_lng=lng,
        db=db,
    )


@router.get(
    "/{restaurant_id}/availability",
    response_model=RestaurantAvailabilityResponse,
)
def read_restaurant_availability(
    restaurant_id: str,
    lat: Optional[float] = Query(default=None, ge=-90.0, le=90.0),
    lng: Optional[float] = Query(default=None, ge=-180.0, le=180.0),
    db: Database = Depends(get_db),
):
    """Retrieve open/closed status, vegetarian menu counts, and ETA breakdown."""
    return get_restaurant_availability(
        restaurant_id=restaurant_id,
        user_lat=lat,
        user_lng=lng,
        db=db,
    )
