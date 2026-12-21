"""Comprehensive isolated tests for Module 2.6: Order Placement, Tracking, Cancellation, and History."""

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone

from pymongo.errors import PyMongoError
import pytest

from app.api.dependencies import get_db
from app.main import app


def _register_user(
    client,
    email: str,
    diet: str = "nonveg",
    allergens=None,
    budget=None,
    city: str = "Bengaluru",
    delivery_address: str = "Indiranagar, Bengaluru",
):
    resp = client.post(
        "/api/auth/register",
        json={
            "name": "Order Tester",
            "email": email,
            "password": "StrongPass123!",
            "diet": diet,
            "allergens": allergens or [],
            "budget": budget,
            "city": city,
            "delivery_address": delivery_address,
        },
    )
    assert resp.status_code == 201
    data = resp.json()
    return data["user"]["id"], {"Authorization": f"Bearer {data['access_token']}"}


@pytest.fixture()
def orders_db(fake_db):
    """Populate isolated fake_db with restaurants and dishes for order lifecycle tests."""
    fake_db["restaurants"].insert_one(
        {
            "id": "R001",
            "name": "Chaat Hub 1",
            "city": "Bengaluru",
            "cuisine": "South Indian",
            "description": "Fresh South Indian food.",
            "lat": 12.9716,
            "lng": 77.5946,
            "rating": 4.7,
            "open_hours": "10:00-23:00",
            "is_open": True,
            "price_band": 2,
        }
    )
    fake_db["restaurants"].insert_one(
        {
            "id": "R002",
            "name": "Mumbai Kitchen 2",
            "city": "Mumbai",
            "cuisine": "North Indian",
            "description": "Mumbai specials.",
            "lat": 19.0760,
            "lng": 72.8777,
            "rating": 4.4,
            "open_hours": "10:00-23:00",
            "is_open": True,
            "price_band": 2,
        }
    )

    dishes = [
        {
            "id": "D0001",
            "restaurant_id": "R001",
            "name": "Veg Masala Dosa",
            "veg_type": "veg",
            "jain_friendly": False,
            "spice_level": 3,
            "allergens": [],
            "price": 200,
            "prep_minutes": 10,
            "rating": 4.5,
        },
        {
            "id": "D0002",
            "restaurant_id": "R001",
            "name": "Jain Idli Plate",
            "veg_type": "veg",
            "jain_friendly": True,
            "spice_level": 1,
            "allergens": [],
            "price": 100,
            "prep_minutes": 12,
            "rating": 4.7,
        },
        {
            "id": "D0003",
            "restaurant_id": "R001",
            "name": "Chettinad Chicken",
            "veg_type": "nonveg",
            "jain_friendly": False,
            "spice_level": 4,
            "allergens": [],
            "price": 300,
            "prep_minutes": 20,
            "rating": 4.3,
        },
        {
            "id": "D0004",
            "restaurant_id": "R001",
            "name": "Peanut Chutney Special",
            "veg_type": "veg",
            "jain_friendly": True,
            "spice_level": 2,
            "allergens": ["peanut"],
            "price": 150,
            "prep_minutes": 10,
            "rating": 4.6,
        },
        {
            "id": "D0005",
            "restaurant_id": "R002",
            "name": "Paneer Tikka",
            "veg_type": "veg",
            "jain_friendly": False,
            "spice_level": 3,
            "allergens": ["dairy"],
            "price": 250,
            "prep_minutes": 18,
            "rating": 4.4,
        },
    ]
    for dish in dishes:
        fake_db["dishes"].insert_one(dish)

    return fake_db


def _preview(client, headers, dish_id="D0002", quantity=2, **preview_kwargs):
    client.post(
        "/api/cart/items",
        headers=headers,
        json={"dish_id": dish_id, "quantity": quantity},
    )
    resp = client.post("/api/orders/preview", headers=headers, json=preview_kwargs or None)
    assert resp.status_code == 200
    return resp.json()


