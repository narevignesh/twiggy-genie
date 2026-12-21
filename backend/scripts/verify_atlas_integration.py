"""Isolated non-destructive MongoDB Atlas integration verification (Module 2.7)."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path
import sys

from pymongo.errors import DuplicateKeyError

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.database import close_mongo_client, get_mongo_client, ping_database  # noqa: E402
from app.schemas.auth import UserRegisterRequest  # noqa: E402
from app.schemas.cart import CartAddItemRequest  # noqa: E402
from app.schemas.order import (  # noqa: E402
    OrderCancelRequest,
    OrderPlaceRequest,
    OrderStatusUpdateRequest,
)
from app.services.auth_service import ensure_auth_indexes, register_user  # noqa: E402
from app.services.cart_service import add_item_to_cart, ensure_cart_indexes  # noqa: E402
from app.services.exceptions import ConflictError  # noqa: E402
from app.services.menu_service import get_restaurant_menu  # noqa: E402
from app.services.order_service import (  # noqa: E402
    cancel_order,
    ensure_order_confirmation_indexes,
    ensure_order_indexes,
    generate_order_preview,
    place_order,
    transition_order_status,
)
from app.services.restaurant_service import list_restaurants  # noqa: E402

TEMP_TEST_DB = "twiggy_genie_integration_test"


def main() -> int:
    """Verify real MongoDB Atlas indexes, queries, transactions, and concurrency safely."""
    print("=== Twiggy Genie MongoDB Atlas Integration Verification ===")
    ok, ping_info = ping_database()
    if not ok:
        print(f"[FAIL] Atlas ping failed: {ping_info.get('error')}")
        return 1
    print(f"[PASS] Atlas ping succeeded (host={ping_info.get('cluster_host')}).")

    client = get_mongo_client()
    # Ensure production database counts are recorded before and verified untouched after
    prod_db = client["twiggy_genie"]
    prod_rest_before = prod_db["restaurants"].count_documents({})
    prod_dish_before = prod_db["dishes"].count_documents({})

    client.drop_database(TEMP_TEST_DB)
    test_db = client[TEMP_TEST_DB]

    try:
        # 1. Seed isolated temp DB and initialize all indexes
        test_db["restaurants"].insert_one(
            {
                "id": "R001",
                "name": "Integration Hub",
                "city": "Bengaluru",
                "cuisine": "South Indian",
                "description": "Integration test restaurant.",
                "lat": 12.9716,
                "lng": 77.5946,
                "rating": 4.7,
                "open_hours": "10:00-23:00",
                "is_open": True,
                "price_band": 2,
            }
        )
        test_db["dishes"].insert_one(
            {
                "id": "D0001",
                "restaurant_id": "R001",
                "name": "Integration Masala Dosa",
                "veg_type": "veg",
                "jain_friendly": True,
                "spice_level": 2,
                "allergens": [],
                "price": 200,
                "prep_minutes": 10,
                "rating": 4.6,
            }
        )

        ensure_auth_indexes(test_db)
        ensure_cart_indexes(test_db)
        ensure_order_confirmation_indexes(test_db)
        ensure_order_indexes(test_db)

        assert "uq_user_email" in test_db["users"].index_information()
        assert "uq_cart_user_id" in test_db["carts"].index_information()
        assert "uq_confirmation_id" in test_db["order_confirmations"].index_information()
        assert "uq_order_confirmation_id" in test_db["orders"].index_information()
        print("[PASS] All unique indexes initialized and verified.")

        # 2. Query filters & timezone-aware datetime verification
        rest_res = list_restaurants(city="Bengaluru", veg_only=True, db=test_db)
        assert rest_res["total"] == 1
        menu_res = get_restaurant_menu("R001", veg_type="veg", jain_friendly=True, db=test_db)
        assert menu_res["total"] == 1

        reg = register_user(
            UserRegisterRequest(
                name="Atlas Tester",
                email="atlas_test@example.com",
                password="StrongPassword123!",
                diet="veg",
                city="Bengaluru",
            ),
            db=test_db,
        )
        uid = reg["user"]["id"]
        user_row = test_db["users"].find_one({"id": uid})
        assert user_row["created_at"].tzinfo is not None
        assert user_row["created_at"].utcoffset() == timedelta(0)
        print("[PASS] Timezone-aware UTC datetimes and restaurant/menu queries verified.")

        # 3. Duplicate key index verification
        try:
            test_db["users"].insert_one(
                {
                    "id": "U_DUP",
                    "name": "Dup",
                    "email": "atlas_test@example.com",
                    "password_hash": "x",
                    "created_at": datetime.now(timezone.utc),
                }
            )
            raise AssertionError("Expected DuplicateKeyError on duplicate user email")
        except DuplicateKeyError:
            print("[PASS] MongoDB unique index DuplicateKeyError verified.")

        # 4. Atomic confirmation consumption & 6-thread concurrent order placement
        add_item_to_cart(uid, CartAddItemRequest(dish_id="D0001", quantity=2), db=test_db)
        preview = generate_order_preview(uid, db=test_db)
        conf_id = preview["confirmation_id"]

        def _try_place(_i: int):
            try:
                res = place_order(
                    uid, OrderPlaceRequest(confirmation_id=conf_id), db=test_db
                )
                return ("OK", res["order_id"])
            except ConflictError:
                return ("CONFLICT", None)

        with ThreadPoolExecutor(max_workers=6) as pool:
            outcomes = list(pool.map(_try_place, range(6)))

        ok_ids = [oid for status, oid in outcomes if status == "OK"]
        conflicts = sum(1 for status, _ in outcomes if status == "CONFLICT")
        assert len(ok_ids) == 1 and conflicts == 5, outcomes
        order_id = ok_ids[0]
        assert test_db["orders"].count_documents({"confirmation_id": conf_id}) == 1
        assert test_db["carts"].find_one({"user_id": uid})["items"] == []
        print("[PASS] 6-thread concurrent Atlas transaction place_order: 1 OK, 5 CONFLICT.")

        # 5. Concurrent status transition vs cancellation race
        transition_order_status(
            uid, order_id, OrderStatusUpdateRequest(status="ACCEPTED"), db=test_db
        )

        def _race_cancel():
            try:
                cancel_order(
                    uid, order_id, OrderCancelRequest(reason="Atlas race"), db=test_db
                )
                return "CANCELLED"
            except ConflictError:
                return "CONFLICT"

        def _race_prepare():
            try:
                transition_order_status(
                    uid,
                    order_id,
                    OrderStatusUpdateRequest(status="PREPARING"),
                    db=test_db,
                )
                return "PREPARING"
            except ConflictError:
                return "CONFLICT"

        with ThreadPoolExecutor(max_workers=2) as pool:
            f_c = pool.submit(_race_cancel)
            f_p = pool.submit(_race_prepare)
            race_outcomes = sorted([f_c.result(), f_p.result()])

        assert race_outcomes in (
            ["CANCELLED", "CONFLICT"],
            ["CONFLICT", "PREPARING"],
        ), race_outcomes
        hist_count = test_db["order_status_history"].count_documents({"order_id": order_id})
        assert hist_count == 3, hist_count
        print(
            f"[PASS] Concurrent cancel vs transition race resolved cleanly ({race_outcomes}, history={hist_count})."
        )
    finally:
        client.drop_database(TEMP_TEST_DB)
        remaining_dbs = client.list_database_names()
        assert TEMP_TEST_DB not in remaining_dbs
        prod_rest_after = prod_db["restaurants"].count_documents({})
        prod_dish_after = prod_db["dishes"].count_documents({})
        assert prod_rest_after == prod_rest_before
        assert prod_dish_after == prod_dish_before
        close_mongo_client()

    print(
        f"[PASS] Temporary DB '{TEMP_TEST_DB}' dropped; production 'twiggy_genie' untouched "
        f"(restaurants={prod_rest_after}, dishes={prod_dish_after})."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
