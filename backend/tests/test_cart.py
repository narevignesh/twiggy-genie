"""Comprehensive isolated tests for Module 2.4: Cart Management."""

from pymongo.errors import PyMongoError
import pytest

from app.api.dependencies import get_db
from app.main import app
from app.schemas.cart import CartAddItemRequest, CartUpdateItemRequest
from app.services.cart_service import (
    clear_cart,
    get_cart,
    remove_cart_item,
    update_cart_item_quantity,
)
from app.services.exceptions import ForbiddenError


def _register_and_headers(client, email: str, name: str = "Test User"):
    resp = client.post(
        "/api/auth/register",
        json={"name": name, "email": email, "password": "StrongPass123!"},
    )
    assert resp.status_code == 201
    data = resp.json()
    return data["user"]["id"], {"Authorization": f"Bearer {data['access_token']}"}


@pytest.fixture()
def cart_db(fake_db):
    """Populate isolated fake_db with open/closed restaurants and available/unavailable dishes."""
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
            "name": "Dosa Express 2",
            "city": "Mumbai",
            "cuisine": "South Indian",
            "description": "Mumbai dosas.",
            "lat": 19.0760,
            "lng": 72.8777,
            "rating": 4.2,
            "open_hours": "10:00-23:00",
            "is_open": True,
            "price_band": 2,
        }
    )
    fake_db["restaurants"].insert_one(
        {
            "id": "R004",
            "name": "Closed Kitchen 4",
            "city": "Delhi",
            "cuisine": "Biryani",
            "description": "Currently closed.",
            "lat": 28.6139,
            "lng": 77.2090,
            "rating": 4.1,
            "open_hours": "10:00-23:00",
            "is_open": False,
            "price_band": 2,
        }
    )

    dishes = [
        {
            "id": "D0001",
            "restaurant_id": "R001",
            "name": "Mysore Masala Dosa",
            "veg_type": "veg",
            "jain_friendly": False,
            "spice_level": 4,
            "allergens": [],
            "price": 200,
            "prep_minutes": 10,
            "rating": 4.5,
        },
        {
            "id": "D0002",
            "restaurant_id": "R001",
            "name": "Decimal Special Coffee",
            "veg_type": "veg",
            "jain_friendly": True,
            "spice_level": 0,
            "allergens": ["dairy"],
            "price": 19.99,
            "prep_minutes": 10,
            "rating": 4.8,
        },
        {
            "id": "D0003",
            "restaurant_id": "R001",
            "name": "Sold Out Vada",
            "veg_type": "veg",
            "jain_friendly": True,
            "spice_level": 1,
            "allergens": [],
            "price": 90,
            "prep_minutes": 10,
            "rating": 4.0,
            "is_available": False,
        },
        {
            "id": "D0004",
            "restaurant_id": "R002",
            "name": "Mumbai Butter Dosa",
            "veg_type": "veg",
            "jain_friendly": False,
            "spice_level": 2,
            "allergens": ["dairy"],
            "price": 250,
            "prep_minutes": 15,
            "rating": 4.4,
        },
        {
            "id": "D0005",
            "restaurant_id": "R004",
            "name": "Closed Biryani",
            "veg_type": "nonveg",
            "jain_friendly": False,
            "spice_level": 3,
            "allergens": [],
            "price": 300,
            "prep_minutes": 20,
            "rating": 4.1,
        },
    ]
    for dish in dishes:
        fake_db["dishes"].insert_one(dish)

    return fake_db


def test_view_empty_cart(client, cart_db):
    user_id, headers = _register_and_headers(client, "empty@example.com")

    resp = client.get("/api/cart", headers=headers)
    assert resp.status_code == 200
    body = resp.json()
    assert body["cart_id"].startswith("C")
    assert body["user_id"] == user_id
    assert body["restaurant"] is None
    assert body["items"] == []
    assert body["item_count"] == 0
    assert body["total_quantity"] == 0
    assert body["subtotal"] == 0.0
    assert body["delivery_fee"] == 0.0
    assert body["grand_total"] == 0.0
    assert body["currency"] == "INR"
    assert body["updated_at"]
    assert "_id" not in body


