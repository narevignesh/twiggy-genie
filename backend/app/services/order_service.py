"""Shared order preview and confirmation service for REST routes and future MCP tools."""

from __future__ import annotations

import asyncio
from datetime import datetime, timedelta, timezone
from decimal import Decimal, ROUND_HALF_UP
import hashlib
import json
import math
import re
import secrets
import threading
from typing import Any, Dict, List, Optional, Set, Tuple
import uuid

from pymongo import ASCENDING, ReturnDocument
from pymongo.client_session import ClientSession
from pymongo.database import Database
from pymongo.errors import DuplicateKeyError, OperationFailure, PyMongoError

from app.config import get_settings
from app.database import get_database
from app.schemas.order import (
    OrderCancelRequest,
    OrderPlaceRequest,
    OrderPreviewRequest,
    OrderStatusUpdateRequest,
)
from app.schemas.profile import normalize_allergens
from app.services.cart_service import (
    _assert_cart_ownership,
    _to_decimal,
    _to_money_float,
    calculate_delivery_fee,
    validate_dish_diet_and_allergens,
)
from app.services.exceptions import (
    ConflictError,
    ForbiddenError,
    NotFoundError,
    ServiceError,
    ValidationServiceError,
)
from app.services.memory_service import learn_from_placed_order
from app.services.profile_service import get_user_profile
from app.services.restaurant_service import calculate_eta, validate_coordinates

_TWO_PLACES = Decimal("0.01")
_ORDER_ID_PATTERN = re.compile(r"^[A-Za-z0-9_-]{1,40}$")

# Strict simulated order lifecycle transitions
_ALLOWED_TRANSITIONS: Dict[str, set[str]] = {
    "PLACED": {"ACCEPTED"},
    "ACCEPTED": {"PREPARING"},
    "PREPARING": {"OUT_FOR_DELIVERY"},
    "OUT_FOR_DELIVERY": {"DELIVERED"},
    "DELIVERED": set(),
    "CANCELLED": set(),
}
_CANCELLABLE_STATUSES = {"PLACED", "ACCEPTED"}

_STREAM_LOCK = threading.Lock()
_ORDER_STREAMS: Dict[str, Set[Tuple[asyncio.AbstractEventLoop, asyncio.Queue]]] = {}


def subscribe_order_stream(
    order_id: str,
    loop: asyncio.AbstractEventLoop,
) -> asyncio.Queue:
    """Subscribe an SSE consumer queue for live order status updates."""
    queue: asyncio.Queue = asyncio.Queue(maxsize=32)
    with _STREAM_LOCK:
        _ORDER_STREAMS.setdefault(order_id, set()).add((loop, queue))
    return queue


def unsubscribe_order_stream(
    order_id: str,
    loop: asyncio.AbstractEventLoop,
    queue: asyncio.Queue,
) -> None:
    """Remove an SSE consumer queue when the stream closes."""
    with _STREAM_LOCK:
        subscribers = _ORDER_STREAMS.get(order_id)
        if not subscribers:
            return
        subscribers.discard((loop, queue))
        if not subscribers:
            _ORDER_STREAMS.pop(order_id, None)


def _publish_order_tracking_event(
    user_id: str,
    order_id: str,
    target_db: Database,
) -> None:
    """Best-effort push of updated order tracking snapshot to active SSE listeners."""
    with _STREAM_LOCK:
        subscribers = list(_ORDER_STREAMS.get(order_id) or [])
    if not subscribers:
        return
    try:
        snapshot = get_order_tracking(
            user_id=user_id,
            order_id=order_id,
            actor_user_id=user_id,
            db=target_db,
        )
    except Exception:
        return

    def _safe_put(q: asyncio.Queue) -> None:
        if q.full():
            try:
                q.get_nowait()
            except asyncio.QueueEmpty:
                pass
        try:
            q.put_nowait(snapshot)
        except asyncio.QueueFull:
            pass

    for loop, queue in subscribers:
        try:
            if not loop.is_closed():
                loop.call_soon_threadsafe(_safe_put, queue)
        except RuntimeError:
            pass


