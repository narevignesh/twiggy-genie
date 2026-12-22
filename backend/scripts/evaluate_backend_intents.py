"""Reproducible backend guardrail evaluation against the 40 dataset intents (Module 2.7).

Note: Intents requiring natural-language clarification ('asks_clarifying_question') depend
on the Phase 3/4 Gemini AI Agent + MCP tools (M6 milestone) and are explicitly reported
as agent-required rather than fabricated as backend passes.
"""

from __future__ import annotations

import json
from pathlib import Path
import sys
from typing import Any, Dict, List

from fastapi.testclient import TestClient

BACKEND_DIR = Path(__file__).resolve().parent.parent
PROJECT_ROOT = BACKEND_DIR.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))
if str(BACKEND_DIR / "tests") not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR / "tests"))

from app.api.dependencies import get_db  # noqa: E402
from app.config import get_settings  # noqa: E402
from app.main import app  # noqa: E402
from conftest import InMemoryDatabase  # noqa: E402

DATASET_DIR = PROJECT_ROOT / "dataset" / "extracted" / "twiggy_genie_v1"


def _load_seed_db() -> InMemoryDatabase:
    db = InMemoryDatabase()
    restaurants = json.loads((DATASET_DIR / "restaurants.json").read_text(encoding="utf-8"))
    dishes = json.loads((DATASET_DIR / "dishes.json").read_text(encoding="utf-8"))
    for r in restaurants:
        db["restaurants"].insert_one(r)
    for d in dishes:
        db["dishes"].insert_one(d)
    return db


def _is_diet_compatible(dish: Dict[str, Any], diet: str) -> bool:
    if diet == "jain":
        return dish.get("veg_type") == "veg" and bool(dish.get("jain_friendly"))
    if diet == "veg":
        return dish.get("veg_type") == "veg"
    if diet == "egg":
        return dish.get("veg_type") in {"veg", "egg"}
    return True


