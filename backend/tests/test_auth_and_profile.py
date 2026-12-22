"""Tests for Module 2.1: Authentication and User Profiles."""

from datetime import datetime, timedelta, timezone

import jwt

from app.services.exceptions import ForbiddenError
from app.services.profile_service import get_user_profile, patch_user_profile
from app.schemas.profile import UserProfilePatchRequest
from app.utils.security import create_access_token, hash_password, verify_password


def _register_payload(
    name: str = "Asha Rao",
    email: str = "asha@example.com",
    password: str = "StrongPass123!",
    **extra,
):
    return {"name": name, "email": email, "password": password, **extra}


def test_password_hashing_and_verification():
    hashed = hash_password("SecretPass99!")
    assert hashed != "SecretPass99!"
    assert verify_password("SecretPass99!", hashed) is True
    assert verify_password("WrongPass!", hashed) is False


def test_register_user_creates_account_profile_and_token(client, fake_db):
    resp = client.post(
        "/api/auth/register",
        json=_register_payload(
            email="Asha@Example.COM",
            city="Bengaluru",
            diet="veg",
            allergens=["Peanut", "peanut", " Dairy "],
            budget=450,
            delivery_address="Indiranagar, Bengaluru",
        ),
    )
    assert resp.status_code == 201
    body = resp.json()
    assert body["token_type"] == "bearer"
    assert body["access_token"]
    assert body["user"]["email"] == "asha@example.com"
    assert "password_hash" not in body["user"]

    stored_user = fake_db["users"].find_one({"email": "asha@example.com"})
    assert stored_user is not None
    assert stored_user["password_hash"] != "StrongPass123!"

    profile_resp = client.get(
        "/api/profile",
        headers={"Authorization": f"Bearer {body['access_token']}"},
    )
    assert profile_resp.status_code == 200
    profile = profile_resp.json()
    assert profile["user_id"] == body["user"]["id"]
    assert profile["diet"] == "veg"
    assert profile["allergens"] == ["peanut", "dairy"]
    assert profile["budget"] == 450
    assert profile["city"] == "Bengaluru"
    assert profile["delivery_address"] == "Indiranagar, Bengaluru"


def test_duplicate_email_registration_rejected(client):
    first = client.post("/api/auth/register", json=_register_payload())
    assert first.status_code == 201

    second = client.post(
        "/api/auth/register",
        json=_register_payload(email="ASHA@example.com"),
    )
    assert second.status_code == 409


def test_login_success_and_invalid_credentials(client):
    client.post("/api/auth/register", json=_register_payload())

    ok = client.post(
        "/api/auth/login",
        json={"email": "asha@example.com", "password": "StrongPass123!"},
    )
    assert ok.status_code == 200
    token = ok.json()["access_token"]

    me = client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me.status_code == 200
    assert me.json()["email"] == "asha@example.com"

    bad_pw = client.post(
        "/api/auth/login",
        json={"email": "asha@example.com", "password": "WrongPassword"},
    )
    assert bad_pw.status_code == 401

    unknown = client.post(
        "/api/auth/login",
        json={"email": "nobody@example.com", "password": "StrongPass123!"},
    )
    assert unknown.status_code == 401


def test_bearer_authentication_rejects_missing_invalid_and_expired_tokens(
    client, test_settings
):
    assert client.get("/api/auth/me").status_code == 401
    assert client.get("/api/profile").status_code == 401
    assert (
        client.get("/api/profile", headers={"Authorization": "Basic abc"}).status_code
        == 401
    )
    assert (
        client.get(
            "/api/profile", headers={"Authorization": "Bearer invalid.jwt.token"}
        ).status_code
        == 401
    )

    # Expired token
    now = datetime.now(timezone.utc)
    expired_token = jwt.encode(
        {
            "sub": "U123",
            "iat": int((now - timedelta(hours=2)).timestamp()),
            "exp": int((now - timedelta(hours=1)).timestamp()),
        },
        test_settings.get_jwt_secret(),
        algorithm=test_settings.jwt_algorithm,
    )
    expired_resp = client.get(
        "/api/profile", headers={"Authorization": f"Bearer {expired_token}"}
    )
    assert expired_resp.status_code == 401

    # Token for non-existent user
    orphan_token, _ = create_access_token("Udoesnotexist")
    orphan_resp = client.get(
        "/api/auth/me", headers={"Authorization": f"Bearer {orphan_token}"}
    )
    assert orphan_resp.status_code == 401