def test_add_view_duplicate_increment_and_delivery_fee_thresholds(client, cart_db):
    user_id, headers = _register_and_headers(client, "shopper@example.com")

    # Add 1x D0001 (200 INR) -> below 500 threshold, delivery_fee=30
    add1 = client.post(
        "/api/cart/items",
        headers=headers,
        json={"dish_id": "D0001", "restaurant_id": "R001", "quantity": 1},
    )
    assert add1.status_code == 200
    b1 = add1.json()
    assert b1["user_id"] == user_id
    assert b1["restaurant"]["id"] == "R001"
    assert b1["items"][0]["dish_id"] == "D0001"
    assert b1["items"][0]["quantity"] == 1
    assert b1["items"][0]["unit_price"] == 200.0
    assert b1["items"][0]["item_subtotal"] == 200.0
    assert b1["subtotal"] == 200.0
    assert b1["delivery_fee"] == 30.0
    assert b1["grand_total"] == 230.0

    # Adding same dish again increments quantity -> 3x 200 = 600 (>= 500 threshold -> free delivery)
    add2 = client.post(
        "/api/cart/items",
        headers=headers,
        json={"dish_id": "D0001", "quantity": 2},
    )
    assert add2.status_code == 200
    b2 = add2.json()
    assert b2["item_count"] == 1
    assert b2["total_quantity"] == 3
    assert b2["items"][0]["quantity"] == 3
    assert b2["items"][0]["item_subtotal"] == 600.0
    assert b2["subtotal"] == 600.0
    assert b2["delivery_fee"] == 0.0
    assert b2["grand_total"] == 600.0

    # View populated cart returns identical state
    view = client.get("/api/cart", headers=headers)
    assert view.status_code == 200
    assert view.json()["grand_total"] == 600.0


def test_decimal_safe_totals_and_live_price_recalculation(client, cart_db):
    _user_id, headers = _register_and_headers(client, "decimal@example.com")

    # 3 * 19.99 = 59.97 exact (no float 59.970000000000006)
    add_resp = client.post(
        "/api/cart/items",
        headers=headers,
        json={"dish_id": "D0002", "quantity": 3},
    )
    assert add_resp.status_code == 200
    body = add_resp.json()
    assert body["items"][0]["item_subtotal"] == 59.97
    assert body["subtotal"] == 59.97
    assert body["delivery_fee"] == 30.0
    assert body["grand_total"] == 89.97

    # Simulate MongoDB dish price update -> GET /api/cart recalculates from current DB price
    cart_db["dishes"].update_one({"id": "D0002"}, {"$set": {"price": 25.50}})
    refreshed = client.get("/api/cart", headers=headers)
    assert refreshed.status_code == 200
    r_body = refreshed.json()
    assert r_body["items"][0]["unit_price"] == 25.5
    assert r_body["items"][0]["item_subtotal"] == 76.5
    assert r_body["subtotal"] == 76.5
    assert r_body["grand_total"] == 106.5

    # Client-supplied extra price fields are rejected (never trusted)
    forged = client.post(
        "/api/cart/items",
        headers=headers,
        json={"dish_id": "D0001", "quantity": 1, "unit_price": 1.0},
    )
    assert forged.status_code == 422


def test_update_remove_and_clear_cart_lifecycle(client, cart_db):
    _user_id, headers = _register_and_headers(client, "lifecycle@example.com")

    client.post("/api/cart/items", headers=headers, json={"dish_id": "D0001", "quantity": 1})
    client.post("/api/cart/items", headers=headers, json={"dish_id": "D0002", "quantity": 2})

    # Update quantity
    patched = client.patch(
        "/api/cart/items/D0001",
        headers=headers,
        json={"quantity": 2},
    )
    assert patched.status_code == 200
    p_body = patched.json()
    assert p_body["total_quantity"] == 4
    assert p_body["subtotal"] == 439.98
    assert p_body["delivery_fee"] == 30.0
    assert p_body["grand_total"] == 469.98

    # Remove one item
    removed_one = client.delete("/api/cart/items/D0001", headers=headers)
    assert removed_one.status_code == 200
    assert removed_one.json()["item_count"] == 1
    assert removed_one.json()["restaurant"]["id"] == "R001"

    # Remove last item -> restaurant cleared so user can switch restaurants
    removed_last = client.delete("/api/cart/items/D0002", headers=headers)
    assert removed_last.status_code == 200
    assert removed_last.json()["items"] == []
    assert removed_last.json()["restaurant"] is None
    assert removed_last.json()["grand_total"] == 0.0

    # Now adding from R002 succeeds
    other_rest = client.post(
        "/api/cart/items",
        headers=headers,
        json={"dish_id": "D0004", "quantity": 1},
    )
    assert other_rest.status_code == 200
    assert other_rest.json()["restaurant"]["id"] == "R002"

    # Clear cart
    cleared = client.delete("/api/cart", headers=headers)
    assert cleared.status_code == 200
    assert cleared.json()["items"] == []
    assert cleared.json()["restaurant"] is None
    assert cleared.json()["subtotal"] == 0.0
    assert cleared.json()["delivery_fee"] == 0.0
    assert cleared.json()["grand_total"] == 0.0


