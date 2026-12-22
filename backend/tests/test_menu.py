"""Comprehensive tests for Module 2.3: Restaurant menu retrieval and dish details."""

from pymongo.errors import PyMongoError
import pytest

from app.api.dependencies import get_db
from app.main import app


@pytest.fixture()
def menu_db(fake_db):
    """Populate isolated fake_db with restaurants and rich dish attributes."""
    fake_db["restaurants"].insert_one(
        {
            "id": "R001",
            "name": "Chaat Hub 1",
            "city": "Bengaluru",
            "cuisine": "South Indian",
            "description": "South Indian favourites in Bengaluru, cooked fresh.",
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
            "id": "R004",
            "name": "Royal Biryani 4",
            "city": "Delhi",
            "cuisine": "Biryani",
            "description": "Closed biryani kitchen.",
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
            "price": 343,
            "prep_minutes": 10,
            "rating": 4.1,
        },
        {
            "id": "D0002",
            "restaurant_id": "R001",
            "name": "Chettinad Chicken",
            "veg_type": "nonveg",
            "jain_friendly": False,
            "spice_level": 5,
            "allergens": [],
            "price": 286,
            "prep_minutes": 18,
            "rating": 3.3,
        },
        {
            "id": "D0003",
            "restaurant_id": "R001",
            "name": "Rava Upma",
            "veg_type": "veg",
            "jain_friendly": True,
            "spice_level": 1,
            "allergens": ["gluten", "tree_nut"],
            "price": 190,
            "prep_minutes": 12,
            "rating": 4.6,
        },
        {
            "id": "D0004",
            "restaurant_id": "R001",
            "name": "Egg Appam",
            "veg_type": "egg",
            "jain_friendly": False,
            "spice_level": 2,
            "allergens": ["egg", "dairy"],
            "price": 240,
            "prep_minutes": 15,
            "rating": 4.4,
        },
        {
            "id": "D0005",
            "restaurant_id": "R001",
            "name": "Sweet Payasam",
            "veg_type": "veg",
            "jain_friendly": True,
            "spice_level": 0,
            "allergens": ["dairy", "tree_nut"],
            "price": 140,
            "prep_minutes": 10,
            "rating": 4.8,
        },
        {
            "id": "D0006",
            "restaurant_id": "R004",
            "name": "Peanut Chicken Bowl",
            "veg_type": "nonveg",
            "jain_friendly": False,
            "spice_level": 3,
            "allergens": ["peanut"],
            "price": 310,
            "prep_minutes": 20,
            "rating": 4.2,
        },
    ]
    for dish in dishes:
        fake_db["dishes"].insert_one(dish)

    return fake_db


def test_get_restaurant_menu_returns_context_and_items(client, menu_db):
    resp = client.get("/api/restaurants/R001/menu")
    assert resp.status_code == 200
    body = resp.json()
    assert body["restaurant_id"] == "R001"
    assert body["restaurant_name"] == "Chaat Hub 1"
    assert body["is_open"] is True
    assert body["total"] == 5
    assert len(body["items"]) == 5
    assert all("_id" not in item for item in body["items"])
    # Sorted by rating desc by default
    ratings = [item["rating"] for item in body["items"]]
    assert ratings == sorted(ratings, reverse=True)


def test_menu_keyword_search_and_regex_injection_safe(client, menu_db):
    resp = client.get("/api/restaurants/R001/menu", params={"q": "dosa"})
    assert resp.status_code == 200
    assert resp.json()["total"] == 1
    assert resp.json()["items"][0]["id"] == "D0001"

    inj = client.get("/api/restaurants/R001/menu", params={"q": ".*"})
    assert inj.status_code == 200
    assert inj.json()["total"] == 0


def test_menu_veg_type_and_jain_friendly_filters(client, menu_db):
    veg_resp = client.get("/api/restaurants/R001/menu", params={"veg_type": "veg"})
    assert veg_resp.status_code == 200
    assert {d["id"] for d in veg_resp.json()["items"]} == {"D0001", "D0003", "D0005"}

    egg_resp = client.get("/api/restaurants/R001/menu", params={"veg_type": "egg"})
    assert egg_resp.status_code == 200
    assert [d["id"] for d in egg_resp.json()["items"]] == ["D0004"]

    jain_resp = client.get("/api/restaurants/R001/menu", params={"jain_friendly": True})
    assert jain_resp.status_code == 200
    assert {d["id"] for d in jain_resp.json()["items"]} == {"D0003", "D0005"}


def test_menu_price_and_spice_level_filters(client, menu_db):
    price_resp = client.get(
        "/api/restaurants/R001/menu",
        params={"min_price": 150, "max_price": 290},
    )
    assert price_resp.status_code == 200
    assert {d["id"] for d in price_resp.json()["items"]} == {"D0002", "D0003", "D0004"}

    mild_zero = client.get("/api/restaurants/R001/menu", params={"spice_level": 0})
    assert mild_zero.status_code == 200
    assert [d["id"] for d in mild_zero.json()["items"]] == ["D0005"]

    spice_range = client.get(
        "/api/restaurants/R001/menu",
        params={"min_spice_level": 2, "max_spice_level": 4},
    )
    assert spice_range.status_code == 200
    assert {d["id"] for d in spice_range.json()["items"]} == {"D0001", "D0004"}


