"""Shared restaurant discovery, availability, and ETA service logic."""

from __future__ import annotations

import math
import re
from typing import Any, Dict, List, Literal, Optional, Tuple

from pymongo.database import Database
from pymongo.errors import PyMongoError

from app.database import get_database
from app.services.exceptions import (
    NotFoundError,
    ServiceError,
    ValidationServiceError,
)

_RESTAURANT_ID_PATTERN = re.compile(r"^[A-Za-z0-9_-]{1,32}$")
_DEFAULT_PREP_MINUTES = 20
_DEFAULT_TRAVEL_MINUTES = 15
_DELIVERY_SPEED_KMH = 25.0
_PICKUP_HANDOFF_MINUTES = 5
_MIN_TRAVEL_MINUTES = 5

SortField = Literal["rating", "price_band", "name", "eta", "distance"]
SortOrder = Literal["asc", "desc"]


def _resolve_db(db: Optional[Database]) -> Database:
    return db if db is not None else get_database()


def validate_restaurant_id(restaurant_id: str) -> str:
    """Validate restaurant_id format to prevent malformed or injection inputs."""
    cleaned = restaurant_id.strip()
    if not _RESTAURANT_ID_PATTERN.match(cleaned):
        raise ValidationServiceError(
            "Invalid restaurant_id format. Expected 1-32 alphanumeric, '-' or '_' characters."
        )
    return cleaned


def validate_coordinates(
    user_lat: Optional[float],
    user_lng: Optional[float],
) -> Tuple[Optional[float], Optional[float]]:
    """Ensure latitude and longitude are either both omitted or both valid."""
    if (user_lat is None) != (user_lng is None):
        raise ValidationServiceError(
            "Both 'lat' and 'lng' must be provided together for distance-based ETA."
        )
    if user_lat is not None and not (-90.0 <= user_lat <= 90.0):
        raise ValidationServiceError("'lat' must be between -90 and 90.")
    if user_lng is not None and not (-180.0 <= user_lng <= 180.0):
        raise ValidationServiceError("'lng' must be between -180 and 180.")
    return user_lat, user_lng