def test_place_order_success_clears_only_own_cart_and_records_snapshot(client, orders_db):
    user_a, headers_a = _register_user(client, "place_a@example.com", diet="veg")
    _user_b, headers_b = _register_user(client, "place_b@example.com", diet="veg")

    # User B also has a cart that must remain untouched
    client.post("/api/cart/items", headers=headers_b, json={"dish_id": "D0005", "quantity": 1})

    preview = _preview(
        client,
        headers_a,
        dish_id="D0002",
        quantity=2,
        delivery_address="Koramangala, Bengaluru",
        lat=12.9352,
        lng=77.6245,
    )

    placed = client.post(
        "/api/orders",
        headers=headers_a,
        json={"confirmation_id": preview["confirmation_id"]},
    )
    assert placed.status_code == 201
    order = placed.json()
    assert order["order_id"].startswith("ORD_")
    assert order["user_id"] == user_a
    assert order["confirmation_id"] == preview["confirmation_id"]
    assert order["restaurant_id"] == "R001"
    assert order["restaurant_name"] == "Chaat Hub 1"
    assert order["items"][0]["dish_id"] == "D0002"
    assert order["items"][0]["unit_price"] == 100.0
    assert order["subtotal"] == 200.0
    assert order["delivery_fee"] == 30.0
    assert order["grand_total"] == 230.0
    assert order["delivery_address"] == "Koramangala, Bengaluru"
    assert order["eta"]["eta_basis"] == "distance_based"
    assert order["status"] == "PLACED"
    assert order["simulated_tracking"] is True
    assert order["refund_supported"] is False

    # User A's cart is cleared, User B's cart is untouched
    assert client.get("/api/cart", headers=headers_a).json()["items"] == []
    cart_b = client.get("/api/cart", headers=headers_b).json()
    assert len(cart_b["items"]) == 1
    assert cart_b["items"][0]["dish_id"] == "D0005"


def test_high_value_order_requires_explicit_confirmation(client, orders_db):
    _uid, headers = _register_user(client, "highval@example.com", diet="veg")
    preview = _preview(client, headers, dish_id="D0001", quantity=11)
    assert preview["grand_total"] == 2200.0
    assert preview["requires_explicit_confirmation"] is True

    # Missing explicit_confirmed=True is rejected and cart is preserved
    denied = client.post(
        "/api/orders",
        headers=headers,
        json={"confirmation_id": preview["confirmation_id"], "explicit_confirmed": False},
    )
    assert denied.status_code == 422
    assert len(client.get("/api/cart", headers=headers).json()["items"]) == 1

    # Explicit confirmation succeeds
    ok = client.post(
        "/api/orders",
        headers=headers,
        json={"confirmation_id": preview["confirmation_id"], "explicit_confirmed": True},
    )
    assert ok.status_code == 201
    assert ok.json()["grand_total"] == 2200.0


def test_invalid_expired_reused_foreign_and_duplicate_confirmations_preserve_cart(
    client, orders_db
):
    _ua, headers_a = _register_user(client, "owner_a@example.com", diet="veg")
    _ub, headers_b = _register_user(client, "owner_b@example.com", diet="veg")

    # Invalid confirmation token
    client.post("/api/cart/items", headers=headers_a, json={"dish_id": "D0002", "quantity": 1})
    assert (
        client.post(
            "/api/orders", headers=headers_a, json={"confirmation_id": "CONF_unknown"}
        ).status_code
        == 404
    )
    assert len(client.get("/api/cart", headers=headers_a).json()["items"]) == 1

    # Foreign confirmation belonging to another user
    prev_a = client.post("/api/orders/preview", headers=headers_a).json()
    assert (
        client.post(
            "/api/orders",
            headers=headers_b,
            json={"confirmation_id": prev_a["confirmation_id"]},
        ).status_code
        == 403
    )

    # Expired confirmation
    orders_db["order_confirmations"].update_one(
        {"confirmation_id": prev_a["confirmation_id"]},
        {"$set": {"expires_at": datetime.now(timezone.utc) - timedelta(minutes=1)}},
    )
    assert (
        client.post(
            "/api/orders",
            headers=headers_a,
            json={"confirmation_id": prev_a["confirmation_id"]},
        ).status_code
        == 422
    )
    assert len(client.get("/api/cart", headers=headers_a).json()["items"]) == 1

    # Fresh confirmation succeeds once, then reuse / duplicate order is rejected
    fresh = client.post("/api/orders/preview", headers=headers_a).json()
    first_place = client.post(
        "/api/orders",
        headers=headers_a,
        json={"confirmation_id": fresh["confirmation_id"]},
    )
    assert first_place.status_code == 201

    reuse = client.post(
        "/api/orders",
        headers=headers_a,
        json={"confirmation_id": fresh["confirmation_id"]},
    )
    assert reuse.status_code == 409
    assert len(orders_db["orders"].find({"confirmation_id": fresh["confirmation_id"]})) == 1


