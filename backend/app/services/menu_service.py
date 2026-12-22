"""Shared menu and dish query service for REST routes and future MCP tools."""

from __future__ import annotations

import math
import re
from typing import Any, Dict, List, Literal, Optional

from pymongo.database import Database
from pymongo.errors import PyMongoError

from app.database import get_database
from app.schemas.menu import VegType
from app.schemas.profile import normalize_allergens
from app.services.exceptions import (
    NotFoundError,
    ServiceError,
    ValidationServiceError,
)
from app.services.restaurant_service import validate_restaurant_id

_DISH_ID_PATTERN = re.compile(r"^[A-Za-z0-9_-]{1,32}$")

MenuSortField = Literal["rating", "price", "spice_level", "prep_minutes", "name"]
MenuSortOrder = Literal["asc", "desc"]


def _resolve_db(db: Optional[Database]) -> Database:
    return db if db is not None else get_database()


def validate_dish_id(dish_id: str) -> str:
    """Validate dish_id format to prevent malformed or injection inputs."""
    cleaned = dish_id.strip()
    if not _DISH_ID_PATTERN.match(cleaned):
        raise ValidationServiceError(
            "Invalid dish_id format. Expected 1-32 alphanumeric, '-' or '_' characters."
        )
    return cleaned


def parse_excluded_allergens(raw: Optional[List[str]]) -> List[str]:
    """Flatten comma-separated or repeated allergen query inputs into normalized values."""
    if not raw:
        return []
    tokens: List[str] = []
    for entry in raw:
        tokens.extend(entry.split(","))
    return normalize_allergens(tokens)


def _serialize_dish(doc: Dict[str, Any]) -> Dict[str, Any]:
    allergens = normalize_allergens(list(doc.get("allergens") or []))
    return {
        "id": doc["id"],
        "restaurant_id": doc["restaurant_id"],
        "name": doc["name"],
        "veg_type": doc["veg_type"],
        "jain_friendly": bool(doc["jain_friendly"]),
        "spice_level": int(doc["spice_level"]),
        "allergens": allergens,
        "has_allergens": len(allergens) > 0,
        "price": doc["price"],
        "prep_minutes": int(doc["prep_minutes"]),
        "rating": float(doc["rating"]),
    }


def _build_dish_filter(
    restaurant_id: str,
    q: Optional[str],
    veg_type: Optional[VegType],
    jain_friendly: Optional[bool],
    min_price: Optional[float],
    max_price: Optional[float],
    spice_level: Optional[int],
    min_spice_level: Optional[int],
    max_spice_level: Optional[int],
    max_prep_minutes: Optional[int],
    excluded_allergens: List[str],
) -> Dict[str, Any]:
    query: Dict[str, Any] = {"restaurant_id": restaurant_id}

    if q is not None and q.strip():
        query["name"] = {"$regex": re.escape(q.strip()), "$options": "i"}

    if veg_type is not None:
        query["veg_type"] = veg_type

    if jain_friendly is not None:
        query["jain_friendly"] = bool(jain_friendly)

    if min_price is not None or max_price is not None:
        price_filter: Dict[str, float] = {}
        if min_price is not None:
            price_filter["$gte"] = float(min_price)
        if max_price is not None:
            price_filter["$lte"] = float(max_price)
        query["price"] = price_filter

    if spice_level is not None:
        query["spice_level"] = int(spice_level)
    elif min_spice_level is not None or max_spice_level is not None:
        spice_filter: Dict[str, int] = {}
        if min_spice_level is not None:
            spice_filter["$gte"] = int(min_spice_level)
        if max_spice_level is not None:
            spice_filter["$lte"] = int(max_spice_level)
        query["spice_level"] = spice_filter

    if excluded_allergens:
        query["allergens"] = {"$nin": excluded_allergens}

    if max_prep_minutes is not None:
        query["prep_minutes"] = {"$lte": int(max_prep_minutes)}

    return query