def test_menu_allergen_information_and_exclusion(client, menu_db):
    no_dairy = client.get(
        "/api/restaurants/R001/menu",
        params={"exclude_allergens": "Dairy"},
    )
    assert no_dairy.status_code == 200
    assert {d["id"] for d in no_dairy.json()["items"]} == {"D0001", "D0002", "D0003"}

    no_dairy_or_gluten = client.get(
        "/api/restaurants/R001/menu",
        params={"exclude_allergens": "dairy,gluten"},
    )
    assert no_dairy_or_gluten.status_code == 200
    assert {d["id"] for d in no_dairy_or_gluten.json()["items"]} == {"D0001", "D0002"}
    assert all(d["has_allergens"] is False for d in no_dairy_or_gluten.json()["items"])

    # Repeated query parameter format
    repeated = client.get(
        "/api/restaurants/R001/menu",
        params=[("exclude_allergens", "tree_nut"), ("exclude_allergens", "egg")],
    )
    assert repeated.status_code == 200
    assert {d["id"] for d in repeated.json()["items"]} == {"D0001", "D0002"}


def test_menu_sorting_and_pagination(client, menu_db):
    page1 = client.get(
        "/api/restaurants/R001/menu",
        params={"sort_by": "price", "sort_order": "asc", "page": 1, "page_size": 2},
    )
    assert page1.status_code == 200
    p1 = page1.json()
    assert p1["total"] == 5
    assert p1["total_pages"] == 3
    assert [d["id"] for d in p1["items"]] == ["D0005", "D0003"]

    page3 = client.get(
        "/api/restaurants/R001/menu",
        params={"sort_by": "price", "sort_order": "asc", "page": 3, "page_size": 2},
    )
    assert page3.status_code == 200
    assert [d["id"] for d in page3.json()["items"]] == ["D0001"]


def test_get_dish_detail_and_parent_restaurant_status(client, menu_db):
    d3 = client.get("/api/dishes/D0003")
    assert d3.status_code == 200
    b3 = d3.json()
    assert b3["id"] == "D0003"
    assert b3["allergens"] == ["gluten", "tree_nut"]
    assert b3["has_allergens"] is True
    assert b3["jain_friendly"] is True
    assert b3["restaurant_name"] == "Chaat Hub 1"
    assert b3["restaurant_city"] == "Bengaluru"
    assert b3["restaurant_is_open"] is True
    assert "_id" not in b3

    # Dish belonging to closed restaurant shows restaurant_is_open=False
    d6 = client.get("/api/dishes/D0006")
    assert d6.status_code == 200
    assert d6.json()["restaurant_is_open"] is False


def test_invalid_and_missing_ids_and_query_params(client, menu_db):
    assert client.get("/api/restaurants/R999/menu").status_code == 404
    assert client.get("/api/dishes/D9999").status_code == 404
    assert client.get("/api/restaurants/$bad/menu").status_code == 422
    assert client.get("/api/dishes/bad dish!").status_code == 422

    assert (
        client.get(
            "/api/restaurants/R001/menu",
            params={"min_price": 400, "max_price": 100},
        ).status_code
        == 422
    )
    assert (
        client.get(
            "/api/restaurants/R001/menu",
            params={"spice_level": 2, "min_spice_level": 1},
        ).status_code
        == 422
    )
    assert (
        client.get(
            "/api/restaurants/R001/menu",
            params={"min_spice_level": 4, "max_spice_level": 1},
        ).status_code
        == 422
    )
    assert (
        client.get("/api/restaurants/R001/menu", params={"spice_level": 6}).status_code
        == 422
    )
    assert (
        client.get("/api/restaurants/R001/menu", params={"veg_type": "vegan"}).status_code
        == 422
    )
    assert (
        client.get("/api/restaurants/R001/menu", params={"sort_by": "invalid"}).status_code
        == 422
    )
    assert client.get("/api/restaurants/R001/menu", params={"max_prep_minutes": 0}).status_code == 422

    prep_filtered = client.get(
        "/api/restaurants/R001/menu", params={"max_prep_minutes": 15}
    )
    assert prep_filtered.status_code == 200
    assert prep_filtered.json()["total"] >= 1
    assert all(item["prep_minutes"] <= 15 for item in prep_filtered.json()["items"])


def test_menu_database_errors_handled_safely(client, test_settings):
    class FailingCollection:
        def find_one(self, *_args, **_kwargs):
            raise PyMongoError("Internal cluster0.example.invalid error")

        def find(self, *_args, **_kwargs):
            raise PyMongoError("Internal cluster0.example.invalid error")

    class FailingDatabase:
        def __getitem__(self, _name):
            return FailingCollection()

    app.dependency_overrides[get_db] = lambda: FailingDatabase()
    try:
        menu_resp = client.get("/api/restaurants/R001/menu")
        assert menu_resp.status_code == 503
        assert "cluster0.example.invalid" not in menu_resp.text

        dish_resp = client.get("/api/dishes/D0001")
        assert dish_resp.status_code == 503
        assert "cluster0.example.invalid" not in dish_resp.text
    finally:
        app.dependency_overrides.clear()