def test_concurrent_order_placement_prevents_duplicate_orders(client, orders_db):
    _uid, headers = _register_user(client, "race_order@example.com", diet="veg")
    preview = _preview(client, headers, dish_id="D0002", quantity=2)

    def _submit():
        return client.post(
            "/api/orders",
            headers=headers,
            json={"confirmation_id": preview["confirmation_id"]},
        ).status_code

    with ThreadPoolExecutor(max_workers=8) as pool:
        statuses = list(pool.map(lambda _i: _submit(), range(8)))

    assert statuses.count(201) == 1
    assert statuses.count(409) == 7
    assert len(orders_db["orders"].find({"confirmation_id": preview["confirmation_id"]})) == 1


def test_cart_version_mismatch_snapshot_drift_and_race_protection(client, orders_db):
    user_id, headers = _register_user(client, "drift@example.com", diet="veg")
    preview = _preview(client, headers, dish_id="D0002", quantity=1)
    conf_id = preview["confirmation_id"]

    # Cart version mismatch (simulating version bump without invalidation flag)
    orders_db["carts"].update_one({"user_id": user_id}, {"$set": {"version": 999}})
    ver_fail = client.post("/api/orders", headers=headers, json={"confirmation_id": conf_id})
    assert ver_fail.status_code == 409
    assert len(client.get("/api/cart", headers=headers).json()["items"]) == 1

    # Fresh preview -> price change causes snapshot hash mismatch
    prev2 = client.post("/api/orders/preview", headers=headers).json()
    orders_db["dishes"].update_one({"id": "D0002"}, {"$set": {"price": 150}})
    hash_fail = client.post(
        "/api/orders",
        headers=headers,
        json={"confirmation_id": prev2["confirmation_id"]},
    )
    assert hash_fail.status_code == 409
    assert len(client.get("/api/cart", headers=headers).json()["items"]) == 1


def test_cart_mutation_race_protection_does_not_erase_newer_cart(
    client, orders_db, monkeypatch
):
    user_id, headers = _register_user(client, "cart_race@example.com", diet="veg")
    preview = _preview(client, headers, dish_id="D0002", quantity=1)

    # Simulate a concurrent cart modification occurring right before the conditional clear
    from app.services import order_service

    original_record = order_service._record_status_history

    def _simulate_concurrent_cart_edit(*args, **kwargs):
        original_record(*args, **kwargs)
        orders_db["carts"].update_one(
            {"user_id": user_id},
            {
                "$set": {
                    "restaurant_id": "R002",
                    "items": [{"dish_id": "D0005", "quantity": 2}],
                    "version": 99,
                }
            },
        )

    monkeypatch.setattr(order_service, "_record_status_history", _simulate_concurrent_cart_edit)

    placed = client.post(
        "/api/orders",
        headers=headers,
        json={"confirmation_id": preview["confirmation_id"]},
    )
    assert placed.status_code == 201

    # Newer cart (version 99) must NOT be erased by the completed order's cart clear!
    cart_after = client.get("/api/cart", headers=headers).json()
    assert cart_after["restaurant"]["id"] == "R002"
    assert cart_after["items"][0]["dish_id"] == "D0005"
    assert cart_after["items"][0]["quantity"] == 2


def test_place_order_rejects_unavailable_dish_closed_restaurant_and_profile_violations(
    client, orders_db
):
    # Unavailable dish after preview
    _u1, h1 = _register_user(client, "unavail_ord@example.com", diet="veg")
    p1 = _preview(client, h1, dish_id="D0002", quantity=1)
    orders_db["dishes"].update_one({"id": "D0002"}, {"$set": {"is_available": False}})
    assert (
        client.post("/api/orders", headers=h1, json={"confirmation_id": p1["confirmation_id"]}).status_code
        == 422
    )
    orders_db["dishes"].update_one({"id": "D0002"}, {"$set": {"is_available": True}})

    # Closed restaurant after preview
    p2 = client.post("/api/orders/preview", headers=h1).json()
    orders_db["restaurants"].update_one({"id": "R001"}, {"$set": {"is_open": False}})
    assert (
        client.post("/api/orders", headers=h1, json={"confirmation_id": p2["confirmation_id"]}).status_code
        == 409
    )
    orders_db["restaurants"].update_one({"id": "R001"}, {"$set": {"is_open": True}})

    # Diet restriction changed after preview
    _u3, h3 = _register_user(client, "diet_ord@example.com", diet="nonveg")
    p3 = _preview(client, h3, dish_id="D0003", quantity=1)
    client.patch("/api/profile", headers=h3, json={"diet": "veg"})
    assert (
        client.post("/api/orders", headers=h3, json={"confirmation_id": p3["confirmation_id"]}).status_code
        == 422
    )

    # Allergen restriction added after preview
    _u4, h4 = _register_user(client, "all_ord@example.com", diet="veg")
    p4 = _preview(client, h4, dish_id="D0004", quantity=1)
    client.patch("/api/profile", headers=h4, json={"allergens": ["peanut"]})
    assert (
        client.post("/api/orders", headers=h4, json={"confirmation_id": p4["confirmation_id"]}).status_code
        == 422
    )

    # Budget tightened after preview
    _u5, h5 = _register_user(client, "bud_ord@example.com", diet="veg", budget=500)
    p5 = _preview(client, h5, dish_id="D0002", quantity=2)
    client.patch("/api/profile", headers=h5, json={"budget": 100})
    assert (
        client.post("/api/orders", headers=h5, json={"confirmation_id": p5["confirmation_id"]}).status_code
        == 422
    )