def get_restaurant_menu(
    restaurant_id: str,
    q: Optional[str] = None,
    veg_type: Optional[VegType] = None,
    jain_friendly: Optional[bool] = None,
    min_price: Optional[float] = None,
    max_price: Optional[float] = None,
    spice_level: Optional[int] = None,
    min_spice_level: Optional[int] = None,
    max_spice_level: Optional[int] = None,
    max_prep_minutes: Optional[int] = None,
    exclude_allergens: Optional[List[str]] = None,
    sort_by: MenuSortField = "rating",
    sort_order: MenuSortOrder = "desc",
    page: int = 1,
    page_size: int = 25,
    db: Optional[Database] = None,
) -> Dict[str, Any]:
    """Retrieve and filter a restaurant's menu with allergen and dietary support."""
    cleaned_rest_id = validate_restaurant_id(restaurant_id)

    if min_price is not None and max_price is not None and min_price > max_price:
        raise ValidationServiceError("'min_price' cannot be greater than 'max_price'.")

    if spice_level is not None and (
        min_spice_level is not None or max_spice_level is not None
    ):
        raise ValidationServiceError(
            "Provide either 'spice_level' or 'min_spice_level'/'max_spice_level', not both."
        )
    if (
        min_spice_level is not None
        and max_spice_level is not None
        and min_spice_level > max_spice_level
    ):
        raise ValidationServiceError(
            "'min_spice_level' cannot be greater than 'max_spice_level'."
        )

    if max_prep_minutes is not None and max_prep_minutes < 1:
        raise ValidationServiceError("'max_prep_minutes' must be at least 1 minute.")

    excluded = parse_excluded_allergens(exclude_allergens)
    dish_filter = _build_dish_filter(
        restaurant_id=cleaned_rest_id,
        q=q,
        veg_type=veg_type,
        jain_friendly=jain_friendly,
        min_price=min_price,
        max_price=max_price,
        spice_level=spice_level,
        min_spice_level=min_spice_level,
        max_spice_level=max_spice_level,
        max_prep_minutes=max_prep_minutes,
        excluded_allergens=excluded,
    )

    try:
        target_db = _resolve_db(db)
        rest_doc = target_db["restaurants"].find_one(
            {"id": cleaned_rest_id}, {"_id": 0}
        )
        if rest_doc is None:
            raise NotFoundError(f"Restaurant '{cleaned_rest_id}' was not found.")
        dish_docs = list(target_db["dishes"].find(dish_filter, {"_id": 0}))
    except NotFoundError:
        raise
    except PyMongoError as exc:
        raise ServiceError(
            "Database query failed while retrieving restaurant menu.",
            status_code=503,
        ) from exc

    items = [_serialize_dish(doc) for doc in dish_docs]
    reverse = sort_order == "desc"
    if sort_by == "name":
        items.sort(key=lambda d: (d["name"].lower(), d["id"]), reverse=reverse)
    else:
        items.sort(key=lambda d: (d[sort_by], d["id"]), reverse=reverse)

    total = len(items)
    total_pages = math.ceil(total / page_size) if total > 0 else 0
    offset = (page - 1) * page_size
    paginated_items = items[offset : offset + page_size]

    return {
        "restaurant_id": rest_doc["id"],
        "restaurant_name": rest_doc["name"],
        "city": rest_doc["city"],
        "cuisine": rest_doc["cuisine"],
        "is_open": bool(rest_doc["is_open"]),
        "items": paginated_items,
        "total": total,
        "page": page,
        "page_size": page_size,
        "total_pages": total_pages,
    }


def get_dish_detail(
    dish_id: str,
    db: Optional[Database] = None,
) -> Dict[str, Any]:
    """Retrieve a single dish by ID enriched with parent restaurant status."""
    cleaned_dish_id = validate_dish_id(dish_id)

    try:
        target_db = _resolve_db(db)
        dish_doc = target_db["dishes"].find_one({"id": cleaned_dish_id}, {"_id": 0})
        if dish_doc is None:
            raise NotFoundError(f"Dish '{cleaned_dish_id}' was not found.")
        rest_doc = target_db["restaurants"].find_one(
            {"id": dish_doc["restaurant_id"]}, {"_id": 0}
        )
    except NotFoundError:
        raise
    except PyMongoError as exc:
        raise ServiceError(
            "Database query failed while retrieving dish details.",
            status_code=503,
        ) from exc

    serialized = _serialize_dish(dish_doc)
    return {
        **serialized,
        "restaurant_name": rest_doc["name"] if rest_doc else "",
        "restaurant_city": rest_doc["city"] if rest_doc else "",
        "restaurant_is_open": bool(rest_doc["is_open"]) if rest_doc else False,
    }