def test_single_restaurant_rule_rejects_mixing_restaurants(client, cart_db):
    _user_id, headers = _register_and_headers(client, "single@example.com")

    client.post("/api/cart/items", headers=headers, json={"dish_id": "D0001", "quantity": 1})
    conflict = client.post(
        "/api/cart/items",
        headers=headers,
        json={"dish_id": "D0004", "quantity": 1},
    )
    assert conflict.status_code == 409
    assert "clear your current cart" in conflict.json()["detail"].lower()

    # Original cart remains untouched
    cart = client.get("/api/cart", headers=headers).json()
    assert cart["restaurant"]["id"] == "R001"
    assert len(cart["items"]) == 1


def test_invalid_inputs_unavailable_dish_closed_restaurant_and_missing_items(
    client, cart_db
):
    _user_id, headers = _register_and_headers(client, "validation@example.com")

    # Invalid dish ID
    assert (
        client.post(
            "/api/cart/items",
            headers=headers,
            json={"dish_id": "$bad!", "quantity": 1},
        ).status_code
        == 422
    )
    assert client.patch(
        "/api/cart/items/$bad!", headers=headers, json={"quantity": 1}
    ).status_code == 422
    assert client.delete("/api/cart/items/$bad!", headers=headers).status_code == 422

    # Zero, negative, and excessive quantity
    for bad_qty in (0, -2, 51):
        assert (
            client.post(
                "/api/cart/items",
                headers=headers,
                json={"dish_id": "D0001", "quantity": bad_qty},
            ).status_code
            == 422
        )
        assert (
            client.patch(
                "/api/cart/items/D0001",
                headers=headers,
                json={"quantity": bad_qty},
            ).status_code
            == 422
        )

    # Dish not found
    assert (
        client.post(
            "/api/cart/items",
            headers=headers,
            json={"dish_id": "D9999", "quantity": 1},
        ).status_code
        == 404
    )

    # Unavailable dish
    unavail = client.post(
        "/api/cart/items",
        headers=headers,
        json={"dish_id": "D0003", "quantity": 1},
    )
    assert unavail.status_code == 422

    # Closed restaurant
    closed = client.post(
        "/api/cart/items",
        headers=headers,
        json={"dish_id": "D0005", "quantity": 1},
    )
    assert closed.status_code == 409

    # Dish-restaurant mismatch
    mismatch = client.post(
        "/api/cart/items",
        headers=headers,
        json={"dish_id": "D0001", "restaurant_id": "R002", "quantity": 1},
    )
    assert mismatch.status_code == 422

    # Missing cart item on PATCH and DELETE
    assert (
        client.patch(
            "/api/cart/items/D0001", headers=headers, json={"quantity": 2}
        ).status_code
        == 404
    )
    assert client.delete("/api/cart/items/D0001", headers=headers).status_code == 404

    # Cumulative quantity exceeding max (50)
    client.post("/api/cart/items", headers=headers, json={"dish_id": "D0001", "quantity": 40})
    over_max = client.post(
        "/api/cart/items", headers=headers, json={"dish_id": "D0001", "quantity": 11}
    )
    assert over_max.status_code == 422