def test_order_tracking_and_lifecycle_transitions(client, orders_db):
    _ua, headers_a = _register_user(client, "track_a@example.com", diet="veg")
    _ub, headers_b = _register_user(client, "track_b@example.com", diet="veg")

    preview = _preview(client, headers_a, dish_id="D0002", quantity=2)
    order_id = client.post(
        "/api/orders",
        headers=headers_a,
        json={"confirmation_id": preview["confirmation_id"]},
    ).json()["order_id"]

    # Unauthorized & cross-user tracking blocked
    assert client.get(f"/api/orders/{order_id}").status_code == 401
    assert client.get(f"/api/orders/{order_id}/tracking").status_code == 401
    assert client.get(f"/api/orders/{order_id}", headers=headers_b).status_code == 403
    assert client.get(f"/api/orders/{order_id}/tracking", headers=headers_b).status_code == 403

    # Invalid transitions rejected (cannot skip PLACED -> DELIVERED or use CANCELLED via status)
    assert (
        client.patch(
            f"/api/orders/{order_id}/status",
            headers=headers_a,
            json={"status": "DELIVERED"},
        ).status_code
        == 409
    )
    assert (
        client.patch(
            f"/api/orders/{order_id}/status",
            headers=headers_a,
            json={"status": "CANCELLED"},
        ).status_code
        == 422
    )

    # Valid sequential lifecycle: PLACED -> ACCEPTED -> PREPARING -> OUT_FOR_DELIVERY -> DELIVERED
    for next_status in ("ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED"):
        step = client.patch(
            f"/api/orders/{order_id}/status",
            headers=headers_a,
            json={"status": next_status},
        )
        assert step.status_code == 200
        assert step.json()["status"] == next_status

    # Delivered order cannot be changed arbitrarily
    assert (
        client.patch(
            f"/api/orders/{order_id}/status",
            headers=headers_a,
            json={"status": "PREPARING"},
        ).status_code
        == 409
    )

    # Persisted tracking timeline contains all 5 statuses in order
    tracking = client.get(f"/api/orders/{order_id}/tracking", headers=headers_a)
    assert tracking.status_code == 200
    t_body = tracking.json()
    assert t_body["simulated_tracking"] is True
    assert [h["status"] for h in t_body["status_history"]] == [
        "PLACED",
        "ACCEPTED",
        "PREPARING",
        "OUT_FOR_DELIVERY",
        "DELIVERED",
    ]


def test_order_cancellation_eligibility_and_duplicate_prevention(client, orders_db):
    _uid, headers = _register_user(client, "cancel@example.com", diet="veg")

    # Cancel eligible PLACED order
    p1 = _preview(client, headers, dish_id="D0002", quantity=1)
    o1 = client.post(
        "/api/orders", headers=headers, json={"confirmation_id": p1["confirmation_id"]}
    ).json()["order_id"]

    cancelled = client.post(
        f"/api/orders/{o1}/cancel",
        headers=headers,
        json={"reason": "Ordered by mistake"},
    )
    assert cancelled.status_code == 200
    c_body = cancelled.json()
    assert c_body["status"] == "CANCELLED"
    assert c_body["cancelled_at"] is not None
    assert c_body["cancellation_reason"] == "Ordered by mistake"
    assert c_body["refund_supported"] is False

    # Duplicate cancellation rejected
    dup_cancel = client.post(f"/api/orders/{o1}/cancel", headers=headers)
    assert dup_cancel.status_code == 409

    # Ineligible order (PREPARING) cannot be cancelled
    p2 = _preview(client, headers, dish_id="D0002", quantity=1)
    o2 = client.post(
        "/api/orders", headers=headers, json={"confirmation_id": p2["confirmation_id"]}
    ).json()["order_id"]
    client.patch(f"/api/orders/{o2}/status", headers=headers, json={"status": "ACCEPTED"})
    client.patch(f"/api/orders/{o2}/status", headers=headers, json={"status": "PREPARING"})

    ineligible = client.post(f"/api/orders/{o2}/cancel", headers=headers)
    assert ineligible.status_code == 409
    assert "PREPARING" in ineligible.json()["detail"]


