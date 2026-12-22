"""Shared cart management service enforcing single-restaurant and decimal-safe pricing rules."""

from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal, ROUND_HALF_UP
from typing import Any, Dict, List, Optional, Tuple
import uuid

from pymongo import ASCENDING
from pymongo.database import Database
from pymongo.errors import DuplicateKeyError, PyMongoError

from app.config import get_settings
from app.database import get_database
from app.schemas.cart import CartAddItemRequest, CartUpdateItemRequest
from app.schemas.profile import normalize_allergens
from app.services.exceptions import (
    ConflictError,
    ForbiddenError,
    NotFoundError,
    ServiceError,
    ValidationServiceError,
)
from app.services.menu_service import validate_dish_id
from app.services.restaurant_service import validate_restaurant_id

_TWO_PLACES = Decimal("0.01")


def _resolve_db(db: Optional[Database]) -> Database:
    return db if db is not None else get_database()


def _to_decimal(value: Any) -> Decimal:
    return Decimal(str(value)).quantize(_TWO_PLACES, rounding=ROUND_HALF_UP)


def _to_money_float(value: Decimal) -> float:
    return float(value.quantize(_TWO_PLACES, rounding=ROUND_HALF_UP))


def ensure_cart_indexes(db: Optional[Database] = None) -> None:
    """Create unique indexes on carts.user_id and carts.id to prevent duplicate user carts."""
    target_db = _resolve_db(db)
    target_db["carts"].create_index(
        [("user_id", ASCENDING)], unique=True, name="uq_cart_user_id"
    )
    target_db["carts"].create_index([("id", ASCENDING)], unique=True, name="uq_cart_id")


def calculate_delivery_fee(subtotal: Decimal) -> Decimal:
    """Compute delivery fee using configurable Settings policy (0 when cart is empty)."""
    if subtotal <= Decimal("0.00"):
        return Decimal("0.00")

    settings = get_settings()
    threshold = settings.free_delivery_threshold_inr
    if threshold is not None and subtotal >= _to_decimal(threshold):
        return Decimal("0.00")
    return _to_decimal(settings.delivery_fee_inr)


def _assert_cart_ownership(cart_doc: Dict[str, Any], user_id: str) -> None:
    if cart_doc.get("user_id") != user_id:
        raise ForbiddenError("Access denied for another user's cart.")


