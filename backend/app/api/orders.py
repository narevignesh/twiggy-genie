"""Order preview REST API routes (Module 2.5)."""

from typing import Any, Dict, Optional

from fastapi import APIRouter, Body, Depends
from pymongo.database import Database

from app.api.dependencies import get_current_user, get_db
from app.schemas.order import OrderPreviewRequest, OrderPreviewResponse
from app.services.order_service import generate_order_preview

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