def haversine_km(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    """Compute great-circle distance in kilometers between two WGS84 coordinates."""
    radius_km = 6371.0
    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    d_phi = math.radians(lat2 - lat1)
    d_lambda = math.radians(lng2 - lng1)

    a = (
        math.sin(d_phi / 2.0) ** 2
        + math.cos(phi1) * math.cos(phi2) * math.sin(d_lambda / 2.0) ** 2
    )
    c = 2.0 * math.atan2(math.sqrt(a), math.sqrt(1.0 - a))
    return radius_km * c


def calculate_eta(
    restaurant_lat: float,
    restaurant_lng: float,
    avg_prep_minutes: float,
    user_lat: Optional[float] = None,
    user_lng: Optional[float] = None,
) -> Dict[str, Any]:
    """Calculate delivery ETA using average prep time and optional user coordinates."""
    prep_minutes = max(1, round(avg_prep_minutes))

    if user_lat is not None and user_lng is not None:
        dist_km = round(
            haversine_km(restaurant_lat, restaurant_lng, user_lat, user_lng),
            2,
        )
        raw_travel = (dist_km / _DELIVERY_SPEED_KMH) * 60.0 + _PICKUP_HANDOFF_MINUTES
        travel_minutes = max(_MIN_TRAVEL_MINUTES, round(raw_travel))
        basis: Literal["distance_based", "default_estimate"] = "distance_based"
    else:
        dist_km = None
        travel_minutes = _DEFAULT_TRAVEL_MINUTES
        basis = "default_estimate"

    return {
        "prep_minutes": prep_minutes,
        "travel_minutes": travel_minutes,
        "distance_km": dist_km,
        "eta_minutes": prep_minutes + travel_minutes,
        "eta_basis": basis,
    }


def _compute_dish_stats(
    dishes: List[Dict[str, Any]],
) -> Dict[str, Dict[str, Any]]:
    """Aggregate dish availability and prep-time stats grouped by restaurant_id."""
    grouped: Dict[str, Dict[str, Any]] = {}
    for dish in dishes:
        rest_id = dish.get("restaurant_id")
        if not rest_id:
            continue
        entry = grouped.setdefault(
            rest_id,
            {
                "total_dishes": 0,
                "veg_dish_count": 0,
                "jain_friendly_count": 0,
                "prep_values": [],
            },
        )
        entry["total_dishes"] += 1
        if dish.get("veg_type") == "veg":
            entry["veg_dish_count"] += 1
        if dish.get("jain_friendly") is True:
            entry["jain_friendly_count"] += 1
        prep = dish.get("prep_minutes")
        if isinstance(prep, (int, float)) and prep >= 0:
            entry["prep_values"].append(float(prep))

    summary: Dict[str, Dict[str, Any]] = {}
    for rest_id, raw in grouped.items():
        preps = raw["prep_values"]
        avg_prep = (
            round(sum(preps) / len(preps), 1)
            if preps
            else float(_DEFAULT_PREP_MINUTES)
        )
        summary[rest_id] = {
            "total_dishes": raw["total_dishes"],
            "veg_dish_count": raw["veg_dish_count"],
            "jain_friendly_count": raw["jain_friendly_count"],
            "has_veg": raw["veg_dish_count"] > 0,
            "avg_prep_minutes": avg_prep,
            "min_prep_minutes": int(min(preps)) if preps else None,
            "max_prep_minutes": int(max(preps)) if preps else None,
        }
    return summary


def _empty_dish_stats() -> Dict[str, Any]:
    return {
        "total_dishes": 0,
        "veg_dish_count": 0,
        "jain_friendly_count": 0,
        "has_veg": False,
        "avg_prep_minutes": float(_DEFAULT_PREP_MINUTES),
        "min_prep_minutes": None,
        "max_prep_minutes": None,
    }


def _build_restaurant_summary(
    doc: Dict[str, Any],
    stats: Dict[str, Any],
    user_lat: Optional[float],
    user_lng: Optional[float],
) -> Dict[str, Any]:
    eta = calculate_eta(
        restaurant_lat=float(doc["lat"]),
        restaurant_lng=float(doc["lng"]),
        avg_prep_minutes=stats["avg_prep_minutes"],
        user_lat=user_lat,
        user_lng=user_lng,
    )
    return {
        "id": doc["id"],
        "name": doc["name"],
        "city": doc["city"],
        "cuisine": doc["cuisine"],
        "description": doc.get("description", ""),
        "lat": doc["lat"],
        "lng": doc["lng"],
        "rating": doc["rating"],
        "open_hours": doc["open_hours"],
        "is_open": bool(doc["is_open"]),
        "price_band": doc["price_band"],
        "has_veg": stats["has_veg"],
        "veg_dish_count": stats["veg_dish_count"],
        "jain_friendly_count": stats["jain_friendly_count"],
        "total_dishes": stats["total_dishes"],
        "eta": eta,
    }


def _build_safe_mongo_filter(
    q: Optional[str],
    city: Optional[str],
    cuisine: Optional[str],
    min_rating: Optional[float],
    price_band: Optional[int],
    min_price_band: Optional[int],
    max_price_band: Optional[int],
    is_open: Optional[bool],
) -> Dict[str, Any]:
    """Build a sanitized MongoDB filter using escaped regexes and explicit bounds."""
    query: Dict[str, Any] = {}

    if q is not None and q.strip():
        escaped = re.escape(q.strip())
        regex = {"$regex": escaped, "$options": "i"}
        query["$or"] = [
            {"name": regex},
            {"cuisine": regex},
            {"city": regex},
            {"description": regex},
        ]

    if city is not None and city.strip():
        query["city"] = {"$regex": f"^{re.escape(city.strip())}$", "$options": "i"}

    if cuisine is not None and cuisine.strip():
        query["cuisine"] = {
            "$regex": f"^{re.escape(cuisine.strip())}$",
            "$options": "i",
        }

    if min_rating is not None:
        query["rating"] = {"$gte": float(min_rating)}

    if price_band is not None:
        query["price_band"] = int(price_band)
    elif min_price_band is not None or max_price_band is not None:
        band_filter: Dict[str, int] = {}
        if min_price_band is not None:
            band_filter["$gte"] = int(min_price_band)
        if max_price_band is not None:
            band_filter["$lte"] = int(max_price_band)
        query["price_band"] = band_filter

    if is_open is not None:
        query["is_open"] = bool(is_open)

    return query


def list_restaurants(
    q: Optional[str] = None,
    city: Optional[str] = None,
    cuisine: Optional[str] = None,
    min_rating: Optional[float] = None,
    price_band: Optional[int] = None,
    min_price_band: Optional[int] = None,
    max_price_band: Optional[int] = None,
    veg_only: Optional[bool] = None,
    is_open: Optional[bool] = None,
    max_eta: Optional[int] = None,
    max_prep_minutes: Optional[int] = None,
    max_distance_km: Optional[float] = None,
    user_lat: Optional[float] = None,
    user_lng: Optional[float] = None,
    sort_by: SortField = "rating",
    sort_order: SortOrder = "desc",
    page: int = 1,
    page_size: int = 20,
    db: Optional[Database] = None,
) -> Dict[str, Any]:
    """Search, filter, sort, and paginate restaurants with veg availability and ETA."""
    validate_coordinates(user_lat, user_lng)
    if max_eta is not None and max_eta < 1:
        raise ValidationServiceError("'max_eta' must be at least 1 minute.")
    if max_prep_minutes is not None and max_prep_minutes < 1:
        raise ValidationServiceError("'max_prep_minutes' must be at least 1 minute.")
    if max_distance_km is not None:
        if max_distance_km <= 0:
            raise ValidationServiceError("'max_distance_km' must be greater than 0.")
        if user_lat is None or user_lng is None:
            raise ValidationServiceError(
                "'lat' and 'lng' are required when filtering by 'max_distance_km'."
            )
    if sort_by == "distance" and (user_lat is None or user_lng is None):
        raise ValidationServiceError(
            "'lat' and 'lng' are required when sorting by 'distance'."
        )

    if (
        min_price_band is not None
        and max_price_band is not None
        and min_price_band > max_price_band
    ):
        raise ValidationServiceError(
            "'min_price_band' cannot be greater than 'max_price_band'."
        )
    if price_band is not None and (
        min_price_band is not None or max_price_band is not None
    ):
        raise ValidationServiceError(
            "Provide either 'price_band' or 'min_price_band'/'max_price_band', not both."
        )

    mongo_filter = _build_safe_mongo_filter(
        q=q,
        city=city,
        cuisine=cuisine,
        min_rating=min_rating,
        price_band=price_band,
        min_price_band=min_price_band,
        max_price_band=max_price_band,
        is_open=is_open,
    )

    try:
        target_db = _resolve_db(db)
        rest_docs = list(target_db["restaurants"].find(mongo_filter, {"_id": 0}))
        if not rest_docs:
            return {
                "items": [],
                "total": 0,
                "page": page,
                "page_size": page_size,
                "total_pages": 0,
            }

        rest_ids = [doc["id"] for doc in rest_docs]
        dish_docs = list(
            target_db["dishes"].find(
                {"restaurant_id": {"$in": rest_ids}},
                {"_id": 0, "restaurant_id": 1, "veg_type": 1, "jain_friendly": 1, "prep_minutes": 1},
            )
        )
    except PyMongoError as exc:
        raise ServiceError(
            "Database query failed while searching restaurants.",
            status_code=503,
        ) from exc

    stats_by_rest = _compute_dish_stats(dish_docs)
    enriched: List[Dict[str, Any]] = []
    for doc in rest_docs:
        stats = stats_by_rest.get(doc["id"], _empty_dish_stats())
        if veg_only is True and not stats["has_veg"]:
            continue
        if veg_only is False and stats["has_veg"]:
            continue
        summary = _build_restaurant_summary(doc, stats, user_lat, user_lng)
        if max_eta is not None and summary["eta"]["eta_minutes"] > max_eta:
            continue
        if max_prep_minutes is not None and summary["eta"]["prep_minutes"] > max_prep_minutes:
            continue
        if (
            max_distance_km is not None
            and summary["eta"].get("distance_km") is not None
            and summary["eta"]["distance_km"] > max_distance_km
        ):
            continue
        enriched.append(summary)

    reverse = sort_order == "desc"
    if sort_by == "eta":
        enriched.sort(
            key=lambda item: (item["eta"]["eta_minutes"], item["id"]),
            reverse=reverse,
        )
    elif sort_by == "distance":
        enriched.sort(
            key=lambda item: (
                item["eta"]["distance_km"]
                if item["eta"].get("distance_km") is not None
                else float("inf"),
                item["id"],
            ),
            reverse=reverse,
        )
    elif sort_by == "name":
        enriched.sort(
            key=lambda item: (item["name"].lower(), item["id"]),
            reverse=reverse,
        )
    else:
        enriched.sort(
            key=lambda item: (item[sort_by], item["id"]),
            reverse=reverse,
        )

    total = len(enriched)
    total_pages = math.ceil(total / page_size) if total > 0 else 0
    offset = (page - 1) * page_size
    paginated_items = enriched[offset : offset + page_size]

    return {
        "items": paginated_items,
        "total": total,
        "page": page,
        "page_size": page_size,
        "total_pages": total_pages,
    }


def _fetch_restaurant_and_stats(
    restaurant_id: str,
    db: Optional[Database] = None,
) -> Tuple[Dict[str, Any], Dict[str, Any]]:
    cleaned_id = validate_restaurant_id(restaurant_id)
    try:
        target_db = _resolve_db(db)
        rest_doc = target_db["restaurants"].find_one({"id": cleaned_id}, {"_id": 0})
        if rest_doc is None:
            raise NotFoundError(f"Restaurant '{cleaned_id}' was not found.")
        dish_docs = list(
            target_db["dishes"].find(
                {"restaurant_id": cleaned_id},
                {"_id": 0, "restaurant_id": 1, "veg_type": 1, "jain_friendly": 1, "prep_minutes": 1},
            )
        )
    except NotFoundError:
        raise
    except PyMongoError as exc:
        raise ServiceError(
            "Database query failed while retrieving restaurant details.",
            status_code=503,
        ) from exc

    stats = _compute_dish_stats(dish_docs).get(cleaned_id, _empty_dish_stats())
    return rest_doc, stats


def get_restaurant_detail(
    restaurant_id: str,
    user_lat: Optional[float] = None,
    user_lng: Optional[float] = None,
    db: Optional[Database] = None,
) -> Dict[str, Any]:
    """Return full restaurant details, menu availability counts, and ETA."""
    validate_coordinates(user_lat, user_lng)
    rest_doc, stats = _fetch_restaurant_and_stats(restaurant_id, db=db)
    summary = _build_restaurant_summary(rest_doc, stats, user_lat, user_lng)
    accepting_orders = bool(rest_doc["is_open"]) and stats["total_dishes"] > 0

    return {
        **summary,
        "min_prep_minutes": stats["min_prep_minutes"],
        "max_prep_minutes": stats["max_prep_minutes"],
        "avg_prep_minutes": stats["avg_prep_minutes"],
        "accepting_orders": accepting_orders,
    }


def get_restaurant_availability(
    restaurant_id: str,
    user_lat: Optional[float] = None,
    user_lng: Optional[float] = None,
    db: Optional[Database] = None,
) -> Dict[str, Any]:
    """Return restaurant open/closed status, menu availability, and ETA breakdown."""
    validate_coordinates(user_lat, user_lng)
    rest_doc, stats = _fetch_restaurant_and_stats(restaurant_id, db=db)
    eta = calculate_eta(
        restaurant_lat=float(rest_doc["lat"]),
        restaurant_lng=float(rest_doc["lng"]),
        avg_prep_minutes=stats["avg_prep_minutes"],
        user_lat=user_lat,
        user_lng=user_lng,
    )

    is_open = bool(rest_doc["is_open"])
    has_menu = stats["total_dishes"] > 0
    accepting_orders = is_open and has_menu

    unavailable_reason: Optional[str] = None
    if not is_open:
        unavailable_reason = "Restaurant is currently closed."
    elif not has_menu:
        unavailable_reason = "Restaurant currently has no available dishes."

    return {
        "restaurant_id": rest_doc["id"],
        "name": rest_doc["name"],
        "is_open": is_open,
        "accepting_orders": accepting_orders,
        "open_hours": rest_doc["open_hours"],
        "total_dishes": stats["total_dishes"],
        "veg_dish_count": stats["veg_dish_count"],
        "jain_friendly_count": stats["jain_friendly_count"],
        "has_veg": stats["has_veg"],
        "eta": eta,
        "unavailable_reason": unavailable_reason,
    }
