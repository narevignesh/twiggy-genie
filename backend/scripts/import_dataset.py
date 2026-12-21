"""Safely extract the dataset ZIP (if needed) and import restaurants and dishes into MongoDB Atlas."""

from __future__ import annotations

import csv
import json
import sys
import zipfile
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from pymongo import ASCENDING, UpdateOne
from pymongo.errors import BulkWriteError, PyMongoError

BACKEND_DIR = Path(__file__).resolve().parent.parent
PROJECT_ROOT = BACKEND_DIR.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.config import get_settings  # noqa: E402
from app.database import (  # noqa: E402
    close_mongo_client,
    ensure_collections,
    get_cluster_host,
    get_database,
    ping_database,
)

DATASET_DIR = PROJECT_ROOT / "dataset"
EXTRACTED_DIR = DATASET_DIR / "extracted"
BATCH_SIZE = 500


def find_zip_file(dataset_dir: Path) -> Optional[Path]:
    """Return the first ZIP file in dataset_dir, if any."""
    if not dataset_dir.is_dir():
        return None
    zips = sorted(dataset_dir.glob("*.zip"))
    return zips[0] if zips else None


def safe_extract_zip(zip_path: Path, extract_dir: Path) -> List[Path]:
    """Safely extract zip_path into extract_dir, preventing path traversal."""
    resolved_target = extract_dir.resolve()
    resolved_target.mkdir(parents=True, exist_ok=True)
    extracted_files: List[Path] = []

    with zipfile.ZipFile(zip_path, "r") as zf:
        for member in zf.infolist():
            member_path = (resolved_target / member.filename).resolve()
            if not member_path.is_relative_to(resolved_target):
                raise ValueError(
                    f"Unsafe ZIP entry path detected: {member.filename}"
                )

        zf.extractall(resolved_target)
        for member in zf.infolist():
            if not member.is_dir():
                extracted_files.append((resolved_target / member.filename).resolve())

    return extracted_files


def find_dataset_file(search_root: Path, stems: Tuple[str, ...]) -> Optional[Path]:
    """Find the first matching file (JSON preferred over CSV) under search_root."""
    for ext in (".json", ".csv"):
        for stem in stems:
            matches = sorted(search_root.rglob(f"{stem}{ext}"))
            if matches:
                return matches[0]
    return None