def _resolve_db(db: Optional[Database]) -> Database:
    return db if db is not None else get_database()


def _supports_transactions(target_db: Database) -> bool:
    """Return True only for real PyMongo Databases whose deployment supports transactions."""
    client = getattr(target_db, "client", None)
    if client is None or not hasattr(client, "start_session"):
        return False
    try:
        topology = getattr(client, "topology_description", None)
        if topology is not None:
            topology_name = str(getattr(topology, "topology_type_name", ""))
            return "ReplicaSet" in topology_name or "Sharded" in topology_name
    except Exception:
        return False
    return True


def validate_order_id(order_id: str) -> str:
    """Validate order_id format to prevent malformed or injection inputs."""
    cleaned = order_id.strip()
    if not _ORDER_ID_PATTERN.match(cleaned):
        raise ValidationServiceError(
            "Invalid order_id format. Expected 1-40 alphanumeric, '-' or '_' characters."
        )
    return cleaned


def ensure_order_confirmation_indexes(db: Optional[Database] = None) -> None:
    """Create unique index on order_confirmations.confirmation_id and lookup index on user_id."""
    target_db = _resolve_db(db)
    target_db["order_confirmations"].create_index(
        [("confirmation_id", ASCENDING)], unique=True, name="uq_confirmation_id"
    )
    target_db["order_confirmations"].create_index(
        [("user_id", ASCENDING)], name="idx_confirmation_user_id"
    )