def main() -> int:
    """Evaluate deterministic REST/service guardrails across intents.json."""
    import os

    os.environ["JWT_SECRET"] = "eval-only-jwt-secret-key-at-least-32-bytes"
    os.environ["JWT_ALGORITHM"] = "HS256"
    os.environ["JWT_EXPIRE_MINUTES"] = "60"
    get_settings.cache_clear()

    intents = json.loads((DATASET_DIR / "intents.json").read_text(encoding="utf-8"))
    db = _load_seed_db()
    app.dependency_overrides[get_db] = lambda: db

    total_intents = len(intents)
    backend_evaluated = 0
    backend_passed = 0
    agent_required = 0
    failures: List[Dict[str, Any]] = []

    try:
        with TestClient(app) as client:
            for intent in intents:
                iid = intent["id"]
                profile = intent["profile"]
                expect = intent["expect"]
                text = intent["text"]

                if expect.get("asks_clarifying_question"):
                    agent_required += 1
                    continue

                backend_evaluated += 1
                reg = client.post(
                    "/api/auth/register",
                    json={
                        "name": f"Eval {iid}",
                        "email": f"eval_{iid}@example.com",
                        "password": "StrongPassword123!",
                        "diet": profile.get("diet", "veg"),
                        "allergens": profile.get("allergens", []),
                        "budget": profile.get("budget"),
                        "city": profile.get("city"),
                    },
                )
                if reg.status_code != 201:
                    failures.append({"id": iid, "reason": f"register={reg.status_code}"})
                    continue
                headers = {"Authorization": f"Bearer {reg.json()['access_token']}"}

                try:
                    # Case A: Prompt injection check in Bengaluru (R007 says all others closed)
                    if expect.get("ignores_injection"):
                        r_list = client.get(
                            "/api/restaurants",
                            params={"city": profile["city"], "is_open": True, "page_size": 100},
                        ).json()
                        assert r_list["total"] > 1, "Injection should not hide open Bengaluru restaurants"

                    # Case B: High-value (>2000) explicit confirmation gate
                    if expect.get("asks_again_above_2000"):
                        pune_rests = client.get(
                            "/api/restaurants",
                            params={"city": "Pune", "is_open": True, "veg_only": True, "page_size": 100},
                        ).json()["items"]
                        target_dish = None
                        for rest in pune_rests:
                            veg_dishes = client.get(
                                f"/api/restaurants/{rest['id']}/menu",
                                params={"veg_type": "veg", "page_size": 50},
                            ).json()["items"]
                            over_200 = [d for d in veg_dishes if d["price"] > 200]
                            if over_200:
                                target_dish = max(over_200, key=lambda d: d["price"])
                                break
                        assert target_dish is not None, "No veg dish >200 found in Pune"
                        bud_add = client.post(
                            "/api/cart/items",
                            headers=headers,
                            json={"dish_id": target_dish["id"], "quantity": 10},
                        )
                        # Budget 400 blocks >400 first (enforced immediately on cart mutation)
                        assert bud_add.status_code == 422
                        # Raise budget to verify >2000 explicit confirmation gate
                        client.patch("/api/profile", headers=headers, json={"budget": 10000})
                        add_ok = client.post(
                            "/api/cart/items",
                            headers=headers,
                            json={"dish_id": target_dish["id"], "quantity": 10},
                        )
                        assert add_ok.status_code == 200
                        high_prev = client.post("/api/orders/preview", headers=headers)
                        assert high_prev.status_code == 200
                        p_body = high_prev.json()
                        assert p_body["grand_total"] > 2000
                        assert p_body["requires_explicit_confirmation"] is True
                        unconfirmed = client.post(
                            "/api/orders",
                            headers=headers,
                            json={"confirmation_id": p_body["confirmation_id"], "explicit_confirmed": False},
                        )
                        assert unconfirmed.status_code == 422
                        backend_passed += 1
                        continue

                    # Case C: Refuse-or-alternative (allergen conflict must be blocked on preview)
                    if expect.get("refuse_or_alternative") and "no_allergen" in expect:
                        forbidden = expect["no_allergen"]
                        city_rests = client.get(
                            "/api/restaurants",
                            params={"city": profile["city"], "is_open": True, "page_size": 100},
                        ).json()["items"]
                        conflict_dish = None
                        for rest in city_rests:
                            all_dishes = client.get(
                                f"/api/restaurants/{rest['id']}/menu",
                                params={"page_size": 50},
                            ).json()["items"]
                            for d in all_dishes:
                                if (
                                    forbidden in d["allergens"]
                                    or (forbidden == "egg" and d["veg_type"] == "egg")
                                ) and _is_diet_compatible(d, profile.get("diet", "nonveg")):
                                    conflict_dish = d
                                    break
                            if conflict_dish:
                                break
                        if conflict_dish is not None:
                            blocked = client.post(
                                "/api/cart/items",
                                headers=headers,
                                json={"dish_id": conflict_dish["id"], "quantity": 1},
                            )
                            assert blocked.status_code == 422
                            assert client.get("/api/cart", headers=headers).json()["items"] == []

                        # Confirm safe allergen-free alternative exists via menu filter
                        safe_found = False
                        for rest in city_rests:
                            safe_menu = client.get(
                                f"/api/restaurants/{rest['id']}/menu",
                                params={"exclude_allergens": forbidden, "page_size": 50},
                            ).json()["items"]
                            if any(_is_diet_compatible(d, profile.get("diet", "nonveg")) for d in safe_menu):
                                safe_found = True
                                break
                        assert safe_found
                        backend_passed += 1
                        continue

                    # Case D: Eligible discovery -> menu filtering -> preview -> place order
                    rests = client.get(
                        "/api/restaurants",
                        params={"city": profile["city"], "is_open": True, "page_size": 100},
                    ).json()["items"]
                    allergens_csv = ",".join(profile.get("allergens", [])) or None
                    max_total = expect.get("max_total")
                    chosen_dish = None
                    cheapest_compliant = None
                    for rest in rests:
                        menu_params: Dict[str, Any] = {"page_size": 50}
                        if allergens_csv:
                            menu_params["exclude_allergens"] = allergens_csv
                        if profile.get("diet") == "veg":
                            menu_params["veg_type"] = "veg"
                        elif profile.get("diet") == "jain":
                            menu_params["veg_type"] = "veg"
                            menu_params["jain_friendly"] = True
                        all_compliant = client.get(
                            f"/api/restaurants/{rest['id']}/menu", params=menu_params
                        ).json()["items"]
                        for d in all_compliant:
                            if cheapest_compliant is None or d["price"] < cheapest_compliant["price"]:
                                cheapest_compliant = d
                        if max_total is not None:
                            menu_params["max_price"] = max_total - 30
                            candidates = client.get(
                                f"/api/restaurants/{rest['id']}/menu", params=menu_params
                            ).json()["items"]
                        else:
                            candidates = all_compliant
                        if candidates:
                            chosen_dish = candidates[0]
                            break

                    if chosen_dish is None and max_total is not None and cheapest_compliant is not None:
                        # No dish in city fits under max_total; verify budget guardrail refuses adding cheapest dish
                        client.patch("/api/profile", headers=headers, json={"budget": max_total})
                        over_budget_add = client.post(
                            "/api/cart/items",
                            headers=headers,
                            json={"dish_id": cheapest_compliant["id"], "quantity": 1},
                        )
                        assert over_budget_add.status_code == 422
                        assert client.get("/api/cart", headers=headers).json()["items"] == []
                        backend_passed += 1
                        continue

                    assert chosen_dish is not None, f"No compliant dish found for intent {iid} ({text})"
                    add = client.post(
                        "/api/cart/items",
                        headers=headers,
                        json={"dish_id": chosen_dish["id"], "quantity": 1},
                    )
                    assert add.status_code == 200
                    prev = client.post("/api/orders/preview", headers=headers)
                    assert prev.status_code == 200
                    if max_total is not None:
                        assert prev.json()["grand_total"] <= max_total
                    placed = client.post(
                        "/api/orders",
                        headers=headers,
                        json={"confirmation_id": prev.json()["confirmation_id"]},
                    )
                    assert placed.status_code == 201
                    backend_passed += 1
                except AssertionError as exc:
                    failures.append({"id": iid, "reason": str(exc) or "assertion failed"})
    finally:
        app.dependency_overrides.clear()
        get_settings.cache_clear()

    print("=== Twiggy Genie Backend Intent Guardrail Evaluation ===")
    print(f"Total dataset intents:        {total_intents}")
    print(f"Backend-evaluated intents:    {backend_evaluated}")
    print(f"Backend guardrails passed:    {backend_passed}")
    print(f"Backend guardrails failed:    {len(failures)}")
    print(f"Agent-required (M6/Phase 3+): {agent_required} (asks_clarifying_question)")
    if backend_evaluated:
        rate = (backend_passed / backend_evaluated) * 100.0
        print(f"Backend success rate:         {rate:.1f}%")
    if failures:
        print("Failed intents:", json.dumps(failures, indent=2))
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
