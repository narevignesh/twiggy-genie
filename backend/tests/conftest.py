"""Pytest fixtures for isolated backend unit and FastAPI API tests."""

from __future__ import annotations

from copy import deepcopy
from pathlib import Path
import re
import sys
from typing import Any, Dict, List, Optional, Tuple

from fastapi.testclient import TestClient
from pymongo.errors import DuplicateKeyError
import pytest

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.api.dependencies import get_db  # noqa: E402
from app.config import get_settings  # noqa: E402
from app.main import app  # noqa: E402


class _UpdateResult:
    def __init__(self, matched_count: int, modified_count: int) -> None:
        self.matched_count = matched_count
        self.modified_count = modified_count


class InMemoryCollection:
    """Minimal in-memory PyMongo collection double supporting Module 2.1 operations."""

    def __init__(self) -> None:
        self._docs: List[Dict[str, Any]] = []
        self._unique_fields: List[Tuple[str, ...]] = []
        self._counter = 1

    def create_index(self, keys, unique: bool = False, **_kwargs) -> None:
        if unique:
            field_tuple = tuple(field for field, _ in keys)
            if field_tuple not in self._unique_fields:
                self._unique_fields.append(field_tuple)

    def _matches(self, doc: Dict[str, Any], query: Dict[str, Any]) -> bool:
        for key, condition in query.items():
            if key == "$or":
                if not any(self._matches(doc, sub) for sub in condition):
                    return False
                continue

            value = doc.get(key)
            if isinstance(condition, dict):
                if "$regex" in condition:
                    flags = re.IGNORECASE if "i" in condition.get("$options", "") else 0
                    if not isinstance(value, str) or re.search(
                        condition["$regex"], value, flags
                    ) is None:
                        return False
                if "$gte" in condition and (value is None or value < condition["$gte"]):
                    return False
                if "$lte" in condition and (value is None or value > condition["$lte"]):
                    return False
                if "$in" in condition and value not in condition["$in"]:
                    return False
                if "$nin" in condition:
                    excluded = condition["$nin"]
                    if isinstance(value, list):
                        if any(item in excluded for item in value):
                            return False
                    elif value in excluded:
                        return False
            elif value != condition:
                return False
        return True

    def _apply_projection(
        self, doc: Dict[str, Any], projection: Optional[Dict[str, int]]
    ) -> Dict[str, Any]:
        result = deepcopy(doc)
        if not projection:
            return result
        exclude_keys = {k for k, v in projection.items() if v == 0}
        include_keys = {k for k, v in projection.items() if v == 1}
        if include_keys:
            filtered = {k: v for k, v in result.items() if k in include_keys}
            if projection.get("_id", 1) != 0 and "_id" in result:
                filtered["_id"] = result["_id"]
            return filtered
        for key in exclude_keys:
            result.pop(key, None)
        return result

    def _check_unique(
        self, candidate: Dict[str, Any], ignore_index: Optional[int] = None
    ) -> None:
        for fields in self._unique_fields:
            key_vals = tuple(candidate.get(f) for f in fields)
            for idx, existing in enumerate(self._docs):
                if ignore_index is not None and idx == ignore_index:
                    continue
                if tuple(existing.get(f) for f in fields) == key_vals:
                    raise DuplicateKeyError(f"Duplicate key for {fields}")

    def find_one(
        self,
        query: Dict[str, Any],
        projection: Optional[Dict[str, int]] = None,
    ) -> Optional[Dict[str, Any]]:
        for doc in self._docs:
            if self._matches(doc, query):
                return self._apply_projection(doc, projection)
        return None

    def find(
        self,
        query: Optional[Dict[str, Any]] = None,
        projection: Optional[Dict[str, int]] = None,
    ) -> List[Dict[str, Any]]:
        active_query = query or {}
        return [
            self._apply_projection(doc, projection)
            for doc in self._docs
            if self._matches(doc, active_query)
        ]

    def insert_one(self, document: Dict[str, Any]) -> None:
        doc = deepcopy(document)
        if "_id" not in doc:
            doc["_id"] = f"mock_{self._counter}"
            self._counter += 1
        self._check_unique(doc)
        self._docs.append(doc)

    def update_one(
        self,
        query: Dict[str, Any],
        update: Dict[str, Any],
        upsert: bool = False,
    ) -> _UpdateResult:
        for idx, doc in enumerate(self._docs):
            if self._matches(doc, query):
                updated = deepcopy(doc)
                if "$set" in update:
                    updated.update(deepcopy(update["$set"]))
                self._check_unique(updated, ignore_index=idx)
                self._docs[idx] = updated
                return _UpdateResult(matched_count=1, modified_count=1)
        if upsert:
            new_doc = deepcopy(query)
            if "$setOnInsert" in update:
                new_doc.update(deepcopy(update["$setOnInsert"]))
            if "$set" in update:
                new_doc.update(deepcopy(update["$set"]))
            if "_id" not in new_doc:
                new_doc["_id"] = f"mock_{self._counter}"
                self._counter += 1
            self._check_unique(new_doc)
            self._docs.append(new_doc)
            return _UpdateResult(matched_count=0, modified_count=0)
        return _UpdateResult(matched_count=0, modified_count=0)


class InMemoryDatabase:
    """Minimal in-memory PyMongo database double."""

    def __init__(self) -> None:
        self._collections: Dict[str, InMemoryCollection] = {}

    def __getitem__(self, name: str) -> InMemoryCollection:
        if name not in self._collections:
            self._collections[name] = InMemoryCollection()
        return self._collections[name]


@pytest.fixture()
def test_settings(monkeypatch):
    """Provide deterministic test JWT configuration."""
    monkeypatch.setenv("JWT_SECRET", "test-only-jwt-secret-key-at-least-32-bytes")
    monkeypatch.setenv("JWT_ALGORITHM", "HS256")
    monkeypatch.setenv("JWT_EXPIRE_MINUTES", "60")
    get_settings.cache_clear()
    yield get_settings()
    get_settings.cache_clear()


@pytest.fixture()
def fake_db() -> InMemoryDatabase:
    """Provide a fresh isolated in-memory database per test."""
    return InMemoryDatabase()


@pytest.fixture()
def client(test_settings, fake_db):
    """FastAPI TestClient wired to the isolated in-memory database."""
    app.dependency_overrides[get_db] = lambda: fake_db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()