def test_order_history_isolation_and_pagination(client, orders_db):
    _ua, headers_a = _register_user(client, "hist_a@example.com", diet="veg")
    _ub, headers_b = _register_user(client, "hist_b@example.com", diet="veg")

    created_a_ids = []
    for _ in range(3):
        prev = _preview(client, headers_a, dish_id="D0002", quantity=1)
        ord_id = client.post(
            "/api/orders",
            headers=headers_a,
            json={"confirmation_id": prev["confirmation_id"]},
        ).json()["order_id"]
        created_a_ids.append(ord_id)

    prev_b = _preview(client, headers_b, dish_id="D0005", quantity=1)
    ord_b_id = client.post(
        "/api/orders",
        headers=headers_b,
        json={"confirmation_id": prev_b["confirmation_id"]},
    ).json()["order_id"]

    # User A sees only A's orders, newest first, paginated
    p1 = client.get("/api/orders", headers=headers_a, params={"page": 1, "page_size": 2})
    assert p1.status_code == 200
    b1 = p1.json()
    assert b1["total"] == 3
    assert b1["total_pages"] == 2
    assert len(b1["items"]) == 2
    assert all(item["order_id"] in created_a_ids for item in b1["items"])
    assert ord_b_id not in {item["order_id"] for item in b1["items"]}
    assert b1["items"][0]["created_at"] >= b1["items"][1]["created_at"]

    p2 = client.get("/api/orders", headers=headers_a, params={"page": 2, "page_size": 2})
    assert p2.status_code == 200
    assert len(p2.json()["items"]) == 1

    # User B sees only B's order
    hb = client.get("/api/orders", headers=headers_b).json()
    assert hb["total"] == 1
    assert hb["items"][0]["order_id"] == ord_b_id


def test_order_endpoints_database_failure_handled_safely(client, test_settings):
    user_id, headers = _register_user(client, "ord_dbfail@example.com")

    class _AuthUsersStub:
        def find_one(self, query, _projection=None):
            if query.get("id") == user_id:
                return {"id": user_id, "name": "Test", "email": "ord_dbfail@example.com"}
            return None

    class FailingCollection:
        def create_index(self, *_args, **_kwargs):
            raise PyMongoError("Internal cluster0.example.invalid error")

        def find_one(self, *_args, **_kwargs):
            raise PyMongoError("Internal cluster0.example.invalid error")

        def find(self, *_args, **_kwargs):
            raise PyMongoError("Internal cluster0.example.invalid error")

    class FailingDatabase:
        def __getitem__(self, name):
            if name == "users":
                return _AuthUsersStub()
            return FailingCollection()

    app.dependency_overrides[get_db] = lambda: FailingDatabase()
    try:
        r_place = client.post(
            "/api/orders", headers=headers, json={"confirmation_id": "CONF_123"}
        )
        assert r_place.status_code == 503
        assert "cluster0.example.invalid" not in r_place.text

        r_hist = client.get("/api/orders", headers=headers)
        assert r_hist.status_code == 503
        assert "cluster0.example.invalid" not in r_hist.text

        r_track = client.get("/api/orders/ORD_123", headers=headers)
        assert r_track.status_code == 503
        assert "cluster0.example.invalid" not in r_track.text
    finally:
        app.dependency_overrides.clear()


