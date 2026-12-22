"""Order preview, placement, tracking, cancellation, and history REST API routes."""

import asyncio
import json
from typing import Any, Dict, Optional

from fastapi import APIRouter, Body, Depends, Query, Request, status
from fastapi.responses import StreamingResponse
from pymongo.database import Database

from app.api.dependencies import get_current_user, get_db
from app.schemas.order import (
    OrderCancelRequest,
    OrderHistoryResponse,
    OrderPlaceRequest,
    OrderPreviewRequest,
    OrderPreviewResponse,
    OrderResponse,
    OrderStatusUpdateRequest,
    OrderTrackingResponse,
)
from app.services.order_service import (
    cancel_order,
    generate_order_preview,
    get_order_tracking,
    list_user_orders,
    place_order,
    subscribe_order_stream,
    transition_order_status,
    unsubscribe_order_stream,
)

router = APIRouter(prefix="/api/orders", tags=["orders"])


@router.post("/preview", response_model=OrderPreviewResponse)
def preview_order(
    payload: Optional[OrderPreviewRequest] = Body(default=None),
    current_user: Dict[str, Any] = Depends(get_current_user),
    db: Database = Depends(get_db),
):
    """Validate cart, dietary/allergen/budget constraints, and generate an order preview."""
    user_id = current_user["id"]
    return generate_order_preview(
        user_id=user_id,
        payload=payload,
        actor_user_id=user_id,
        db=db,
    )


@router.post("", response_model=OrderResponse, status_code=status.HTTP_201_CREATED)
def create_order(
    payload: OrderPlaceRequest,
    current_user: Dict[str, Any] = Depends(get_current_user),
    db: Database = Depends(get_db),
):
    """Place an immutable order from a valid, unexpired, single-use confirmation ID."""
    user_id = current_user["id"]
    return place_order(
        user_id=user_id,
        payload=payload,
        actor_user_id=user_id,
        db=db,
    )


@router.get("", response_model=OrderHistoryResponse)
def read_order_history(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    current_user: Dict[str, Any] = Depends(get_current_user),
    db: Database = Depends(get_db),
):
    """Retrieve paginated order history for the authenticated user, newest first."""
    user_id = current_user["id"]
    return list_user_orders(
        user_id=user_id,
        page=page,
        page_size=page_size,
        actor_user_id=user_id,
        db=db,
    )


@router.get("/{order_id}", response_model=OrderTrackingResponse)
def read_order_detail(
    order_id: str,
    current_user: Dict[str, Any] = Depends(get_current_user),
    db: Database = Depends(get_db),
):
    """Retrieve a user-owned order and its persisted status transition history."""
    user_id = current_user["id"]
    return get_order_tracking(
        user_id=user_id,
        order_id=order_id,
        actor_user_id=user_id,
        db=db,
    )


@router.get("/{order_id}/tracking", response_model=OrderTrackingResponse)
def read_order_tracking(
    order_id: str,
    current_user: Dict[str, Any] = Depends(get_current_user),
    db: Database = Depends(get_db),
):
    """Retrieve persisted order tracking details and status timeline."""
    user_id = current_user["id"]
    return get_order_tracking(
        user_id=user_id,
        order_id=order_id,
        actor_user_id=user_id,
        db=db,
    )


def _format_sse(event: str, data: Any) -> str:
    return f"event: {event}\ndata: {json.dumps(data, default=str)}\n\n"


@router.get("/{order_id}/stream")
async def stream_order_tracking(
    order_id: str,
    request: Request,
    once: bool = Query(default=False),
    current_user: Dict[str, Any] = Depends(get_current_user),
    db: Database = Depends(get_db),
):
    """Stream real-time Server-Sent Events when a user-owned order updates status."""
    user_id = current_user["id"]
    initial = get_order_tracking(
        user_id=user_id,
        order_id=order_id,
        actor_user_id=user_id,
        db=db,
    )
    resolved_order_id = initial["order_id"]

    async def event_generator():
        loop = asyncio.get_running_loop()
        queue = subscribe_order_stream(resolved_order_id, loop)
        last_status = initial["status"]
        last_updated = str(initial["updated_at"])
        try:
            yield _format_sse("tracking", initial)
            if once or last_status in {"DELIVERED", "CANCELLED"}:
                return

            while True:
                if await request.is_disconnected():
                    break
                try:
                    update = await asyncio.wait_for(queue.get(), timeout=2.0)
                except asyncio.TimeoutError:
                    # Also check DB in case another worker or script updated status
                    try:
                        current = get_order_tracking(
                            user_id=user_id,
                            order_id=resolved_order_id,
                            actor_user_id=user_id,
                            db=db,
                        )
                    except Exception:
                        break
                    if (
                        current["status"] != last_status
                        or str(current["updated_at"]) != last_updated
                    ):
                        update = current
                    else:
                        yield ": keep-alive\n\n"
                        continue

                last_status = update["status"]
                last_updated = str(update["updated_at"])
                yield _format_sse("tracking", update)
                if last_status in {"DELIVERED", "CANCELLED"}:
                    break
        finally:
            unsubscribe_order_stream(resolved_order_id, loop, queue)

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@router.patch("/{order_id}/status", response_model=OrderResponse)
def update_order_status(
    order_id: str,
    payload: OrderStatusUpdateRequest,
    current_user: Dict[str, Any] = Depends(get_current_user),
    db: Database = Depends(get_db),
):
    """Advance a user-owned order along the valid simulated status lifecycle."""
    user_id = current_user["id"]
    return transition_order_status(
        user_id=user_id,
        order_id=order_id,
        payload=payload,
        actor_user_id=user_id,
        db=db,
    )


@router.post("/{order_id}/cancel", response_model=OrderResponse)
def cancel_user_order(
    order_id: str,
    payload: Optional[OrderCancelRequest] = Body(default=None),
    current_user: Dict[str, Any] = Depends(get_current_user),
    db: Database = Depends(get_db),
):
    """Cancel an eligible order (PLACED or ACCEPTED) for the authenticated user."""
    user_id = current_user["id"]
    return cancel_order(
        user_id=user_id,
        order_id=order_id,
        payload=payload,
        actor_user_id=user_id,
        db=db,
    )