def _parse_bool(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        lowered = value.strip().lower()
        if lowered in {"true", "1", "yes"}:
            return True
        if lowered in {"false", "0", "no"}:
            return False
    raise ValueError(f"Invalid boolean value: {value!r}")


def _normalize_csv_restaurant(row: Dict[str, str]) -> Dict[str, Any]:
    record: Dict[str, Any] = dict(row)
    record["lat"] = float(row["lat"])
    record["lng"] = float(row["lng"])
    record["rating"] = float(row["rating"])
    record["is_open"] = _parse_bool(row["is_open"])
    record["price_band"] = int(row["price_band"])
    return record


def _normalize_csv_dish(row: Dict[str, str]) -> Dict[str, Any]:
    record: Dict[str, Any] = dict(row)
    record["jain_friendly"] = _parse_bool(row["jain_friendly"])
    record["spice_level"] = int(row["spice_level"])
    raw_allergens = row.get("allergens", "")
    record["allergens"] = (
        [item.strip() for item in raw_allergens.split(";") if item.strip()]
        if raw_allergens
        else []
    )
    record["price"] = float(row["price"]) if "." in str(row["price"]) else int(row["price"])
    record["prep_minutes"] = int(row["prep_minutes"])
    record["rating"] = float(row["rating"])
    return record


def load_records(
    file_path: Path, kind: str
) -> Tuple[List[Dict[str, Any]], int]:
    """Load records from JSON or CSV, isolating malformed items safely."""
    valid_records: List[Dict[str, Any]] = []
    malformed_count = 0

    if file_path.suffix.lower() == ".json":
        with file_path.open("r", encoding="utf-8") as fh:
            data = json.load(fh)
        if not isinstance(data, list):
            raise ValueError(f"Expected JSON array in {file_path.name}")
        raw_items = data
    elif file_path.suffix.lower() == ".csv":
        with file_path.open("r", encoding="utf-8", newline="") as fh:
            raw_items = list(csv.DictReader(fh))
    else:
        raise ValueError(f"Unsupported dataset format: {file_path.suffix}")

    for item in raw_items:
        if not isinstance(item, dict):
            malformed_count += 1
            continue
        try:
            if file_path.suffix.lower() == ".csv":
                record = (
                    _normalize_csv_restaurant(item)
                    if kind == "restaurant"
                    else _normalize_csv_dish(item)
                )
            else:
                record = dict(item)

            record_id = record.get("id")
            if not isinstance(record_id, str) or not record_id.strip():
                malformed_count += 1
                continue

            if kind == "dish":
                rest_id = record.get("restaurant_id")
                if not isinstance(rest_id, str) or not rest_id.strip():
                    malformed_count += 1
                    continue

            valid_records.append(record)
        except (KeyError, TypeError, ValueError):
            malformed_count += 1

    return valid_records, malformed_count


def upsert_records(
    collection, records: List[Dict[str, Any]], label: str
) -> Tuple[int, int, int]:
    """Upsert records in batches using unique dataset 'id'."""
    upserted = 0
    modified = 0
    matched = 0
    total = len(records)

    for start in range(0, total, BATCH_SIZE):
        batch = records[start : start + BATCH_SIZE]
        operations = [
            UpdateOne({"id": doc["id"]}, {"$set": doc}, upsert=True)
            for doc in batch
        ]
        if not operations:
            continue
        result = collection.bulk_write(operations, ordered=False)
        upserted += result.upserted_count
        modified += result.modified_count
        matched += result.matched_count
        processed = min(start + len(batch), total)
        print(f"  {label}: {processed}/{total} processed...")

    return upserted, modified, matched


def main() -> int:
    """Run dataset extraction (if needed) and import into MongoDB Atlas."""
    settings = get_settings()
    print("=== Twiggy Genie Dataset Import (Phase 1) ===")
    print(f"Target database: {settings.mongodb_database}")
    print(f"Cluster host: {get_cluster_host() or 'not configured'}")

    zip_path = find_zip_file(DATASET_DIR)
    if zip_path is not None:
        if not EXTRACTED_DIR.exists() or not any(EXTRACTED_DIR.rglob("*")):
            print(f"Extracting dataset ZIP: {zip_path.name}")
            extracted = safe_extract_zip(zip_path, EXTRACTED_DIR)
            print(f"Extracted {len(extracted)} files to dataset/extracted/")
        else:
            print(f"Using existing extracted files in dataset/extracted/ (ZIP preserved: {zip_path.name})")
    elif not EXTRACTED_DIR.exists():
        print("ERROR: No dataset ZIP found in dataset/ and dataset/extracted/ does not exist.")
        return 1

    restaurants_file = find_dataset_file(EXTRACTED_DIR, ("restaurants",))
    dishes_file = find_dataset_file(EXTRACTED_DIR, ("dishes",))

    if restaurants_file is None or dishes_file is None:
        print("ERROR: Could not locate restaurants and dishes dataset files in dataset/extracted/.")
        return 1

    print(f"Restaurants file: {restaurants_file.relative_to(PROJECT_ROOT)}")
    print(f"Dishes file:      {dishes_file.relative_to(PROJECT_ROOT)}")

    restaurants, malformed_restaurants = load_records(restaurants_file, "restaurant")
    dishes, malformed_dishes = load_records(dishes_file, "dish")

    print(
        f"Loaded restaurants: {len(restaurants)} valid, {malformed_restaurants} malformed/skipped"
    )
    print(
        f"Loaded dishes:      {len(dishes)} valid, {malformed_dishes} malformed/skipped"
    )

    ok, ping_info = ping_database()
    if not ok:
        print(f"ERROR: MongoDB Atlas connection failed: {ping_info.get('error', 'unknown error')}")
        return 1

    try:
        db = get_database()
        ensure_collections()

        restaurants_col = db["restaurants"]
        dishes_col = db["dishes"]

        restaurants_col.create_index([("id", ASCENDING)], unique=True, name="uq_restaurant_id")
        dishes_col.create_index([("id", ASCENDING)], unique=True, name="uq_dish_id")
        dishes_col.create_index([("restaurant_id", ASCENDING)], name="idx_dish_restaurant_id")

        print("\nUpserting records into MongoDB Atlas...")
        r_upserted, r_modified, r_matched = upsert_records(
            restaurants_col, restaurants, "restaurants"
        )
        d_upserted, d_modified, d_matched = upsert_records(
            dishes_col, dishes, "dishes"
        )

        total_restaurants = restaurants_col.count_documents({})
        total_dishes = dishes_col.count_documents({})

        print("\nImport Summary:")
        print(
            f"  restaurants -> upserted={r_upserted}, matched={r_matched}, modified={r_modified}, total_in_db={total_restaurants}"
        )
        print(
            f"  dishes      -> upserted={d_upserted}, matched={d_matched}, modified={d_modified}, total_in_db={total_dishes}"
        )
        print("\nDataset import completed successfully.")
        return 0
    except (BulkWriteError, PyMongoError) as exc:
        print(f"ERROR: Database import failed ({type(exc).__name__}).")
        return 1
    finally:
        close_mongo_client()


if __name__ == "__main__":
    raise SystemExit(main())
