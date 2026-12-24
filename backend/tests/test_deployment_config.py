"""Production deployment, Render config, logging, and health endpoint readiness tests."""

from __future__ import annotations

from fastapi.testclient import TestClient
from pydantic import ValidationError
import pytest

from app import database
from app.config import Settings, get_settings
from app.main import app


def test_production_readiness_rejects_missing_or_weak_config(monkeypatch):
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv("MONGODB_URI", "mongodb+srv://USERNAME:PASSWORD@cluster0.xxxxx.mongodb.net/")
    monkeypatch.setenv("JWT_SECRET", "short-secret")
    monkeypatch.setenv("CORS_ORIGINS", "")
    settings = Settings()

    errors = settings.validate_production_readiness()
    assert any("MONGODB_URI" in e for e in errors)
    assert any("JWT_SECRET" in e for e in errors)
    assert any("CORS_ORIGINS" in e for e in errors)


def test_production_readiness_passes_with_valid_env(monkeypatch):
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv("MONGODB_URI", "mongodb+srv://appuser:strongpass@cluster0.abcde.mongodb.net/")
    monkeypatch.setenv("JWT_SECRET", "0123456789abcdef0123456789abcdef")
    monkeypatch.setenv("CORS_ORIGINS", "https://twiggy-genie.vercel.app/")
    monkeypatch.setenv("LOG_LEVEL", "warning")
    monkeypatch.setenv("PUBLIC_BASE_URL", "https://twiggy-genie-api.onrender.com/")
    settings = Settings()

    assert settings.is_production() is True
    assert settings.log_level == "WARNING"
    assert settings.public_base_url == "https://twiggy-genie-api.onrender.com"
    assert settings.cors_origins == ["https://twiggy-genie.vercel.app"]
    assert settings.validate_production_readiness() == []


def test_invalid_log_level_rejected():
    with pytest.raises(ValidationError):
        Settings(LOG_LEVEL="VERBOSE")


def test_production_lifespan_refuses_weak_jwt_secret(monkeypatch):
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv("MONGODB_URI", "mongodb+srv://appuser:strongpass@cluster0.abcde.mongodb.net/")
    monkeypatch.setenv("JWT_SECRET", "too-short")
    get_settings.cache_clear()
    try:
        with pytest.raises(RuntimeError, match="Refusing production startup"):
            with TestClient(app):
                pass
    finally:
        get_settings.cache_clear()


def test_health_and_production_database_error_masking(monkeypatch):
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv("MONGODB_URI", "mongodb+srv://realuser:realpass@cluster0.abcde.mongodb.net/")
    monkeypatch.setenv("JWT_SECRET", "0123456789abcdef0123456789abcdef")
    get_settings.cache_clear()
    try:
        monkeypatch.setattr(
            database,
            "get_mongo_client",
            lambda: (_ for _ in ()).throw(
                RuntimeError("mongodb+srv://realuser:realpass@cluster0.abcde.mongodb.net/")
            ),
        )
        ok, details = database.ping_database()
        assert ok is False
        assert details["connected"] is False
        assert details["error"] == "Database connectivity check failed."
        assert "realpass" not in str(details)
    finally:
        get_settings.cache_clear()
