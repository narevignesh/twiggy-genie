"""Synchronous MongoDB Atlas client management and health utilities."""

import logging
import re
from typing import Any, Dict, Optional, Tuple
from urllib.parse import urlparse

from pymongo import MongoClient
from pymongo.collection import Collection
from pymongo.database import Database
from pymongo.errors import CollectionInvalid, PyMongoError

from app.config import get_settings

logger = logging.getLogger("twiggy_genie.database")

REQUIRED_COLLECTIONS: Tuple[str, ...] = (
    "users",
    "user_profiles",
    "restaurants",
    "dishes",
    "carts",
    "orders",
    "order_confirmations",
    "order_status_history",
)

_client: Optional[MongoClient] = None
_CREDENTIAL_PATTERN = re.compile(r"(mongodb(?:\+srv)?://)([^/@\s]+@)", re.IGNORECASE)


def _sanitize_error(exc: Exception) -> str:
    """Strip any URI credentials from exception messages before returning or logging."""
    message = str(exc)
    sanitized = _CREDENTIAL_PATTERN.sub(r"\1***:***@", message)
    return f"{type(exc).__name__}: {sanitized}" if sanitized else type(exc).__name__


def get_cluster_host() -> Optional[str]:
    """Return only the MongoDB cluster hostname without credentials."""
    settings = get_settings()
    if not settings.mongodb_uri:
        return None
    raw_uri = settings.mongodb_uri.get_secret_value().strip()
    if not raw_uri:
        return None
    parsed = urlparse(raw_uri)
    return parsed.hostname


def get_mongo_client() -> MongoClient:
    """Return a singleton PyMongo client configured for MongoDB Atlas."""
    global _client
    if _client is not None:
        return _client

    settings = get_settings()
    if not settings.is_mongodb_configured():
        raise ValueError(
            "MONGODB_URI is missing or still contains placeholder values."
        )

    uri = settings.mongodb_uri.get_secret_value().strip()
    _client = MongoClient(
        uri,
        tz_aware=True,
        serverSelectionTimeoutMS=10000,
        connectTimeoutMS=10000,
        socketTimeoutMS=30000,
    )
    logger.info(
        "Initialized MongoDB Atlas client for database=%s cluster_host=%s",
        settings.mongodb_database,
        get_cluster_host() or "unknown",
    )
    return _client


def get_database() -> Database:
    """Return the configured MongoDB database handle."""
    settings = get_settings()
    client = get_mongo_client()
    return client[settings.mongodb_database]


def get_collection(name: str) -> Collection:
    """Return a collection handle from the configured database."""
    return get_database()[name]


def ensure_collections() -> Dict[str, bool]:
    """Ensure all Phase 1 required collections exist in the database."""
    db = get_database()
    existing = set(db.list_collection_names())
    status: Dict[str, bool] = {}

    for name in REQUIRED_COLLECTIONS:
        if name not in existing:
            try:
                db.create_collection(name)
            except CollectionInvalid:
                pass
        status[name] = True

    return status


def ping_database() -> Tuple[bool, Dict[str, Any]]:
    """Ping MongoDB Atlas via admin.command('ping') without exposing secrets."""
    settings = get_settings()
    host = get_cluster_host()
    try:
        client = get_mongo_client()
        result = client.admin.command("ping")
        ok = bool(result.get("ok") == 1)
        return ok, {
            "connected": ok,
            "database": settings.mongodb_database,
            "cluster_host": host,
        }
    except (PyMongoError, ValueError) as exc:
        sanitized = _sanitize_error(exc)
        logger.warning(
            "MongoDB ping failed for database=%s cluster_host=%s: %s",
            settings.mongodb_database,
            host or "unknown",
            sanitized,
        )
        return False, {
            "connected": False,
            "database": settings.mongodb_database,
            "cluster_host": host,
            "error": (
                "Database connectivity check failed."
                if settings.is_production()
                else sanitized
            ),
        }
    except Exception as exc:
        sanitized = _sanitize_error(exc)
        logger.warning(
            "Unexpected database ping failure for database=%s cluster_host=%s: %s",
            settings.mongodb_database,
            host or "unknown",
            sanitized,
        )
        return False, {
            "connected": False,
            "database": settings.mongodb_database,
            "cluster_host": host,
            "error": "Database connectivity check failed.",
        }


def close_mongo_client() -> None:
    """Close the singleton MongoDB client if initialized."""
    global _client
    if _client is not None:
        _client.close()
        _client = None
        logger.info("Closed MongoDB Atlas client connection pool.")