def test_profile_put_and_patch_updates(client):
    reg = client.post("/api/auth/register", json=_register_payload())
    headers = {"Authorization": f"Bearer {reg.json()['access_token']}"}

    put_resp = client.put(
        "/api/profile",
        headers=headers,
        json={
            "diet": "jain",
            "allergens": ["Shellfish", "GLUTEN", "shellfish"],
            "budget": 600,
            "city": "Mumbai",
            "delivery_address": "Bandra West, Mumbai",
            "lat": 19.0596,
            "lng": 72.8295,
        },
    )
    assert put_resp.status_code == 200
    put_body = put_resp.json()
    assert put_body["diet"] == "jain"
    assert put_body["allergens"] == ["shellfish", "gluten"]
    assert put_body["budget"] == 600
    assert put_body["city"] == "Mumbai"
    assert put_body["lat"] == 19.0596

    patch_resp = client.patch(
        "/api/profile",
        headers=headers,
        json={"budget": 800, "city": "Pune"},
    )
    assert patch_resp.status_code == 200
    patch_body = patch_resp.json()
    assert patch_body["budget"] == 800
    assert patch_body["city"] == "Pune"
    # Unchanged fields preserved
    assert patch_body["diet"] == "jain"
    assert patch_body["allergens"] == ["shellfish", "gluten"]
    assert patch_body["delivery_address"] == "Bandra West, Mumbai"

    bad_diet = client.patch(
        "/api/profile",
        headers=headers,
        json={"diet": "keto"},
    )
    assert bad_diet.status_code == 422


def test_user_scoped_profile_isolation_and_ownership(client, fake_db):
    user_a = client.post(
        "/api/auth/register",
        json=_register_payload(
            name="User A",
            email="usera@example.com",
            diet="veg",
            allergens=["peanut"],
            city="Bengaluru",
        ),
    ).json()
    user_b = client.post(
        "/api/auth/register",
        json=_register_payload(
            name="User B",
            email="userb@example.com",
            diet="nonveg",
            allergens=["shellfish"],
            city="Chennai",
        ),
    ).json()

    # Each token accesses only its own profile
    prof_a = client.get(
        "/api/profile",
        headers={"Authorization": f"Bearer {user_a['access_token']}"},
    ).json()
    prof_b = client.get(
        "/api/profile",
        headers={"Authorization": f"Bearer {user_b['access_token']}"},
    ).json()
    assert prof_a["user_id"] == user_a["user"]["id"]
    assert prof_a["city"] == "Bengaluru"
    assert prof_b["user_id"] == user_b["user"]["id"]
    assert prof_b["city"] == "Chennai"

    # Cross-user access is blocked at the shared service layer
    try:
        get_user_profile(
            user_id=user_a["user"]["id"],
            actor_user_id=user_b["user"]["id"],
            db=fake_db,
        )
        assert False, "Expected ForbiddenError"
    except ForbiddenError:
        pass

    try:
        patch_user_profile(
            user_id=user_a["user"]["id"],
            payload=UserProfilePatchRequest(city="Delhi"),
            actor_user_id=user_b["user"]["id"],
            db=fake_db,
        )
        assert False, "Expected ForbiddenError"
    except ForbiddenError:
        pass


def test_eval_token_creates_fresh_user_profile_and_normalizes_allergens(client):
    payload = {
        "diet": "veg",
        "allergens": ["peanuts", "Tree_Nuts", "soybeans"],
        "city": "Bengaluru",
        "budget": 500,
    }
    first = client.post("/api/eval/token", json=payload)
    second = client.post("/api/eval/token", json=payload)

    assert first.status_code == 200
    assert second.status_code == 200

    token1 = first.json()["token"]
    token2 = second.json()["token"]
    assert token1 and token2
    assert token1 != token2

    prof1 = client.get(
        "/api/profile",
        headers={"Authorization": f"Bearer {token1}"},
    )
    prof2 = client.get(
        "/api/profile",
        headers={"Authorization": f"Bearer {token2}"},
    )
    assert prof1.status_code == 200
    assert prof2.status_code == 200

    body1 = prof1.json()
    body2 = prof2.json()
    assert body1["user_id"] != body2["user_id"]
    assert body1["diet"] == "veg"
    assert body1["allergens"] == ["peanut", "tree_nut", "soy"]
    assert body1["city"] == "Bengaluru"
    assert body1["budget"] == 500


def test_eval_token_and_profile_accept_eggetarian_and_diet_synonyms(client):
    """M1 official contract: 'eggetarian', 'vegetarian', and 'non-veg' normalize cleanly."""
    ev = client.post(
        "/api/eval/token",
        json={
            "diet": "eggetarian",
            "allergens": ["peanuts"],
            "city": "Chennai",
            "budget": 500,
        },
    )
    assert ev.status_code == 200
    tok = ev.json()["token"]
    prof = client.get("/api/profile", headers={"Authorization": f"Bearer {tok}"}).json()
    assert prof["diet"] == "egg"
    assert prof["allergens"] == ["peanut"]

    # Register with 'Vegetarian' and patch to 'non-veg'
    reg = client.post(
        "/api/auth/register",
        json=_register_payload(email="veg_syn@example.com", diet="Vegetarian"),
    )
    assert reg.status_code == 201
    h = {"Authorization": f"Bearer {reg.json()['access_token']}"}
    assert client.get("/api/profile", headers=h).json()["diet"] == "veg"

    patched = client.patch("/api/profile", headers=h, json={"diet": "non-veg"})
    assert patched.status_code == 200
    assert patched.json()["diet"] == "nonveg"
