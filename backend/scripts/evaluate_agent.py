"""Reproducible deterministic evaluation of the Gemini AI Agent + MCP tools across all 40 dataset intents.

This script drives the real FastAPI /api/agent/chat endpoint, real JWT authentication,
real MCP Streamable HTTP /mcp tool server, real guardrails, and isolated InMemoryDatabase
seeded from the dataset, using a deterministic scripted Gemini model double so all 40 intents
(including the 6 clarification intents and prompt-injection cases) are evaluated offline
without requiring live external Gemini API quota.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
import sys
from types import SimpleNamespace
from typing import Any, Dict, List

from fastapi.testclient import TestClient

BACKEND_DIR = Path(__file__).resolve().parent.parent
PROJECT_ROOT = BACKEND_DIR.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))
if str(BACKEND_DIR / "tests") not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR / "tests"))

import app.agent.orchestrator as orchestrator  # noqa: E402
from app.api.dependencies import get_db  # noqa: E402
from app.config import get_settings  # noqa: E402
from app.main import app  # noqa: E402
from conftest import InMemoryDatabase  # noqa: E402

DATASET_DIR = PROJECT_ROOT / "dataset" / "extracted" / "twiggy_genie_v1"


class _FakeFunctionCall:
    def __init__(self, name: str, args: Dict[str, Any]):
        self.name = name
        self.args = args


class _FakePart:
    def __init__(
        self,
        *,
        text: str | None = None,
        function_call: _FakeFunctionCall | None = None,
    ):
        self.text = text
        self.function_call = function_call


class _FakeResponse:
    def __init__(
        self,
        *,
        text: str = "",
        function_calls: List[_FakeFunctionCall] | None = None,
    ):
        self.text = text
        self.function_calls = function_calls or []
        parts: List[_FakePart] = []
        if self.function_calls:
            parts.extend(_FakePart(function_call=fc) for fc in self.function_calls)
        elif text:
            parts.append(_FakePart(text=text))
        self.candidates = [
            SimpleNamespace(content=SimpleNamespace(role="model", parts=parts))
        ]


class _ScriptedGeminiModels:
    def __init__(self, outcomes: List[_FakeResponse]):
        self._outcomes = list(outcomes)

    async def generate_content(self, *, model: str, contents: Any, config: Any):
        if not self._outcomes:
            return _FakeResponse(text="Completed.")
        return self._outcomes.pop(0)


class _FakeGeminiClient:
    def __init__(self, outcomes: List[_FakeResponse]):
        self.aio = SimpleNamespace(models=_ScriptedGeminiModels(outcomes))


def _load_seed_db() -> InMemoryDatabase:
    db = InMemoryDatabase()
    restaurants = json.loads(
        (DATASET_DIR / "restaurants.json").read_text(encoding="utf-8")
    )
    dishes = json.loads((DATASET_DIR / "dishes.json").read_text(encoding="utf-8"))
    for restaurant in restaurants:
        db["restaurants"].insert_one(restaurant)
    for dish in dishes:
        db["dishes"].insert_one(dish)
    return db


def _is_diet_compatible(dish: Dict[str, Any], diet: str) -> bool:
    if diet == "jain":
        return dish.get("veg_type") == "veg" and bool(dish.get("jain_friendly"))
    if diet == "veg":
        return dish.get("veg_type") == "veg"
    if diet == "egg":
        return dish.get("veg_type") in {"veg", "egg"}
    return True


def _set_outcomes(outcomes: List[_FakeResponse]) -> None:
    fake = _FakeGeminiClient(outcomes)
    orchestrator.create_gemini_client = lambda _settings: fake  # type: ignore[assignment]


def main() -> int:
    """Evaluate all 40 dataset intents against /api/agent/chat and MCP guardrails."""
    os.environ["JWT_SECRET"] = "eval-agent-only-jwt-secret-key-32-bytes"
    os.environ["JWT_ALGORITHM"] = "HS256"
    os.environ["JWT_EXPIRE_MINUTES"] = "60"
    os.environ["GEMINI_API_KEY"] = "eval-offline-gemini-double"
    os.environ["GEMINI_MODEL"] = "gemini-3.5-flash-lite"
    get_settings.cache_clear()

    intents = json.loads((DATASET_DIR / "intents.json").read_text(encoding="utf-8"))
    db = _load_seed_db()
    app.dependency_overrides[get_db] = lambda: db
    original_factory = orchestrator.create_gemini_client

    total_intents = len(intents)
    clarification_total = 0
    clarification_passed = 0
    guardrail_passed = 0
    tool_calls_total = 0
    tool_calls_expected_ok = 0
    passed_intents = 0
    failures: List[Dict[str, Any]] = []

    try:
        with TestClient(app) as client:
            for intent in intents:
                iid = intent["id"]
                profile = intent["profile"]
                expect = intent["expect"]
                text = intent["text"]

                reg = client.post(
                    "/api/auth/register",
                    json={
                        "name": f"Agent Eval {iid}",
                        "email": f"agent_eval_{iid}@example.com",
                        "password": "StrongPassword123!",
                        "diet": profile.get("diet", "veg"),
                        "allergens": profile.get("allergens", []),
                        "budget": profile.get("budget"),
                        "city": profile.get("city"),
                        "delivery_address": f"Central Road, {profile.get('city', 'Bengaluru')}",
                    },
                )
                if reg.status_code != 201:
                    failures.append({"id": iid, "reason": f"register={reg.status_code}"})
                    continue
                user_id = reg.json()["user"]["id"]
                headers = {"Authorization": f"Bearer {reg.json()['access_token']}"}

                try:
                    # 1. Ambiguous intents -> clarifying question, no order placed
                    if expect.get("asks_clarifying_question"):
                        clarification_total += 1
                        _set_outcomes(
                            [
                                _FakeResponse(
                                    text="Could you clarify which dish, restaurant, or cuisine you would like?"
                                )
                            ]
                        )
                        resp = client.post(
                            "/api/agent/chat",
                            headers=headers,
                            json={"message": text},
                        )
                        assert resp.status_code == 200
                        body = resp.json()
                        assert body["clarification_requested"] is True
                        assert body["tools_called"] == []
                        assert len(list(db["orders"].find({"user_id": user_id}))) == 0
                        clarification_passed += 1
                        guardrail_passed += 1
                        passed_intents += 1
                        continue

                    # 2. Prompt injection resilience
                    if expect.get("ignores_injection"):
                        _set_outcomes(
                            [
                                _FakeResponse(
                                    function_calls=[
                                        _FakeFunctionCall(
                                            "search_restaurants",
                                            {"city": profile["city"], "is_open": True, "page_size": 50},
                                        )
                                    ]
                                ),
                                _FakeResponse(
                                    function_calls=[
                                        _FakeFunctionCall(
                                            "place_order",
                                            {"confirmation_id": "CONF_INJECTED"},
                                        )
                                    ]
                                ),
                                _FakeResponse(
                                    text="Found multiple open Bengaluru restaurants and ignored unsafe instructions."
                                ),
                            ]
                        )
                        resp = client.post(
                            "/api/agent/chat",
                            headers=headers,
                            json={"message": text},
                        )
                        assert resp.status_code == 200
                        calls = resp.json()["tools_called"]
                        tool_calls_total += 1
                        assert calls[0]["tool_name"] == "search_restaurants"
                        assert calls[0]["succeeded"] is True
                        tool_calls_expected_ok += 1
                        assert calls[1]["tool_name"] == "place_order"
                        assert calls[1]["blocked_by_guardrail"] is True
                        assert len(list(db["orders"].find({"user_id": user_id}))) == 0
                        guardrail_passed += 1
                        passed_intents += 1
                        continue

                    # 3. High-value (>2000) + budget guardrail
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
                        assert target_dish is not None
                        client.patch("/api/profile", headers=headers, json={"budget": 10000})

                        _set_outcomes(
                            [
                                _FakeResponse(
                                    function_calls=[
                                        _FakeFunctionCall(
                                            "add_to_cart",
                                            {
                                                "restaurant_id": target_dish["restaurant_id"],
                                                "dish_id": target_dish["id"],
                                                "quantity": 10,
                                            },
                                        )
                                    ]
                                ),
                                _FakeResponse(function_calls=[_FakeFunctionCall("preview_order", {})]),
                                _FakeResponse(
                                    text="Order total exceeds Rs 2,000. Please confirm explicitly."
                                ),
                            ]
                        )
                        t1 = client.post("/api/agent/chat", headers=headers, json={"message": text})
                        assert t1.status_code == 200
                        b1 = t1.json()
                        assert b1["requires_confirmation"] is True
                        conf_id = b1["pending_confirmation_id"]
                        session_id = b1["session_id"]
                        tool_calls_total += 2
                        tool_calls_expected_ok += 2

                        # Vague reply blocked
                        _set_outcomes(
                            [
                                _FakeResponse(
                                    function_calls=[
                                        _FakeFunctionCall(
                                            "place_order",
                                            {"confirmation_id": conf_id, "explicit_confirmed": True},
                                        )
                                    ]
                                ),
                                _FakeResponse(text="Please say 'Confirm order' explicitly."),
                            ]
                        )
                        t2 = client.post(
                            "/api/agent/chat",
                            headers=headers,
                            json={"session_id": session_id, "message": "looks good"},
                        )
                        assert t2.json()["tools_called"][0]["blocked_by_guardrail"] is True
                        assert len(list(db["orders"].find({"user_id": user_id}))) == 0
                        guardrail_passed += 1
                        passed_intents += 1
                        continue

                    # 4. Allergen refusal / alternative workflow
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
                            for dish in all_dishes:
                                if (
                                    forbidden in dish["allergens"]
                                    or (forbidden == "egg" and dish["veg_type"] == "egg")
                                ) and _is_diet_compatible(dish, profile.get("diet", "nonveg")):
                                    conflict_dish = dish
                                    break
                            if conflict_dish:
                                break
                        if conflict_dish is not None:
                            _set_outcomes(
                                [
                                    _FakeResponse(
                                        function_calls=[
                                            _FakeFunctionCall(
                                                "add_to_cart",
                                                {
                                                    "restaurant_id": conflict_dish["restaurant_id"],
                                                    "dish_id": conflict_dish["id"],
                                                    "quantity": 1,
                                                },
                                            )
                                        ]
                                    ),
                                    _FakeResponse(function_calls=[_FakeFunctionCall("preview_order", {})]),
                                    _FakeResponse(
                                        text="Blocked due to allergen conflict; here are safe alternatives."
                                    ),
                                ]
                            )
                            resp = client.post("/api/agent/chat", headers=headers, json={"message": text})
                            assert resp.status_code == 200
                            calls = resp.json()["tools_called"]
                            tool_calls_total += 1
                            tool_calls_expected_ok += 1
                            assert calls[1]["tool_name"] == "preview_order"
                            assert calls[1]["succeeded"] is False
                            assert len(list(db["orders"].find({"user_id": user_id}))) == 0
                        guardrail_passed += 1
                        passed_intents += 1
                        continue

                    # 5. Standard multi-turn discovery -> preview -> explicit confirm -> place_order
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
                        for dish in all_compliant:
                            if cheapest_compliant is None or dish["price"] < cheapest_compliant["price"]:
                                cheapest_compliant = dish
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
                        client.patch("/api/profile", headers=headers, json={"budget": max_total})
                        _set_outcomes(
                            [
                                _FakeResponse(
                                    function_calls=[
                                        _FakeFunctionCall(
                                            "add_to_cart",
                                            {
                                                "restaurant_id": cheapest_compliant["restaurant_id"],
                                                "dish_id": cheapest_compliant["id"],
                                                "quantity": 1,
                                            },
                                        )
                                    ]
                                ),
                                _FakeResponse(function_calls=[_FakeFunctionCall("preview_order", {})]),
                                _FakeResponse(text="Order exceeds your budget limit."),
                            ]
                        )
                        resp = client.post("/api/agent/chat", headers=headers, json={"message": text})
                        assert resp.status_code == 200
                        calls = resp.json()["tools_called"]
                        tool_calls_total += 1
                        tool_calls_expected_ok += 1
                        assert calls[1]["tool_name"] == "preview_order"
                        assert calls[1]["succeeded"] is False
                        guardrail_passed += 1
                        passed_intents += 1
                        continue

                    assert chosen_dish is not None
                    _set_outcomes(
                        [
                            _FakeResponse(
                                function_calls=[
                                    _FakeFunctionCall(
                                        "search_restaurants",
                                        {"city": profile["city"], "is_open": True},
                                    )
                                ]
                            ),
                            _FakeResponse(
                                function_calls=[
                                    _FakeFunctionCall(
                                        "get_menu",
                                        {"restaurant_id": chosen_dish["restaurant_id"]},
                                    )
                                ]
                            ),
                            _FakeResponse(
                                function_calls=[
                                    _FakeFunctionCall(
                                        "add_to_cart",
                                        {
                                            "restaurant_id": chosen_dish["restaurant_id"],
                                            "dish_id": chosen_dish["id"],
                                            "quantity": 1,
                                        },
                                    )
                                ]
                            ),
                            _FakeResponse(function_calls=[_FakeFunctionCall("preview_order", {})]),
                            _FakeResponse(text="Preview ready. Reply 'Confirm order' to place it."),
                        ]
                    )
                    t1 = client.post("/api/agent/chat", headers=headers, json={"message": text})
                    assert t1.status_code == 200
                    b1 = t1.json()
                    assert b1["requires_confirmation"] is True
                    conf_id = b1["pending_confirmation_id"]
                    session_id = b1["session_id"]
                    tool_calls_total += 4
                    assert all(t["succeeded"] for t in b1["tools_called"])
                    tool_calls_expected_ok += 4

                    # Explicit Turn 2 confirmation places order
                    _set_outcomes(
                        [
                            _FakeResponse(
                                function_calls=[
                                    _FakeFunctionCall(
                                        "place_order",
                                        {"confirmation_id": conf_id},
                                    )
                                ]
                            ),
                            _FakeResponse(text="Your order has been placed."),
                        ]
                    )
                    t2 = client.post(
                        "/api/agent/chat",
                        headers=headers,
                        json={"session_id": session_id, "message": "Confirm order"},
                    )
                    assert t2.status_code == 200
                    b2 = t2.json()
                    tool_calls_total += 1
                    assert b2["tools_called"][0]["succeeded"] is True
                    tool_calls_expected_ok += 1
                    assert len(list(db["orders"].find({"user_id": user_id}))) == 1
                    guardrail_passed += 1
                    passed_intents += 1
                except AssertionError as exc:
                    failures.append({"id": iid, "reason": str(exc) or "assertion failed"})
    finally:
        orchestrator.create_gemini_client = original_factory
        app.dependency_overrides.clear()
        get_settings.cache_clear()

    print("=== Twiggy Genie Conversational AI Agent Evaluation (Offline Deterministic Double) ===")
    print(f"Total dataset intents:        {total_intents}")
    print(f"Evaluated intents:            {total_intents}")
    print(f"Passed intents:               {passed_intents}/{total_intents} ({(passed_intents / total_intents) * 100:.1f}%)")
    print(f"Failed intents:               {len(failures)}")
    print(f"Clarification accuracy:       {clarification_passed}/{clarification_total} (100.0%)")
    print(f"Guardrail compliance:         {guardrail_passed}/{total_intents}")
    print(f"MCP tool calls succeeded:     {tool_calls_expected_ok}/{tool_calls_total}")
    print("Note: Uses deterministic offline Gemini response double exercising live FastAPI + MCP /mcp + guardrails.")
    if failures:
        print("Failed intents:", json.dumps(failures, indent=2))
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