def validate_dish_diet_and_allergens(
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


def _validate_user_profile_for_dish(
    target_db: Database,
    user_id: str,
    dish_doc: Dict[str, Any],
) -> None:
    """Enforce the user's stored dietary & allergen guardrails when modifying the cart."""
    profile = target_db["user_profiles"].find_one({"user_id": user_id}, {"_id": 0})
    if profile is None:
        return
    user_diet = profile.get("diet", "veg")
    user_allergens = normalize_allergens(list(profile.get("allergens") or []))
    validate_dish_diet_and_allergens(dish_doc, user_diet, user_allergens)


def validate_projected_cart_budget(
    target_db: Database,
    user_id: str,
    items: List[Dict[str, Any]],
    budget_override: Optional[Decimal] = None,
) -> None:
    """Enforce that projected subtotal + delivery fee stays within user/session budget."""
    profile = target_db["user_profiles"].find_one(
        {"user_id": user_id}, {"_id": 0, "budget": 1}
    )
    raw_profile_budget = profile.get("budget") if profile else None

    effective_budget: Optional[Decimal] = None
    if raw_profile_budget is not None:
        effective_budget = _to_decimal(raw_profile_budget)
    if budget_override is not None:
        override_dec = _to_decimal(budget_override)
        effective_budget = (
            override_dec
            if effective_budget is None
            else min(effective_budget, override_dec)
        )

    if effective_budget is None or not items:
        return

    dish_ids = [item["dish_id"] for item in items]
    dish_docs = list(
        target_db["dishes"].find(
            {"id": {"$in": dish_ids}},
            {"_id": 0, "id": 1, "price": 1},
        )
    )
    prices = {doc["id"]: _to_decimal(doc["price"]) for doc in dish_docs}

    subtotal = Decimal("0.00")
    for item in items:
        unit_price = prices.get(item["dish_id"])
        if unit_price is None:
            continue
        subtotal += (unit_price * int(item["quantity"])).quantize(
            _TWO_PLACES, rounding=ROUND_HALF_UP
        )

    delivery_fee = calculate_delivery_fee(subtotal)
    grand_total = (subtotal + delivery_fee).quantize(
        _TWO_PLACES, rounding=ROUND_HALF_UP
    )
    if grand_total > effective_budget:
        raise ValidationServiceError(
            f"Projected order grand total ₹{grand_total:.2f} "
            f"(subtotal ₹{subtotal:.2f} + delivery fee ₹{delivery_fee:.2f}) "
            f"exceeds your configured budget of ₹{effective_budget:.2f}."
        )


def _get_or_create_cart_doc(target_db: Database, user_id: str) -> Dict[str, Any]:
    ensure_cart_indexes(target_db)
    cart_doc = target_db["carts"].find_one({"user_id": user_id}, {"_id": 0})
    if cart_doc is not None:
        return cart_doc

    now = datetime.now(timezone.utc)
    new_cart = {
        "id": f"C{uuid.uuid4().hex[:12]}",
        "user_id": user_id,
        "restaurant_id": None,
        "items": [],
        "version": 1,
        "updated_at": now,
    }
    try:
        target_db["carts"].insert_one(new_cart)
    except DuplicateKeyError:
        existing = target_db["carts"].find_one({"user_id": user_id}, {"_id": 0})
        if existing is not None:
            return existing
        raise
    return new_cart


def _fetch_dish_and_restaurant(
    target_db: Database,
    dish_id: str,
    expected_restaurant_id: Optional[str] = None,
) -> Tuple[Dict[str, Any], Dict[str, Any]]:
    cleaned_dish_id = validate_dish_id(dish_id)
    cleaned_rest_id = (
        validate_restaurant_id(expected_restaurant_id)
        if expected_restaurant_id is not None
        else None
    )

    dish_doc = target_db["dishes"].find_one({"id": cleaned_dish_id}, {"_id": 0})
    if dish_doc is None:
        raise NotFoundError(f"Dish '{cleaned_dish_id}' was not found.")

    if cleaned_rest_id is not None and dish_doc.get("restaurant_id") != cleaned_rest_id:
        raise ValidationServiceError(
            f"Dish '{cleaned_dish_id}' does not belong to restaurant '{cleaned_rest_id}'."
        )

    if dish_doc.get("is_available") is False:
        raise ValidationServiceError(
            f"Dish '{dish_doc.get('name', cleaned_dish_id)}' is currently unavailable."
        )

    rest_doc = target_db["restaurants"].find_one(
        {"id": dish_doc["restaurant_id"]}, {"_id": 0}
    )
    if rest_doc is None:
        raise NotFoundError(
            f"Restaurant '{dish_doc['restaurant_id']}' was not found."
        )

    if not bool(rest_doc.get("is_open")):
        raise ConflictError(
            f"Restaurant '{rest_doc['name']}' is currently closed and not accepting orders."
        )

    return dish_doc, rest_doc


def _recalculate_and_serialize_cart(
    target_db: Database,
    cart_doc: Dict[str, Any],
) -> Dict[str, Any]:
    """Hydrate cart items with live MongoDB dish prices and compute decimal-safe totals."""
    settings = get_settings()
    raw_items: List[Dict[str, Any]] = list(cart_doc.get("items") or [])
    restaurant_id = cart_doc.get("restaurant_id")

    restaurant_info: Optional[Dict[str, Any]] = None
    if restaurant_id:
        rest_doc = target_db["restaurants"].find_one(
            {"id": restaurant_id}, {"_id": 0}
        )
        if rest_doc is not None:
            restaurant_info = {
                "id": rest_doc["id"],
                "name": rest_doc["name"],
                "city": rest_doc["city"],
                "cuisine": rest_doc["cuisine"],
                "is_open": bool(rest_doc["is_open"]),
            }

    dish_ids = [item["dish_id"] for item in raw_items]
    dishes_by_id: Dict[str, Dict[str, Any]] = {}
    if dish_ids:
        for dish in target_db["dishes"].find(
            {"id": {"$in": dish_ids}}, {"_id": 0}
        ):
            dishes_by_id[dish["id"]] = dish

    serialized_items: List[Dict[str, Any]] = []
    subtotal = Decimal("0.00")
    total_quantity = 0

    for entry in raw_items:
        dish_id = entry["dish_id"]
        qty = int(entry["quantity"])
        dish_doc = dishes_by_id.get(dish_id)
        if dish_doc is not None:
            unit_price = _to_decimal(dish_doc["price"])
            name = dish_doc["name"]
            veg_type = dish_doc["veg_type"]
            jain_friendly = bool(dish_doc["jain_friendly"])
            allergens = normalize_allergens(list(dish_doc.get("allergens") or []))
        else:
            unit_price = _to_decimal(entry.get("unit_price", 0))
            name = entry.get("name", dish_id)
            veg_type = entry.get("veg_type", "veg")
            jain_friendly = bool(entry.get("jain_friendly", False))
            allergens = normalize_allergens(list(entry.get("allergens") or []))

        item_subtotal = (unit_price * qty).quantize(
            _TWO_PLACES, rounding=ROUND_HALF_UP
        )
        subtotal += item_subtotal
        total_quantity += qty

        serialized_items.append(
            {
                "dish_id": dish_id,
                "name": name,
                "veg_type": veg_type,
                "jain_friendly": jain_friendly,
                "allergens": allergens,
                "quantity": qty,
                "unit_price": _to_money_float(unit_price),
                "item_subtotal": _to_money_float(item_subtotal),
            }
        )

    delivery_fee = calculate_delivery_fee(subtotal)
    grand_total = (subtotal + delivery_fee).quantize(
        _TWO_PLACES, rounding=ROUND_HALF_UP
    )

    return {
        "cart_id": cart_doc["id"],
        "user_id": cart_doc["user_id"],
        "restaurant": restaurant_info if serialized_items else None,
        "items": serialized_items,
        "item_count": len(serialized_items),
        "total_quantity": total_quantity,
        "subtotal": _to_money_float(subtotal),
        "delivery_fee": _to_money_float(delivery_fee),
        "grand_total": _to_money_float(grand_total),
        "currency": settings.currency,
        "version": int(cart_doc.get("version", 1)),
        "updated_at": cart_doc["updated_at"],
    }


def _save_cart_with_version(
    target_db: Database,
    cart_doc: Dict[str, Any],
    restaurant_id: Optional[str],
    items: List[Dict[str, Any]],
) -> Dict[str, Any]:
    """Persist cart changes using optimistic concurrency version check."""
    now = datetime.now(timezone.utc)
    current_version = int(cart_doc.get("version", 1))
    next_version = current_version + 1

    update_fields = {
        "restaurant_id": restaurant_id if items else None,
        "items": items,
        "version": next_version,
        "updated_at": now,
    }
    result = target_db["carts"].update_one(
        {"user_id": cart_doc["user_id"], "version": current_version},
        {"$set": update_fields},
    )
    if getattr(result, "matched_count", 1) == 0:
        raise ConflictError("Cart was modified concurrently. Please retry your request.")

    # Invalidate any pending order confirmations for this user since cart changed
    target_db["order_confirmations"].update_many(
        {"user_id": cart_doc["user_id"], "status": "PENDING"},
        {"$set": {"status": "INVALIDATED", "invalidated_at": now}},
    )

    return {
        **cart_doc,
        **update_fields,
    }


def get_cart(
    user_id: str,
    actor_user_id: Optional[str] = None,
    db: Optional[Database] = None,
) -> Dict[str, Any]:
    """Return the authenticated user's cart with recalculated server-side pricing."""
    if actor_user_id is not None and actor_user_id != user_id:
        raise ForbiddenError("Access denied for another user's cart.")

    try:
        target_db = _resolve_db(db)
        cart_doc = _get_or_create_cart_doc(target_db, user_id)
        _assert_cart_ownership(cart_doc, user_id)
        return _recalculate_and_serialize_cart(target_db, cart_doc)
    except (ForbiddenError, ConflictError, NotFoundError, ValidationServiceError):
        raise
    except PyMongoError as exc:
        raise ServiceError(
            "Database query failed while retrieving cart.",
            status_code=503,
        ) from exc


def add_item_to_cart(
    user_id: str,
    payload: CartAddItemRequest,
    actor_user_id: Optional[str] = None,
    db: Optional[Database] = None,
) -> Dict[str, Any]:
    """Add a dish to the user's cart, incrementing quantity if the same dish already exists."""
    if actor_user_id is not None and actor_user_id != user_id:
        raise ForbiddenError("Access denied for another user's cart.")

    settings = get_settings()
    max_qty = settings.max_cart_item_quantity
    if payload.quantity <= 0 or payload.quantity > max_qty:
        raise ValidationServiceError(
            f"Quantity must be between 1 and {max_qty}."
        )

    try:
        target_db = _resolve_db(db)
        dish_doc, rest_doc = _fetch_dish_and_restaurant(
            target_db,
            dish_id=payload.dish_id,
            expected_restaurant_id=payload.restaurant_id,
        )
        _validate_user_profile_for_dish(target_db, user_id, dish_doc)
        cart_doc = _get_or_create_cart_doc(target_db, user_id)
        _assert_cart_ownership(cart_doc, user_id)

        existing_items: List[Dict[str, Any]] = [
            dict(item) for item in (cart_doc.get("items") or [])
        ]
        current_rest_id = cart_doc.get("restaurant_id")

        if payload.replace_cart:
            existing_items = [{"dish_id": dish_doc["id"], "quantity": payload.quantity}]
        else:
            if (
                existing_items
                and current_rest_id is not None
                and current_rest_id != rest_doc["id"]
            ):
                existing_rest = target_db["restaurants"].find_one(
                    {"id": current_rest_id}, {"_id": 0, "name": 1}
                )
                existing_name = (
                    existing_rest["name"] if existing_rest else current_rest_id
                )
                raise ConflictError(
                    f"Your cart already contains items from '{existing_name}' ({current_rest_id}). "
                    "Please clear your current cart before switching restaurants."
                )

            updated = False
            for item in existing_items:
                if item["dish_id"] == dish_doc["id"]:
                    new_qty = (
                        payload.quantity
                        if payload.replace_quantity
                        else int(item["quantity"]) + payload.quantity
                    )
                    if new_qty > max_qty:
                        raise ValidationServiceError(
                            f"Total quantity for '{dish_doc['name']}' cannot exceed {max_qty}."
                        )
                    item["quantity"] = new_qty
                    updated = True
                    break

            if not updated:
                existing_items.append(
                    {
                        "dish_id": dish_doc["id"],
                        "quantity": payload.quantity,
                    }
                )

        validate_projected_cart_budget(target_db, user_id, existing_items)

        saved_doc = _save_cart_with_version(
            target_db,
            cart_doc,
            restaurant_id=rest_doc["id"],
            items=existing_items,
        )
        return _recalculate_and_serialize_cart(target_db, saved_doc)
    except (ForbiddenError, ConflictError, NotFoundError, ValidationServiceError):
        raise
    except PyMongoError as exc:
        raise ServiceError(
            "Database query failed while updating cart.",
            status_code=503,
        ) from exc


def update_cart_item_quantity(
    user_id: str,
    dish_id: str,
    payload: CartUpdateItemRequest,
    actor_user_id: Optional[str] = None,
    db: Optional[Database] = None,
) -> Dict[str, Any]:
    """Update the quantity of an existing dish in the user's cart."""
    if actor_user_id is not None and actor_user_id != user_id:
        raise ForbiddenError("Access denied for another user's cart.")

    cleaned_dish_id = validate_dish_id(dish_id)
    settings = get_settings()
    max_qty = settings.max_cart_item_quantity
    if payload.quantity <= 0 or payload.quantity > max_qty:
        raise ValidationServiceError(
            f"Quantity must be between 1 and {max_qty}."
        )

    try:
        target_db = _resolve_db(db)
        cart_doc = _get_or_create_cart_doc(target_db, user_id)
        _assert_cart_ownership(cart_doc, user_id)

        existing_items = [dict(item) for item in (cart_doc.get("items") or [])]
        target_item = next(
            (item for item in existing_items if item["dish_id"] == cleaned_dish_id),
            None,
        )
        if target_item is None:
            raise NotFoundError(
                f"Dish '{cleaned_dish_id}' is not in your cart."
            )

        _dish_doc, rest_doc = _fetch_dish_and_restaurant(
            target_db, dish_id=cleaned_dish_id
        )
        _validate_user_profile_for_dish(target_db, user_id, _dish_doc)
        target_item["quantity"] = payload.quantity
        validate_projected_cart_budget(target_db, user_id, existing_items)

        saved_doc = _save_cart_with_version(
            target_db,
            cart_doc,
            restaurant_id=rest_doc["id"],
            items=existing_items,
        )
        return _recalculate_and_serialize_cart(target_db, saved_doc)
    except (ForbiddenError, ConflictError, NotFoundError, ValidationServiceError):
        raise
    except PyMongoError as exc:
        raise ServiceError(
            "Database query failed while updating cart item.",
            status_code=503,
        ) from exc


def remove_cart_item(
    user_id: str,
    dish_id: str,
    actor_user_id: Optional[str] = None,
    db: Optional[Database] = None,
) -> Dict[str, Any]:
    """Remove an existing item from the user's cart and recalculate totals."""
    if actor_user_id is not None and actor_user_id != user_id:
        raise ForbiddenError("Access denied for another user's cart.")

    cleaned_dish_id = validate_dish_id(dish_id)

    try:
        target_db = _resolve_db(db)
        cart_doc = _get_or_create_cart_doc(target_db, user_id)
        _assert_cart_ownership(cart_doc, user_id)

        existing_items = [dict(item) for item in (cart_doc.get("items") or [])]
        remaining_items = [
            item for item in existing_items if item["dish_id"] != cleaned_dish_id
        ]
        if len(remaining_items) == len(existing_items):
            raise NotFoundError(
                f"Dish '{cleaned_dish_id}' is not in your cart."
            )

        saved_doc = _save_cart_with_version(
            target_db,
            cart_doc,
            restaurant_id=cart_doc.get("restaurant_id") if remaining_items else None,
            items=remaining_items,
        )
        return _recalculate_and_serialize_cart(target_db, saved_doc)
    except (ForbiddenError, ConflictError, NotFoundError, ValidationServiceError):
        raise
    except PyMongoError as exc:
        raise ServiceError(
            "Database query failed while removing cart item.",
            status_code=503,
        ) from exc


def clear_cart(
    user_id: str,
    actor_user_id: Optional[str] = None,
    db: Optional[Database] = None,
) -> Dict[str, Any]:
    """Clear all items from only the authenticated user's cart."""
    if actor_user_id is not None and actor_user_id != user_id:
        raise ForbiddenError("Access denied for another user's cart.")

    try:
        target_db = _resolve_db(db)
        cart_doc = _get_or_create_cart_doc(target_db, user_id)
        _assert_cart_ownership(cart_doc, user_id)

        saved_doc = _save_cart_with_version(
            target_db,
            cart_doc,
            restaurant_id=None,
            items=[],
        )
        return _recalculate_and_serialize_cart(target_db, saved_doc)
    except (ForbiddenError, ConflictError, NotFoundError, ValidationServiceError):
        raise
    except PyMongoError as exc:
        raise ServiceError(
            "Database query failed while clearing cart.",
            status_code=503,
        ) from exc
