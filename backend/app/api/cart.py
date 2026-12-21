"""User-scoped cart management REST API routes."""

from typing import Any, Dict

from fastapi import APIRouter, Depends
from pymongo.database import Database

from app.api.dependencies import get_current_user, get_db
from app.schemas.cart import (
    CartAddItemRequest,
    CartResponse,
    CartUpdateItemRequest,
)
from app.services.cart_service import (
    add_item_to_cart,
    clear_cart,
    get_cart,
    remove_cart_item,
    update_cart_item_quantity,
)

router = APIRouter(prefix="/api/cart", tags=["cart"])


@router.get("", response_model=CartResponse)
def read_cart(
    current_user: Dict[str, Any] = Depends(get_current_user),
    db: Database = Depends(get_db),
):
    """View the authenticated user's current cart and totals."""
    user_id = current_user["id"]
    return get_cart(user_id=user_id, actor_user_id=user_id, db=db)


@router.post("/items", response_model=CartResponse)
def add_cart_item(
    payload: CartAddItemRequest,
    current_user: Dict[str, Any] = Depends(get_current_user),
    db: Database = Depends(get_db),
):
    """Add a dish to the authenticated user's cart."""
    user_id = current_user["id"]
    return add_item_to_cart(
        user_id=user_id,
        payload=payload,
        actor_user_id=user_id,
        db=db,
    )


@router.patch("/items/{dish_id}", response_model=CartResponse)
def patch_cart_item(
    dish_id: str,
    payload: CartUpdateItemRequest,
    current_user: Dict[str, Any] = Depends(get_current_user),
    db: Database = Depends(get_db),
):
    """Update the quantity of an existing dish in the authenticated user's cart."""
    user_id = current_user["id"]
    return update_cart_item_quantity(
        user_id=user_id,
        dish_id=dish_id,
        payload=payload,
        actor_user_id=user_id,
        db=db,
    )


@router.delete("/items/{dish_id}", response_model=CartResponse)
def delete_cart_item(
    dish_id: str,
    current_user: Dict[str, Any] = Depends(get_current_user),
    db: Database = Depends(get_db),
):
    """Remove an item from the authenticated user's cart."""
    user_id = current_user["id"]
    return remove_cart_item(
        user_id=user_id,
        dish_id=dish_id,
        actor_user_id=user_id,
        db=db,
    )


@router.delete("", response_model=CartResponse)
def delete_cart(
    current_user: Dict[str, Any] = Depends(get_current_user),
    db: Database = Depends(get_db),
):
    """Clear all items from the authenticated user's cart."""
    user_id = current_user["id"]
    return clear_cart(user_id=user_id, actor_user_id=user_id, db=db)