def test_user_cart_ownership_isolation_and_unauthorized_access(client, cart_db):
    # Unauthenticated calls rejected
    assert client.get("/api/cart").status_code == 401
    assert client.post("/api/cart/items", json={"dish_id": "D0001", "quantity": 1}).status_code == 401
    assert client.patch("/api/cart/items/D0001", json={"quantity": 1}).status_code == 401
    assert client.delete("/api/cart/items/D0001").status_code == 401
    assert client.delete("/api/cart").status_code == 401

    user_a, headers_a = _register_and_headers(client, "usera_cart@example.com", "User A")
    user_b, headers_b = _register_and_headers(client, "userb_cart@example.com", "User B")

    client.post("/api/cart/items", headers=headers_a, json={"dish_id": "D0001", "quantity": 2})
    client.post("/api/cart/items", headers=headers_b, json={"dish_id": "D0004", "quantity": 1})

    # Clearing A's cart does not affect B's cart
    client.delete("/api/cart", headers=headers_a)
    cart_a = client.get("/api/cart", headers=headers_a).json()
    cart_b = client.get("/api/cart", headers=headers_b).json()
    assert cart_a["items"] == []
    assert cart_b["restaurant"]["id"] == "R002"
    assert cart_b["items"][0]["dish_id"] == "D0004"

    # Cross-user ownership enforced at shared service layer
    with pytest.raises(ForbiddenError):
        get_cart(user_id=user_b, actor_user_id=user_a, db=cart_db)
    with pytest.raises(ForbiddenError):
        update_cart_item_quantity(
            user_id=user_b,
            dish_id="D0004",
            payload=CartUpdateItemRequest(quantity=3),
            actor_user_id=user_a,
            db=cart_db,
        )
    with pytest.raises(ForbiddenError):
        remove_cart_item(user_id=user_b, dish_id="D0004", actor_user_id=user_a, db=cart_db)
    with pytest.raises(ForbiddenError):
        clear_cart(user_id=user_b, actor_user_id=user_a, db=cart_db)


def test_cart_database_failure_handled_safely(client, test_settings):
    user_id, headers = _register_and_headers(client, "dbfail@example.com")

    class FailingCollection:
        def create_index(self, *_args, **_kwargs):
            raise PyMongoError("Internal cluster0.example.invalid failure")

        def find_one(self, *_args, **_kwargs):
            raise PyMongoError("Internal cluster0.example.invalid failure")

    class FailingDatabase:
        def __getitem__(self, name):
            if name == "users":
                # Allow get_current_user dependency to authenticate cleanly
                return _AuthUsersStub(user_id)
            return FailingCollection()

    class _AuthUsersStub:
        def __init__(self, uid: str) -> None:
            self._uid = uid

        def find_one(self, query, _projection=None):
            if query.get("id") == self._uid:
                return {"id": self._uid, "name": "Test", "email": "dbfail@example.com"}
            return None

    app.dependency_overrides[get_db] = lambda: FailingDatabase()
    try:
        resp = client.get("/api/cart", headers=headers)
        assert resp.status_code == 503
        assert "cluster0.example.invalid" not in resp.text

        add_resp = client.post(
            "/api/cart/items",
            headers=headers,
            json={"dish_id": "D0001", "quantity": 1},
        )
        assert add_resp.status_code == 503
        assert "cluster0.example.invalid" not in add_resp.text
    finally:
        app.dependency_overrides.clear()


def test_cart_enforces_dietary_and_allergen_guardrails_on_add(client, cart_db):
    """M5 guardrail: never add a dish violating user's dietary preference or declared allergens."""
    cart_db["dishes"].insert_one(
        {
            "id": "D0006",
            "restaurant_id": "R001",
            "name": "Pepper Chicken Fry",
            "veg_type": "nonveg",
            "jain_friendly": False,
            "spice_level": 4,
            "allergens": [],
            "price": 280,
            "prep_minutes": 18,
            "rating": 4.5,
        }
    )

    # Veg user cannot add nonveg dish D0006
    _uid_v, h_veg = _register_and_headers(client, "veg_cart@example.com")
    veg_block = client.post("/api/cart/items", headers=h_veg, json={"dish_id": "D0006", "quantity": 1})
    assert veg_block.status_code == 422
    assert "vegetarian" in veg_block.json()["detail"].lower()
    assert client.get("/api/cart", headers=h_veg).json()["items"] == []

    # Jain user cannot add non-jain dish D0001
    reg_jain = client.post(
        "/api/auth/register",
        json={
            "name": "Jain User",
            "email": "jain_cart@example.com",
            "password": "StrongPass123!",
            "diet": "jain",
        },
    ).json()
    h_jain = {"Authorization": f"Bearer {reg_jain['access_token']}"}
    jain_block = client.post("/api/cart/items", headers=h_jain, json={"dish_id": "D0001", "quantity": 1})
    assert jain_block.status_code == 422
    assert "jain" in jain_block.json()["detail"].lower()
    assert client.get("/api/cart", headers=h_jain).json()["items"] == []

    # Dairy-allergic user cannot add D0002 (contains dairy), even at add-to-cart time
    reg_all = client.post(
        "/api/auth/register",
        json={
            "name": "Dairy Allergic",
            "email": "dairy_cart@example.com",
            "password": "StrongPass123!",
            "diet": "veg",
            "allergens": ["dairy"],
        },
    ).json()
    h_all = {"Authorization": f"Bearer {reg_all['access_token']}"}
    all_block = client.post("/api/cart/items", headers=h_all, json={"dish_id": "D0002", "quantity": 1})
    assert all_block.status_code == 422
    assert "dairy" in all_block.json()["detail"].lower()
    assert client.get("/api/cart", headers=h_all).json()["items"] == []


