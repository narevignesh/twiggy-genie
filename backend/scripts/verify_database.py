"""Verify MongoDB Atlas connectivity, collections, imported dataset, and Gemini config."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any, Dict, List

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.config import get_settings  # noqa: E402
from app.database import (  # noqa: E402
    REQUIRED_COLLECTIONS,
    close_mongo_client,
    get_cluster_host,
    get_database,
    ping_database,
)

RESTAURANT_REQUIRED_FIELDS = (
    "id",
    "name",
    "city",
    "cuisine",
    "lat",
    "lng",
    "rating",
    "open_hours",
    "is_open",
    "price_band",
)

DISH_REQUIRED_FIELDS = (
    "id",
    "restaurant_id",
    "name",
    "veg_type",
    "jain_friendly",
    "spice_level",
    "allergens",
    "price",
    "prep_minutes",
    "rating",
)


def _sanitize_doc(doc: Dict[str, Any] | None) -> Dict[str, Any] | None:
    if doc is None:
        return None
    cleaned = dict(doc)
    if "_id" in cleaned:
        cleaned["_id"] = str(cleaned["_id"])
    return cleaned


def _find_duplicate_ids(collection) -> List[Dict[str, Any]]:
    pipeline = [
        {"$group": {"_id": "$id", "count": {"$sum": 1}}},
        {"$match": {"count": {"$gt": 1}}},
    ]
    return list(collection.aggregate(pipeline))


def _count_missing_fields(collection, required_fields: tuple[str, ...]) -> int:
    clauses = [
        {field: {"$exists": False}} for field in required_fields
    ] + [{field: None} for field in required_fields]
    return collection.count_documents({"$or": clauses})


def main() -> int:
    """Run all Phase 1 verification checks and return 0 on success."""
    settings = get_settings()
    all_passed = True

    print("=== Twiggy Genie Database & Config Verification (Phase 1) ===")
    print(f"Configured database: {settings.mongodb_database}")
    print(f"Cluster host:        {get_cluster_host() or 'not configured'}")
    print(
        f"Gemini API config:   {'configured' if settings.is_gemini_configured() else 'missing/placeholder'} "
        f"(model={settings.gemini_model})"
    )

    ok, ping_info = ping_database()
    if not ok:
        print(f"[FAIL] MongoDB Atlas ping failed: {ping_info.get('error', 'unknown error')}")
        return 1
    print("[PASS] MongoDB Atlas ping succeeded.")

    try:
        db = get_database()
        print(f"[PASS] Connected to database: {db.name}")

        existing_collections = set(db.list_collection_names())
        missing_collections = [
            name for name in REQUIRED_COLLECTIONS if name not in existing_collections
        ]
        if missing_collections:
            all_passed = False
            print(f"[FAIL] Missing collections: {', '.join(missing_collections)}")
        else:
            print(
                f"[PASS] All {len(REQUIRED_COLLECTIONS)} required collections are available."
            )

        restaurants_col = db["restaurants"]
        dishes_col = db["dishes"]

        restaurant_count = restaurants_col.count_documents({})
        dish_count = dishes_col.count_documents({})
        print(f"Restaurant count: {restaurant_count}")
        print(f"Dish count:       {dish_count}")

        if restaurant_count == 0 or dish_count == 0:
            all_passed = False
            print("[FAIL] Restaurants or dishes collection is empty.")
        else:
            print("[PASS] Restaurants and dishes collections are populated.")

        sample_restaurant = _sanitize_doc(restaurants_col.find_one({}, sort=[("id", 1)]))
        sample_dish = _sanitize_doc(dishes_col.find_one({}, sort=[("id", 1)]))

        print("\nSample restaurant document:")
        print(json.dumps(sample_restaurant, indent=2))
        print("\nSample dish document:")
        print(json.dumps(sample_dish, indent=2))

        # Verify restaurant-to-dish relationship using restaurant_id
        if sample_restaurant is not None:
            linked_count = dishes_col.count_documents(
                {"restaurant_id": sample_restaurant["id"]}
            )
            print(
                f"\nDishes linked to sample restaurant {sample_restaurant['id']}: {linked_count}"
            )
            if linked_count == 0:
                all_passed = False
                print(
                    f"[FAIL] No dishes linked to sample restaurant {sample_restaurant['id']}."
                )

        restaurant_ids = set(restaurants_col.distinct("id"))
        dish_restaurant_ids = set(dishes_col.distinct("restaurant_id"))
        orphan_restaurant_ids = sorted(dish_restaurant_ids - restaurant_ids)
        if orphan_restaurant_ids:
            all_passed = False
            print(
                f"[FAIL] Dishes reference unknown restaurant_ids: {orphan_restaurant_ids[:10]}"
            )
        else:
            print(
                f"[PASS] All {len(dish_restaurant_ids)} dish restaurant_id values map to existing restaurants."
            )

        # Verify no duplicate IDs
        dup_restaurants = _find_duplicate_ids(restaurants_col)
        dup_dishes = _find_duplicate_ids(dishes_col)
        if dup_restaurants or dup_dishes:
            all_passed = False
            print(
                f"[FAIL] Duplicate IDs detected (restaurants={len(dup_restaurants)}, dishes={len(dup_dishes)})."
            )
        else:
            print("[PASS] No duplicate dataset IDs in restaurants or dishes.")

        # Verify missing required fields
        missing_rest_fields = _count_missing_fields(
            restaurants_col, RESTAURANT_REQUIRED_FIELDS
        )
        missing_dish_fields = _count_missing_fields(dishes_col, DISH_REQUIRED_FIELDS)
        if missing_rest_fields > 0 or missing_dish_fields > 0:
            all_passed = False
            print(
                f"[FAIL] Documents with missing required fields "
                f"(restaurants={missing_rest_fields}, dishes={missing_dish_fields})."
            )
        else:
            print("[PASS] All restaurant and dish documents contain required fields.")

        if all_passed:
            print("\nVerification result: PASS")
            return 0
        print("\nVerification result: FAIL")
        return 1
    finally:
        close_mongo_client()


if __name__ == "__main__":
    raise SystemExit(main())