def ensure_order_indexes(db: Optional[Database] = None) -> None:
    """Create unique indexes on orders and lookup index on order_status_history."""
    target_db = _resolve_db(db)
    target_db["orders"].create_index(
        [("id", ASCENDING)], unique=True, name="uq_order_id"
    )
    target_db["orders"].create_index(
        [("confirmation_id", ASCENDING)],
        unique=True,
        name="uq_order_confirmation_id",
    )
    target_db["orders"].create_index(
        [("user_id", ASCENDING)], name="idx_order_user_id"
    )
    target_db["order_status_history"].create_index(
        [("order_id", ASCENDING)], name="idx_history_order_id"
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


def _evaluate_cart_snapshot(
    target_db: Database,
    user_id: str,
    user_diet: str,
    user_allergens: List[str],
    user_budget: Optional[float],
    session: Optional[ClientSession] = None,
) -> Tuple[Dict[str, Any], Dict[str, Any], List[Dict[str, Any]], Decimal, Decimal, Decimal, float, str]:
    """Load user cart, re-validate availability/diet/allergens/budget, and recompute totals."""
    cart_doc = (
        target_db["carts"].find_one({"user_id": user_id}, {"_id": 0}, session=session)
        if session is not None
        else target_db["carts"].find_one({"user_id": user_id}, {"_id": 0})
    )
    if cart_doc is None or not cart_doc.get("items"):
        raise ValidationServiceError(
            "Your cart is empty. Add items before previewing an order."
        )
    _assert_cart_ownership(cart_doc, user_id)

    restaurant_id = cart_doc.get("restaurant_id")
    if not restaurant_id:
        raise ValidationServiceError("Cart has no associated restaurant.")

    rest_doc = (
        target_db["restaurants"].find_one({"id": restaurant_id}, {"_id": 0}, session=session)
        if session is not None
        else target_db["restaurants"].find_one({"id": restaurant_id}, {"_id": 0})
    )
    if rest_doc is None:
        raise NotFoundError(f"Restaurant '{restaurant_id}' was not found.")
    if not bool(rest_doc.get("is_open")):
        raise ConflictError(
            f"Restaurant '{rest_doc['name']}' is currently closed and not accepting orders."
        )

    raw_items: List[Dict[str, Any]] = list(cart_doc["items"])
    dish_ids = [item["dish_id"] for item in raw_items]
    dishes_cursor = (
        target_db["dishes"].find({"id": {"$in": dish_ids}}, {"_id": 0}, session=session)
        if session is not None
        else target_db["dishes"].find({"id": {"$in": dish_ids}}, {"_id": 0})
    )
    dishes_by_id = {doc["id"]: doc for doc in dishes_cursor}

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

        validate_dish_diet_and_allergens(dish_doc, user_diet, user_allergens)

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
            "delivery_address": delivery_address,
            "eta": eta,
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
    session: Optional[ClientSession] = None,
) -> Dict[str, Any]:
    """Validate ownership, expiry, single-use, and snapshot integrity of a confirmation ID."""
    cleaned_id = confirmation_id.strip()
    if not cleaned_id:
        raise ValidationServiceError("Confirmation ID is required.")

    try:
        target_db = _resolve_db(db)
        conf_doc = target_db["order_confirmations"].find_one(
            {"confirmation_id": cleaned_id}, {"_id": 0}, session=session
        ) if session is not None else target_db["order_confirmations"].find_one(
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

        profile = get_user_profile(
            user_id=user_id, actor_user_id=user_id, db=target_db, session=session
        )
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
            session=session,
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

        find_update_kwargs: Dict[str, Any] = {
            "projection": {"_id": 0},
            "return_document": ReturnDocument.AFTER,
        }
        if session is not None:
            find_update_kwargs["session"] = session

        consumed_doc = target_db["order_confirmations"].find_one_and_update(
            consume_filter,
            {"$set": {"status": "USED", "used_at": now}},
            **find_update_kwargs,
        )
        if consumed_doc is None:
            raise ConflictError(
                "Confirmation ID has already been consumed, expired, or invalidated."
            )

        return {
            "confirmation_id": cleaned_id,
            "used_at": consumed_doc["used_at"],
            "cart_doc": cart_doc,
            "restaurant": rest_doc,
            "items": items,
            "subtotal": _to_money_float(subtotal),
            "delivery_fee": _to_money_float(delivery_fee),
            "grand_total": _to_money_float(grand_total),
            "currency": consumed_doc["currency"],
            "delivery_address": consumed_doc.get("delivery_address"),
            "eta": consumed_doc.get("eta"),
        }
    except (
        ForbiddenError,
        ConflictError,
        NotFoundError,
        ValidationServiceError,
    ):
        raise
    except PyMongoError as exc:
        if session is not None and exc.has_error_label("TransientTransactionError"):
            raise
        raise ServiceError(
            "Database query failed while validating order confirmation.",
            status_code=503,
        ) from exc


def _serialize_order(doc: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "order_id": doc["id"],
        "user_id": doc["user_id"],
        "confirmation_id": doc["confirmation_id"],
        "restaurant_id": doc["restaurant_id"],
        "restaurant_name": doc["restaurant_name"],
        "restaurant_city": doc["restaurant_city"],
        "restaurant_cuisine": doc["restaurant_cuisine"],
        "items": doc["items"],
        "item_count": doc["item_count"],
        "total_quantity": doc["total_quantity"],
        "subtotal": doc["subtotal"],
        "delivery_fee": doc["delivery_fee"],
        "grand_total": doc["grand_total"],
        "currency": doc["currency"],
        "delivery_address": doc.get("delivery_address"),
        "eta": doc["eta"],
        "status": doc["status"],
        "simulated_tracking": True,
        "refund_supported": False,
        "created_at": doc["created_at"],
        "updated_at": doc["updated_at"],
        "cancelled_at": doc.get("cancelled_at"),
        "cancellation_reason": doc.get("cancellation_reason"),
    }


def _record_status_history(
    target_db: Database,
    order_id: str,
    user_id: str,
    to_status: str,
    from_status: Optional[str],
    note: Optional[str],
    changed_at: datetime,
    session: Optional[ClientSession] = None,
) -> None:
    doc = {
        "id": f"OSH_{uuid.uuid4().hex[:12]}",
        "order_id": order_id,
        "user_id": user_id,
        "from_status": from_status,
        "status": to_status,
        "note": note,
        "changed_at": changed_at,
    }
    if session is not None:
        target_db["order_status_history"].insert_one(doc, session=session)
    else:
        target_db["order_status_history"].insert_one(doc)


def _rollback_confirmation_safely(
    target_db: Database,
    confirmation_id: str,
    user_id: str,
    used_at: Any,
) -> None:
    """Revert confirmation to PENDING only if no order exists and used_at matches this request."""
    try:
        existing_order = target_db["orders"].find_one(
            {"confirmation_id": confirmation_id}, {"_id": 1}
        )
        if existing_order is not None:
            return
        target_db["order_confirmations"].update_one(
            {
                "confirmation_id": confirmation_id,
                "user_id": user_id,
                "status": "USED",
                "used_at": used_at,
            },
            {"$set": {"status": "PENDING", "used_at": None}},
        )
    except PyMongoError:
        pass


def _run_with_optional_transaction(target_db: Database, operation):
    """Execute operation inside a MongoDB transaction when supported, else run directly."""
    if not _supports_transactions(target_db):
        return operation(None)

    try:
        with target_db.client.start_session() as session:
            return session.with_transaction(lambda sess: operation(sess))
    except OperationFailure as exc:
        # Fallback cleanly if deployment does not support multi-document transactions (e.g. standalone)
        if exc.code in {20, 263}:
            return operation(None)
        raise


def place_order(
    user_id: str,
    payload: OrderPlaceRequest,
    actor_user_id: Optional[str] = None,
    db: Optional[Database] = None,
) -> Dict[str, Any]:
    """Atomically consume confirmation, persist immutable order snapshot, and clear matching cart."""
    if actor_user_id is not None and actor_user_id != user_id:
        raise ForbiddenError("Access denied for placing an order as another user.")

    try:
        target_db = _resolve_db(db)
        ensure_order_confirmation_indexes(target_db)
        ensure_order_indexes(target_db)

        def _execute_place(session: Optional[ClientSession]) -> Dict[str, Any]:
            consumed = validate_and_consume_confirmation(
                user_id=user_id,
                confirmation_id=payload.confirmation_id,
                explicit_confirmed=payload.explicit_confirmed,
                db=target_db,
                session=session,
            )

            cart_doc = consumed["cart_doc"]
            rest_doc = consumed["restaurant"]
            items = consumed["items"]
            eta = consumed.get("eta") or calculate_eta(
                restaurant_lat=float(rest_doc["lat"]),
                restaurant_lng=float(rest_doc["lng"]),
                avg_prep_minutes=20.0,
            )

            now = datetime.now(timezone.utc)
            order_id = f"ORD_{uuid.uuid4().hex[:12].upper()}"
            order_doc = {
                "id": order_id,
                "user_id": user_id,
                "confirmation_id": consumed["confirmation_id"],
                "restaurant_id": rest_doc["id"],
                "restaurant_name": rest_doc["name"],
                "restaurant_city": rest_doc["city"],
                "restaurant_cuisine": rest_doc["cuisine"],
                "items": items,
                "item_count": len(items),
                "total_quantity": sum(item["quantity"] for item in items),
                "subtotal": consumed["subtotal"],
                "delivery_fee": consumed["delivery_fee"],
                "grand_total": consumed["grand_total"],
                "currency": consumed["currency"],
                "delivery_address": consumed.get("delivery_address"),
                "eta": eta,
                "status": "PLACED",
                "created_at": now,
                "updated_at": now,
                "cancelled_at": None,
                "cancellation_reason": None,
            }

            try:
                if session is not None:
                    target_db["orders"].insert_one(order_doc, session=session)
                else:
                    target_db["orders"].insert_one(order_doc)
            except DuplicateKeyError as exc:
                raise ConflictError(
                    "An order has already been placed for this confirmation ID."
                ) from exc
            except PyMongoError:
                if session is None:
                    _rollback_confirmation_safely(
                        target_db=target_db,
                        confirmation_id=consumed["confirmation_id"],
                        user_id=user_id,
                        used_at=consumed["used_at"],
                    )
                raise

            try:
                _record_status_history(
                    target_db=target_db,
                    order_id=order_id,
                    user_id=user_id,
                    to_status="PLACED",
                    from_status=None,
                    note="Order placed successfully.",
                    changed_at=now,
                    session=session,
                )
            except PyMongoError:
                if session is None:
                    try:
                        target_db["orders"].delete_one(
                            {"id": order_id, "user_id": user_id}
                        )
                    except PyMongoError:
                        pass
                    _rollback_confirmation_safely(
                        target_db=target_db,
                        confirmation_id=consumed["confirmation_id"],
                        user_id=user_id,
                        used_at=consumed["used_at"],
                    )
                raise

            # Conditional cart clear: only clear if cart version still matches the consumed snapshot
            expected_version = int(cart_doc.get("version", 1))
            cart_filter = {
                "id": cart_doc["id"],
                "user_id": user_id,
                "version": expected_version,
            }
            cart_update = {
                "$set": {
                    "restaurant_id": None,
                    "items": [],
                    "version": expected_version + 1,
                    "updated_at": now,
                }
            }
            if session is not None:
                target_db["carts"].update_one(cart_filter, cart_update, session=session)
            else:
                target_db["carts"].update_one(cart_filter, cart_update)

            return _serialize_order(order_doc)

        result = _run_with_optional_transaction(target_db, _execute_place)
        learn_from_placed_order(user_id=user_id, order_doc=result, db=target_db)
        _publish_order_tracking_event(user_id=user_id, order_id=result["order_id"], target_db=target_db)
        return result
    except (
        ForbiddenError,
        ConflictError,
        NotFoundError,
        ValidationServiceError,
    ):
        raise
    except PyMongoError as exc:
        raise ServiceError(
            "Database query failed while placing order.",
            status_code=503,
        ) from exc


def get_order_tracking(
    user_id: str,
    order_id: str,
    actor_user_id: Optional[str] = None,
    db: Optional[Database] = None,
) -> Dict[str, Any]:
    """Retrieve a user-owned order and its persisted status transition history."""
    if actor_user_id is not None and actor_user_id != user_id:
        raise ForbiddenError("Access denied for another user's order.")

    cleaned_order_id = validate_order_id(order_id)
    try:
        target_db = _resolve_db(db)
        order_doc = target_db["orders"].find_one(
            {"id": cleaned_order_id}, {"_id": 0}
        )
        if order_doc is None:
            raise NotFoundError(f"Order '{cleaned_order_id}' was not found.")
        if order_doc.get("user_id") != user_id:
            raise ForbiddenError("Access denied for another user's order.")

        history_docs = list(
            target_db["order_status_history"].find(
                {"order_id": cleaned_order_id, "user_id": user_id},
                {"_id": 0},
            )
        )
    except (
        ForbiddenError,
        ConflictError,
        NotFoundError,
        ValidationServiceError,
    ):
        raise
    except PyMongoError as exc:
        raise ServiceError(
            "Database query failed while retrieving order tracking.",
            status_code=503,
        ) from exc

    history_docs.sort(key=lambda h: h["changed_at"])
    history = [
        {
            "status": h["status"],
            "from_status": h.get("from_status"),
            "note": h.get("note"),
            "changed_at": h["changed_at"],
        }
        for h in history_docs
    ]
    return {
        **_serialize_order(order_doc),
        "status_history": history,
    }


def list_user_orders(
    user_id: str,
    page: int = 1,
    page_size: int = 20,
    actor_user_id: Optional[str] = None,
    db: Optional[Database] = None,
) -> Dict[str, Any]:
    """Return paginated order history for only the authenticated user, newest first."""
    if actor_user_id is not None and actor_user_id != user_id:
        raise ForbiddenError("Access denied for another user's order history.")

    try:
        target_db = _resolve_db(db)
        docs = list(
            target_db["orders"].find({"user_id": user_id}, {"_id": 0})
        )
    except PyMongoError as exc:
        raise ServiceError(
            "Database query failed while listing orders.",
            status_code=503,
        ) from exc

    docs.sort(key=lambda d: (d["created_at"], d["id"]), reverse=True)
    total = len(docs)
    total_pages = math.ceil(total / page_size) if total > 0 else 0
    offset = (page - 1) * page_size
    items = [_serialize_order(doc) for doc in docs[offset : offset + page_size]]

    return {
        "items": items,
        "total": total,
        "page": page,
        "page_size": page_size,
        "total_pages": total_pages,
    }


def transition_order_status(
    user_id: str,
    order_id: str,
    payload: OrderStatusUpdateRequest,
    actor_user_id: Optional[str] = None,
    db: Optional[Database] = None,
) -> Dict[str, Any]:
    """Advance an order along the valid simulated lifecycle transitions."""
    if actor_user_id is not None and actor_user_id != user_id:
        raise ForbiddenError("Access denied for updating another user's order.")

    cleaned_order_id = validate_order_id(order_id)
    target_status = payload.status
    if target_status == "CANCELLED":
        raise ValidationServiceError(
            "Use the order cancellation endpoint to cancel an eligible order."
        )

    try:
        target_db = _resolve_db(db)

        def _execute_transition(session: Optional[ClientSession]) -> Dict[str, Any]:
            order_doc = (
                target_db["orders"].find_one(
                    {"id": cleaned_order_id}, {"_id": 0}, session=session
                )
                if session is not None
                else target_db["orders"].find_one({"id": cleaned_order_id}, {"_id": 0})
            )
            if order_doc is None:
                raise NotFoundError(f"Order '{cleaned_order_id}' was not found.")
            if order_doc.get("user_id") != user_id:
                raise ForbiddenError("Access denied for updating another user's order.")

            current_status = order_doc["status"]
            previous_updated_at = order_doc["updated_at"]
            allowed = _ALLOWED_TRANSITIONS.get(current_status, set())
            if target_status not in allowed:
                raise ConflictError(
                    f"Invalid order status transition from '{current_status}' to '{target_status}'."
                )

            now = datetime.now(timezone.utc)
            find_update_kwargs: Dict[str, Any] = {
                "projection": {"_id": 0},
                "return_document": ReturnDocument.AFTER,
            }
            if session is not None:
                find_update_kwargs["session"] = session

            updated_doc = target_db["orders"].find_one_and_update(
                {
                    "id": cleaned_order_id,
                    "user_id": user_id,
                    "status": current_status,
                },
                {
                    "$set": {
                        "status": target_status,
                        "updated_at": now,
                    }
                },
                **find_update_kwargs,
            )
            if updated_doc is None:
                raise ConflictError(
                    "Order status was modified concurrently. Please retry."
                )

            note = (
                payload.note.strip()
                if payload.note and payload.note.strip()
                else f"Order status updated to {target_status}."
            )
            try:
                _record_status_history(
                    target_db=target_db,
                    order_id=cleaned_order_id,
                    user_id=user_id,
                    to_status=target_status,
                    from_status=current_status,
                    note=note,
                    changed_at=now,
                    session=session,
                )
            except PyMongoError:
                if session is None:
                    try:
                        target_db["orders"].update_one(
                            {
                                "id": cleaned_order_id,
                                "user_id": user_id,
                                "status": target_status,
                                "updated_at": now,
                            },
                            {
                                "$set": {
                                    "status": current_status,
                                    "updated_at": previous_updated_at,
                                }
                            },
                        )
                    except PyMongoError:
                        pass
                raise

            return _serialize_order(updated_doc)

        result = _run_with_optional_transaction(target_db, _execute_transition)
        _publish_order_tracking_event(user_id=user_id, order_id=cleaned_order_id, target_db=target_db)
        return result
    except (
        ForbiddenError,
        ConflictError,
        NotFoundError,
        ValidationServiceError,
    ):
        raise
    except PyMongoError as exc:
        raise ServiceError(
            "Database query failed while updating order status.",
            status_code=503,
        ) from exc


def cancel_order(
    user_id: str,
    order_id: str,
    payload: Optional[OrderCancelRequest] = None,
    actor_user_id: Optional[str] = None,
    db: Optional[Database] = None,
) -> Dict[str, Any]:
    """Cancel an eligible order (PLACED or ACCEPTED) atomically and record history."""
    if actor_user_id is not None and actor_user_id != user_id:
        raise ForbiddenError("Access denied for cancelling another user's order.")

    cleaned_order_id = validate_order_id(order_id)
    req = payload or OrderCancelRequest()
    reason = req.reason.strip() if req.reason and req.reason.strip() else "Cancelled by user."

    try:
        target_db = _resolve_db(db)

        def _execute_cancel(session: Optional[ClientSession]) -> Dict[str, Any]:
            order_doc = (
                target_db["orders"].find_one(
                    {"id": cleaned_order_id}, {"_id": 0}, session=session
                )
                if session is not None
                else target_db["orders"].find_one({"id": cleaned_order_id}, {"_id": 0})
            )
            if order_doc is None:
                raise NotFoundError(f"Order '{cleaned_order_id}' was not found.")
            if order_doc.get("user_id") != user_id:
                raise ForbiddenError("Access denied for cancelling another user's order.")

            current_status = order_doc["status"]
            previous_updated_at = order_doc["updated_at"]
            if current_status == "CANCELLED":
                raise ConflictError("Order has already been cancelled.")
            if current_status not in _CANCELLABLE_STATUSES:
                raise ConflictError(
                    f"Order cannot be cancelled once it is in '{current_status}' stage."
                )

            now = datetime.now(timezone.utc)
            find_update_kwargs: Dict[str, Any] = {
                "projection": {"_id": 0},
                "return_document": ReturnDocument.AFTER,
            }
            if session is not None:
                find_update_kwargs["session"] = session

            cancelled_doc = target_db["orders"].find_one_and_update(
                {
                    "id": cleaned_order_id,
                    "user_id": user_id,
                    "status": {"$in": sorted(_CANCELLABLE_STATUSES)},
                },
                {
                    "$set": {
                        "status": "CANCELLED",
                        "updated_at": now,
                        "cancelled_at": now,
                        "cancellation_reason": reason,
                    }
                },
                **find_update_kwargs,
            )
            if cancelled_doc is None:
                raise ConflictError(
                    "Order could not be cancelled because its status changed concurrently."
                )

            try:
                _record_status_history(
                    target_db=target_db,
                    order_id=cleaned_order_id,
                    user_id=user_id,
                    to_status="CANCELLED",
                    from_status=current_status,
                    note=reason,
                    changed_at=now,
                    session=session,
                )
            except PyMongoError:
                if session is None:
                    try:
                        target_db["orders"].update_one(
                            {
                                "id": cleaned_order_id,
                                "user_id": user_id,
                                "status": "CANCELLED",
                                "updated_at": now,
                            },
                            {
                                "$set": {
                                    "status": current_status,
                                    "updated_at": previous_updated_at,
                                    "cancelled_at": None,
                                    "cancellation_reason": None,
                                }
                            },
                        )
                    except PyMongoError:
                        pass
                raise

            return _serialize_order(cancelled_doc)

        result = _run_with_optional_transaction(target_db, _execute_cancel)
        _publish_order_tracking_event(user_id=user_id, order_id=cleaned_order_id, target_db=target_db)
        return result
    except (
        ForbiddenError,
        ConflictError,
        NotFoundError,
        ValidationServiceError,
    ):
        raise
    except PyMongoError as exc:
        raise ServiceError(
            "Database query failed while cancelling order.",
            status_code=503,
        ) from exc