def test_confirmation_rollback_safety_on_order_insert_failure(
    client, orders_db, monkeypatch
):
    user_id, headers = _register_user(client, "rollback_safe@example.com", diet="veg")
    preview = _preview(client, headers, dish_id="D0002", quantity=1)
    conf_id = preview["confirmation_id"]

    original_insert = orders_db["orders"].insert_one

    def _fail_insert(_doc):
        raise PyMongoError("Simulated transient insert failure")

    monkeypatch.setattr(orders_db["orders"], "insert_one", _fail_insert)
    resp = client.post("/api/orders", headers=headers, json={"confirmation_id": conf_id})
    assert resp.status_code == 503

    # Confirmation reverted safely to PENDING and cart preserved, so retry succeeds!
    conf_doc = orders_db["order_confirmations"].find_one({"confirmation_id": conf_id})
    assert conf_doc["status"] == "PENDING"
    assert conf_doc["used_at"] is None
    assert len(client.get("/api/cart", headers=headers).json()["items"]) == 1

    monkeypatch.setattr(orders_db["orders"], "insert_one", original_insert)
    retry = client.post("/api/orders", headers=headers, json={"confirmation_id": conf_id})
    assert retry.status_code == 201

    # Direct guard: _rollback_confirmation_safely cannot revert if order exists or used_at differs
    from app.services.order_service import _rollback_confirmation_safely

    _rollback_confirmation_safely(orders_db, conf_id, user_id, used_at=datetime.now(timezone.utc))
    assert orders_db["order_confirmations"].find_one({"confirmation_id": conf_id})["status"] == "USED"


def test_status_history_persistence_failure_rolls_back_order_mutations(
    client, orders_db, monkeypatch
):
    _uid, headers = _register_user(client, "hist_rollback@example.com", diet="veg")
    preview = _preview(client, headers, dish_id="D0002", quantity=1)
    conf_id = preview["confirmation_id"]

    original_hist_insert = orders_db["order_status_history"].insert_one

    def _fail_hist(_doc):
        raise PyMongoError("Simulated history write failure")

    # 1. History failure during place_order deletes partial order and reverts confirmation
    monkeypatch.setattr(orders_db["order_status_history"], "insert_one", _fail_hist)
    place_fail = client.post("/api/orders", headers=headers, json={"confirmation_id": conf_id})
    assert place_fail.status_code == 503
    assert orders_db["orders"].find({}) == []
    assert orders_db["order_confirmations"].find_one({"confirmation_id": conf_id})["status"] == "PENDING"

    # Place normally now
    monkeypatch.setattr(orders_db["order_status_history"], "insert_one", original_hist_insert)
    order_id = client.post(
        "/api/orders", headers=headers, json={"confirmation_id": conf_id}
    ).json()["order_id"]

    # 2. History failure during transition_order_status reverts order status to PLACED
    monkeypatch.setattr(orders_db["order_status_history"], "insert_one", _fail_hist)
    trans_fail = client.patch(
        f"/api/orders/{order_id}/status", headers=headers, json={"status": "ACCEPTED"}
    )
    assert trans_fail.status_code == 503
    assert orders_db["orders"].find_one({"id": order_id})["status"] == "PLACED"

    # 3. History failure during cancel_order reverts order status to PLACED
    cancel_fail = client.post(f"/api/orders/{order_id}/cancel", headers=headers)
    assert cancel_fail.status_code == 503
    order_after = orders_db["orders"].find_one({"id": order_id})
    assert order_after["status"] == "PLACED"
    assert order_after["cancelled_at"] is None


def test_concurrent_cancel_and_status_transition_race(client, orders_db):
    _uid, headers = _register_user(client, "race_cancel@example.com", diet="veg")
    preview = _preview(client, headers, dish_id="D0002", quantity=1)
    order_id = client.post(
        "/api/orders", headers=headers, json={"confirmation_id": preview["confirmation_id"]}
    ).json()["order_id"]
    client.patch(f"/api/orders/{order_id}/status", headers=headers, json={"status": "ACCEPTED"})

    def _do_cancel():
        return client.post(f"/api/orders/{order_id}/cancel", headers=headers).status_code

    def _do_prepare():
        return client.patch(
            f"/api/orders/{order_id}/status",
            headers=headers,
            json={"status": "PREPARING"},
        ).status_code

    with ThreadPoolExecutor(max_workers=2) as pool:
        f1 = pool.submit(_do_cancel)
        f2 = pool.submit(_do_prepare)
        codes = sorted([f1.result(), f2.result()])

    # Strictly one wins (200) and one gets Conflict (409)
    assert codes == [200, 409]
    tracking = client.get(f"/api/orders/{order_id}/tracking", headers=headers).json()
    assert tracking["status"] in {"CANCELLED", "PREPARING"}
    assert tracking["status_history"][-1]["status"] == tracking["status"]
