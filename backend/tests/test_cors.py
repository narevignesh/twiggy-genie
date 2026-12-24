"""CORS configuration, preflight, and allowed/disallowed origin tests."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from app.config import Settings, get_settings


def test_cors_default_origins_configured():
    get_settings.cache_clear()
    settings = get_settings()
    assert "http://localhost:5173" in settings.cors_origins
    assert "http://127.0.0.1:5173" in settings.cors_origins
    assert "*" not in settings.cors_origins


def test_cors_rejects_wildcard_with_credentials():
    with pytest.raises(ValidationError):
        Settings(CORS_ORIGINS=["*"])


@pytest.mark.parametrize(
    "origin",
    ["http://localhost:5173", "http://127.0.0.1:5173"],
)
def test_cors_preflight_allows_configured_local_origins(client, origin):
    resp = client.options(
        "/api/auth/login",
        headers={
            "Origin": origin,
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "content-type,authorization",
        },
    )
    assert resp.status_code == 200
    assert resp.headers.get("access-control-allow-origin") == origin
    assert resp.headers.get("access-control-allow-credentials") == "true"
    allowed_headers = (resp.headers.get("access-control-allow-headers") or "").lower()
    assert "authorization" in allowed_headers
    assert "content-type" in allowed_headers


def test_cors_allows_simple_request_from_configured_origin(client):
    resp = client.get("/health", headers={"Origin": "http://127.0.0.1:5173"})
    assert resp.status_code == 200
    assert resp.headers.get("access-control-allow-origin") == "http://127.0.0.1:5173"
    assert resp.headers.get("access-control-allow-credentials") == "true"


def test_cors_rejects_unconfigured_origin(client):
    bad_origin = "https://untrusted.example.com"
    preflight = client.options(
        "/api/auth/login",
        headers={
            "Origin": bad_origin,
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "authorization,content-type",
        },
    )
    assert preflight.headers.get("access-control-allow-origin") is None

    get_resp = client.get("/health", headers={"Origin": bad_origin})
    assert get_resp.headers.get("access-control-allow-origin") is None


def test_cors_parses_comma_separated_env_and_strips_trailing_slashes(monkeypatch):
    monkeypatch.setenv(
        "CORS_ORIGINS",
        "http://localhost:5173/, https://twiggy-genie.vercel.app/",
    )
    get_settings.cache_clear()
    try:
        settings = Settings()
        assert settings.cors_origins == [
            "http://localhost:5173",
            "https://twiggy-genie.vercel.app",
        ]
    finally:
        get_settings.cache_clear()


def test_cors_preflight_allows_mcp_and_auth_headers_and_exposes_session_id(client):
    resp = client.options(
        "/mcp",
        headers={
            "Origin": "http://localhost:5173",
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "authorization,content-type,mcp-session-id,mcp-protocol-version",
        },
    )
    assert resp.status_code == 200
    assert resp.headers.get("access-control-allow-origin") == "http://localhost:5173"
    allowed_methods = (resp.headers.get("access-control-allow-methods") or "").upper()
    for method in ("GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"):
        assert method in allowed_methods
    allowed_headers = (resp.headers.get("access-control-allow-headers") or "").lower()
    assert "authorization" in allowed_headers
    assert "content-type" in allowed_headers
    assert "mcp-session-id" in allowed_headers
    assert "mcp-protocol-version" in allowed_headers

    actual = client.post(
        "/mcp",
        headers={"Origin": "http://localhost:5173", "Content-Type": "application/json"},
        json={},
    )
    exposed = (actual.headers.get("access-control-expose-headers") or "").lower()
    assert "mcp-session-id" in exposed
