"""Shared order preview and confirmation service for REST routes and future MCP tools."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from decimal import Decimal, ROUND_HALF_UP
import hashlib
import json
import secrets
from typing import Any, Dict, List, Optional, Tuple

from pymongo import ASCENDING, ReturnDocument
from pymongo.database import Database
from pymongo.errors import PyMongoError

from app.config import get_settings
from app.database import get_database
from app.schemas.order import OrderPreviewRequest
from app.schemas.profile import normalize_allergens
from app.services.cart_service import (
    _assert_cart_ownership,
    _to_decimal,
    _to_money_float,
    calculate_delivery_fee,
)
from app.services.exceptions import (
    ConflictError,
    ForbiddenError,
    NotFoundError,
    ServiceError,
    ValidationServiceError,
)
from app.services.profile_service import get_user_profile
from app.services.restaurant_service import calculate_eta, validate_coordinates

_TWO_PLACES = Decimal("0.01")


def _resolve_db(db: Optional[Database]) -> Database:
    return db if db is not None else get_database()


def ensure_order_confirmation_indexes(db: Optional[Database] = None) -> None:
    """Create unique index on order_confirmations.confirmation_id and lookup index on user_id."""
    target_db = _resolve_db(db)
    target_db["order_confirmations"].create_index(
        [("confirmation_id", ASCENDING)], unique=True, name="uq_confirmation_id"
    )
    target_db["order_confirmations"].create_index(
        [("user_id", ASCENDING)], name="idx_confirmation_user_id"
    )


def _compute_snapshot_hash(
    restaurant_id: str,
    items: List[Dict[str, Any]],
    subtotal: Decimal,
    delivery_fee: Decimal,
    grand_total: Decimal,
) -> str:
    """Create a deterministic SHA-256 hash binding confirmation to exact cart contents and totals."""
    canonical = {
        "restaurant_id": restaurant_id,
        "items": [
            {
                "dish_id": item["dish_id"],
                "quantity": item["quantity"],
                "unit_price": f"{_to_decimal(item['unit_price']):.2f}",
            }
            for item in sorted(items, key=lambda x: x["dish_id"])
        ],
        "subtotal": f"{subtotal:.2f}",
        "delivery_fee": f"{delivery_fee:.2f}",
        "grand_total": f"{grand_total:.2f}",
    }
    encoded = json.dumps(canonical, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def _validate_diet_and_allergens(
    dish_doc: Dict[str, Any],
    user_diet: str,
    user_allergens: List[str],
) -> None:
    """Enforce dietary preferences and conservative allergen checks against a dish."""
    dish_id = dish_doc["id"]
    dish_name = dish_doc.get("name", dish_id)
    veg_type = dish_doc.get("veg_type")
    jain_friendly = bool(dish_doc.get("jain_friendly", False))

    if user_diet == "jain":
        if veg_type != "veg" or not jain_friendly:
            raise ValidationServiceError(
                f"Dish '{dish_name}' ({dish_id}) violates your Jain dietary preference."
            )
    elif user_diet == "veg":
        if veg_type != "veg":
            raise ValidationServiceError(
                f"Dish '{dish_name}' ({dish_id}, veg_type='{veg_type}') violates your vegetarian dietary preference."
            )
    elif user_diet == "egg":
        if veg_type not in {"veg", "egg"}:
            raise ValidationServiceError(
                f"Dish '{dish_name}' ({dish_id}, veg_type='{veg_type}') violates your eggetarian dietary preference."
            )

    if user_allergens:
        raw_allergens = dish_doc.get("allergens")
        if "allergens" not in dish_doc or not isinstance(raw_allergens, list):
            raise ValidationServiceError(
                f"Allergen information is missing or uncertain for '{dish_name}' ({dish_id}); "
                "cannot verify safety against your allergen restrictions."
            )
        dish_allergens = set(normalize_allergens(raw_allergens))
        if veg_type == "egg":
            dish_allergens.add("egg")

        conflicts = sorted(set(user_allergens) & dish_allergens)
        if conflicts:
            raise ValidationServiceError(
                f"Dish '{dish_name}' ({dish_id}) contains restricted allergen(s): {', '.join(conflicts)}."
            )


def _evaluate_cart_snapshot(
    target_db: Database,
    user_id: str,
    user_diet: str,
    user_allergens: List[str],
    user_budget: Optional[float],
) -> Tuple[Dict[str, Any], Dict[str, Any], List[Dict[str, Any]], Decimal, Decimal, Decimal, float, str]:
    """Load user cart, re-validate availability/diet/allergens/budget, and recompute totals."""
    cart_doc = target_db["carts"].find_one({"user_id": user_id}, {"_id": 0})
    if cart_doc is None or not cart_doc.get("items"):
        raise ValidationServiceError(
            "Your cart is empty. Add items before previewing an order."
        )
    _assert_cart_ownership(cart_doc, user_id)

    restaurant_id = cart_doc.get("restaurant_id")
    if not restaurant_id:
        raise ValidationServiceError("Cart has no associated restaurant.")

    rest_doc = target_db["restaurants"].find_one({"id": restaurant_id}, {"_id": 0})
    if rest_doc is None:
        raise NotFoundError(f"Restaurant '{restaurant_id}' was not found.")
    if not bool(rest_doc.get("is_open")):
        raise ConflictError(
            f"Restaurant '{rest_doc['name']}' is currently closed and not accepting orders."
        )

    raw_items: List[Dict[str, Any]] = list(cart_doc["items"])
    dish_ids = [item["dish_id"] for item in raw_items]
    dishes_by_id = {
        doc["id"]: doc
        for doc in target_db["dishes"].find({"id": {"$in": dish_ids}}, {"_id": 0})
    }

    items: List[Dict[str, Any]] = []
    subtotal = Decimal("0.00")
    prep_values: List[float] = []

    for entry in raw_items:
        dish_id = entry["dish_id"]
        qty = int(entry["quantity"])
        dish_doc = dishes_by_id.get(dish_id)
        if dish_doc is None:
            raise NotFoundError(f"Dish '{dish_id}' in your cart is no longer available.")
        if dish_doc.get("restaurant_id") != restaurant_id:
            raise ValidationServiceError(
                f"Dish '{dish_id}' does not belong to restaurant '{restaurant_id}'."
            )
        if dish_doc.get("is_available") is False:
            raise ValidationServiceError(
                f"Dish '{dish_doc.get('name', dish_id)}' ({dish_id}) is currently unavailable."
            )

        _validate_diet_and_allergens(dish_doc, user_diet, user_allergens)

        unit_price = _to_decimal(dish_doc["price"])
        item_subtotal = (unit_price * qty).quantize(_TWO_PLACES, rounding=ROUND_HALF_UP)
        subtotal += item_subtotal

        prep = dish_doc.get("prep_minutes")
        if isinstance(prep, (int, float)) and prep >= 0:
            prep_values.append(float(prep))

        items.append(
            {
                "dish_id": dish_id,
                "name": dish_doc["name"],
                "veg_type": dish_doc["veg_type"],
                "jain_friendly": bool(dish_doc["jain_friendly"]),
                "allergens": normalize_allergens(list(dish_doc.get("allergens") or [])),
                "quantity": qty,
                "unit_price": _to_money_float(unit_price),
                "item_subtotal": _to_money_float(item_subtotal),
            }
        )

    delivery_fee = calculate_delivery_fee(subtotal)
    grand_total = (subtotal + delivery_fee).quantize(_TWO_PLACES, rounding=ROUND_HALF_UP)

    if user_budget is not None:
        budget_dec = _to_decimal(user_budget)
        if grand_total > budget_dec:
            raise ValidationServiceError(
                f"Order grand total ₹{grand_total:.2f} exceeds your configured budget of ₹{budget_dec:.2f}."
            )

    avg_prep = round(sum(prep_values) / len(prep_values), 1) if prep_values else 20.0
    snapshot_hash = _compute_snapshot_hash(
        restaurant_id=restaurant_id,
        items=items,
        subtotal=subtotal,
        delivery_fee=delivery_fee,
        grand_total=grand_total,
    )
    return cart_doc, rest_doc, items, subtotal, delivery_fee, grand_total, avg_prep, snapshot_hash


def generate_order_preview(
    user_id: str,
    payload: Optional[OrderPreviewRequest] = None,
    actor_user_id: Optional[str] = None,
    db: Optional[Database] = None,
) -> Dict[str, Any]:
    """Generate an itemized order preview and bind a single-use expiring confirmation ID."""
    if actor_user_id is not None and actor_user_id != user_id:
        raise ForbiddenError("Access denied for another user's order preview.")

    req = payload or OrderPreviewRequest()
    validate_coordinates(req.lat, req.lng)
    settings = get_settings()

    try:
        target_db = _resolve_db(db)
        ensure_order_confirmation_indexes(target_db)
        profile = get_user_profile(user_id=user_id, actor_user_id=user_id, db=target_db)

        user_diet = profile.get("diet", "veg")
        user_allergens = normalize_allergens(list(profile.get("allergens") or []))
        user_budget = profile.get("budget")

        (
            cart_doc,
            rest_doc,
            items,
            subtotal,
            delivery_fee,
            grand_total,
            avg_prep,
            snapshot_hash,
        ) = _evaluate_cart_snapshot(
            target_db=target_db,
            user_id=user_id,
            user_diet=user_diet,
            user_allergens=user_allergens,
            user_budget=user_budget,
        )

        user_lat = req.lat if req.lat is not None else profile.get("lat")
        user_lng = req.lng if req.lng is not None else profile.get("lng")
        eta = calculate_eta(
            restaurant_lat=float(rest_doc["lat"]),
            restaurant_lng=float(rest_doc["lng"]),
            avg_prep_minutes=avg_prep,
            user_lat=user_lat,
            user_lng=user_lng,
        )

        delivery_address = (
            req.delivery_address.strip()
            if req.delivery_address and req.delivery_address.strip()
            else profile.get("delivery_address")
        )

        threshold_dec = _to_decimal(settings.high_value_confirmation_threshold_inr)
        requires_explicit = grand_total > threshold_dec
        confirmation_reason = (
            f"Order grand total ₹{grand_total:.2f} exceeds ₹{threshold_dec:.2f} and requires explicit confirmation."
            if requires_explicit
            else None
        )

        now = datetime.now(timezone.utc)
        expires_at = now + timedelta(minutes=settings.order_confirmation_ttl_minutes)
        confirmation_id = f"CONF_{secrets.token_urlsafe(24)}"

        # Supersede any prior pending confirmations for this user
        target_db["order_confirmations"].update_many(
            {"user_id": user_id, "status": "PENDING"},
            {"$set": {"status": "SUPERSEDED", "invalidated_at": now}},
        )

        confirmation_doc = {
            "confirmation_id": confirmation_id,
            "user_id": user_id,
            "cart_id": cart_doc["id"],
            "cart_version": int(cart_doc.get("version", 1)),
            "restaurant_id": rest_doc["id"],
            "snapshot_hash": snapshot_hash,
            "subtotal": _to_money_float(subtotal),
            "delivery_fee": _to_money_float(delivery_fee),
            "grand_total": _to_money_float(grand_total),
            "currency": settings.currency,
            "requires_explicit_confirmation": requires_explicit,
            "status": "PENDING",
            "created_at": now,
            "expires_at": expires_at,
            "used_at": None,
        }
        target_db["order_confirmations"].insert_one(confirmation_doc)

        total_quantity = sum(item["quantity"] for item in items)
        return {
            "confirmation_id": confirmation_id,
            "confirmation_expires_at": expires_at,
            "requires_explicit_confirmation": requires_explicit,
            "confirmation_threshold_inr": _to_money_float(threshold_dec),
            "confirmation_reason": confirmation_reason,
            "cart_id": cart_doc["id"],
            "user_id": user_id,
            "restaurant": {
                "id": rest_doc["id"],
                "name": rest_doc["name"],
                "city": rest_doc["city"],
                "cuisine": rest_doc["cuisine"],
                "is_open": bool(rest_doc["is_open"]),
            },
            "items": items,
            "item_count": len(items),
            "total_quantity": total_quantity,
            "subtotal": _to_money_float(subtotal),
            "delivery_fee": _to_money_float(delivery_fee),
            "grand_total": _to_money_float(grand_total),
            "currency": settings.currency,
            "user_budget": user_budget,
            "delivery_address": delivery_address,
            "eta": eta,
            "created_at": now,
        }
    except (
        ForbiddenError,
        ConflictError,
        NotFoundError,
        ValidationServiceError,
    ):
        raise
    except PyMongoError as exc:
        raise ServiceError(
            "Database query failed while generating order preview.",
            status_code=503,
        ) from exc


def validate_and_consume_confirmation(
    user_id: str,
    confirmation_id: str,
    explicit_confirmed: bool = False,
    db: Optional[Database] = None,
) -> Dict[str, Any]:
    """Validate ownership, expiry, single-use, and snapshot integrity of a confirmation ID."""
    cleaned_id = confirmation_id.strip()
    if not cleaned_id:
        raise ValidationServiceError("Confirmation ID is required.")

    try:
        target_db = _resolve_db(db)
        conf_doc = target_db["order_confirmations"].find_one(
            {"confirmation_id": cleaned_id}, {"_id": 0}
        )
        if conf_doc is None:
            raise NotFoundError("Invalid or unknown confirmation ID.")

        if conf_doc.get("user_id") != user_id:
            raise ForbiddenError(
                "Confirmation ID does not belong to the authenticated user."
            )

        status_val = conf_doc.get("status")
        if status_val == "USED":
            raise ConflictError("Confirmation ID has already been used.")
        if status_val != "PENDING":
            raise ConflictError(
                "Confirmation ID is no longer valid because the cart or preview was updated."
            )

        now = datetime.now(timezone.utc)
        expires_at = conf_doc["expires_at"]
        if expires_at.tzinfo is None:
            expires_at = expires_at.replace(tzinfo=timezone.utc)
        if now > expires_at:
            target_db["order_confirmations"].update_one(
                {"confirmation_id": cleaned_id, "status": "PENDING"},
                {"$set": {"status": "EXPIRED"}},
            )
            raise ValidationServiceError(
                "Confirmation ID has expired. Please generate a new order preview."
            )

        if conf_doc.get("requires_explicit_confirmation") and not explicit_confirmed:
            raise ValidationServiceError(
                "Orders above ₹2,000 require explicit confirmation."
            )

        profile = get_user_profile(user_id=user_id, actor_user_id=user_id, db=target_db)
        (
            cart_doc,
            rest_doc,
            items,
            subtotal,
            delivery_fee,
            grand_total,
            _avg_prep,
            current_hash,
        ) = _evaluate_cart_snapshot(
            target_db=target_db,
            user_id=user_id,
            user_diet=profile.get("diet", "veg"),
            user_allergens=normalize_allergens(list(profile.get("allergens") or [])),
            user_budget=profile.get("budget"),
        )

        if (
            cart_doc["id"] != conf_doc.get("cart_id")
            or int(cart_doc.get("version", 1)) != int(conf_doc.get("cart_version", -1))
            or current_hash != conf_doc.get("snapshot_hash")
        ):
            target_db["order_confirmations"].update_one(
                {"confirmation_id": cleaned_id, "status": "PENDING"},
                {"$set": {"status": "INVALIDATED", "invalidated_at": now}},
            )
            raise ConflictError(
                "Cart contents or dish prices have changed since preview. Please generate a new order preview."
            )

        consume_filter: Dict[str, Any] = {
            "confirmation_id": cleaned_id,
            "user_id": user_id,
            "status": "PENDING",
            "expires_at": {"$gt": now},
            "cart_id": cart_doc["id"],
            "cart_version": int(cart_doc.get("version", 1)),
            "snapshot_hash": current_hash,
        }
        if not explicit_confirmed:
            consume_filter["requires_explicit_confirmation"] = False

        consumed_doc = target_db["order_confirmations"].find_one_and_update(
            consume_filter,
            {"$set": {"status": "USED", "used_at": now}},
            projection={"_id": 0},
            return_document=ReturnDocument.AFTER,
        )
        if consumed_doc is None:
            raise ConflictError(
                "Confirmation ID has already been consumed, expired, or invalidated."
            )

        return {
            "confirmation_id": cleaned_id,
            "cart_doc": cart_doc,
            "restaurant": rest_doc,
            "items": items,
            "subtotal": _to_money_float(subtotal),
            "delivery_fee": _to_money_float(delivery_fee),
            "grand_total": _to_money_float(grand_total),
            "currency": consumed_doc["currency"],
        }
    except (
        ForbiddenError,
        ConflictError,
        NotFoundError,
        ValidationServiceError,
    ):
        raise
    except PyMongoError as exc:
        raise ServiceError(
            "Database query failed while validating order confirmation.",
            status_code=503,
        ) from exc