def test_cart_enforces_budget_inclusive_of_delivery_fee_on_add_and_update(client, cart_db):
    """M5 regression: add/update must enforce total = subtotal + delivery_fee <= budget."""
    cart_db["dishes"].insert_one(
        {
            "id": "D0007",
            "restaurant_id": "R001",
            "name": "Paneer Kadai Special",
            "veg_type": "veg",
            "jain_friendly": True,
            "spice_level": 3,
            "allergens": [],
            "price": 272,
            "prep_minutes": 15,
            "rating": 4.5,
        }
    )
    reg = client.post(
        "/api/auth/register",
        json={
            "name": "Budget Cart User",
            "email": "budget_cart@example.com",
            "password": "StrongPass123!",
            "diet": "veg",
            "budget": 300,
        },
    ).json()
    headers = {"Authorization": f"Bearer {reg['access_token']}"}

    # ₹272 + ₹30 delivery = ₹302 > ₹300 -> blocked on add, cart stays empty
    over = client.post("/api/cart/items", headers=headers, json={"dish_id": "D0007", "quantity": 1})
    assert over.status_code == 422
    assert "302.00" in over.json()["detail"]
    assert "300.00" in over.json()["detail"]
    assert client.get("/api/cart", headers=headers).json()["items"] == []

    # ₹200 + ₹30 delivery = ₹230 <= ₹300 -> succeeds
    ok = client.post("/api/cart/items", headers=headers, json={"dish_id": "D0001", "quantity": 1})
    assert ok.status_code == 200
    assert ok.json()["grand_total"] == 230.0

    # Updating qty to 2 -> 2 * 200 + 30 = 430 > ₹300 -> blocked on update, qty stays 1
    up_over = client.patch("/api/cart/items/D0001", headers=headers, json={"quantity": 2})
    assert up_over.status_code == 422
    assert client.get("/api/cart", headers=headers).json()["items"][0]["quantity"] == 1


def test_cart_replace_quantity_and_atomic_swap(client, cart_db):
    """M4 regression: replace_quantity sets exact qty and replace_cart atomically swaps dishes safely."""
    _uid, headers = _register_and_headers(client, "swap_cart@example.com")

    # Add D0001 qty=1
    assert client.post("/api/cart/items", headers=headers, json={"dish_id": "D0001", "quantity": 1}).status_code == 200
    # "make it two" using replace_quantity=True -> qty becomes 2 (not 3)
    rep = client.post(
        "/api/cart/items",
        headers=headers,
        json={"dish_id": "D0001", "quantity": 2, "replace_quantity": True},
    )
    assert rep.status_code == 200
    assert rep.json()["items"][0]["quantity"] == 2

    # Attempt invalid swap to sold-out dish D0003 with replace_cart=True -> original cart preserved!
    bad_swap = client.post(
        "/api/cart/items",
        headers=headers,
        json={"dish_id": "D0003", "quantity": 1, "replace_cart": True},
    )
    assert bad_swap.status_code == 422
    still = client.get("/api/cart", headers=headers).json()
    assert still["items"][0]["dish_id"] == "D0001"
    assert still["items"][0]["quantity"] == 2

    # Valid swap to D0004 (R002) using replace_cart=True -> replaces cart cleanly
    good_swap = client.post(
        "/api/cart/items",
        headers=headers,
        json={"dish_id": "D0004", "quantity": 1, "replace_cart": True},
    )
    assert good_swap.status_code == 200
    swapped = good_swap.json()
    assert swapped["restaurant"]["id"] == "R002"
    assert [i["dish_id"] for i in swapped["items"]] == ["D0004"]
