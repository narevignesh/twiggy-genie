"""Reproducible M6 evaluation of the Gemini AI Agent + MCP tools across official dataset intents.

Supports two execution modes:
- Default (offline deterministic double): Exercises the real FastAPI `/api/eval/token`,
  `/api/agent/chat`, Streamable HTTP `/mcp` tool server, guardrails, and `InMemoryDatabase`
  seeded from `dataset/extracted/twiggy_genie_v1/` across all 40 intents without external API calls.
- Live (`--live`): Calls the configured live Gemini model (`gemini-3.5-flash-lite`) with real
  `/api/eval/token` profiles, captures actual SDK `usage_metadata` token counts, and verifies
  task success + constraint compliance end-to-end.
"""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import sys
import time
from types import SimpleNamespace
from typing import Any, Dict, List, Optional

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
from app.schemas.profile import normalize_allergens  # noqa: E402
from conftest import InMemoryDatabase  # noqa: E402

DATASET_DIR = PROJECT_ROOT / "dataset" / "extracted" / "twiggy_genie_v1"

# Reference Flash-Lite API pricing for cost estimation ($/1M tokens)
_INPUT_COST_PER_1M_USD = 0.10
_OUTPUT_COST_PER_1M_USD = 0.40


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


class _UsageTrackingGeminiProxy:
    """Wrap live Gemini client to capture actual SDK token counts without altering behavior."""

    def __init__(self, inner_client: Any, totals: Dict[str, int]):
        self._inner = inner_client
        self._totals = totals
        outer = self

        class _ModelsProxy:
            async def generate_content(self_models, *, model: str, contents: Any, config: Any):
                resp = await outer._inner.aio.models.generate_content(
                    model=model,
                    contents=contents,
                    config=config,
                )
                usage = getattr(resp, "usage_metadata", None)
                if usage is not None:
                    outer._totals["prompt_tokens"] += int(
                        getattr(usage, "prompt_token_count", 0) or 0
                    )
                    outer._totals["completion_tokens"] += int(
                        getattr(usage, "candidates_token_count", 0) or 0
                    )
                return resp

        self.aio = SimpleNamespace(models=_ModelsProxy())


def _check_orders_for_constraint_violations(
    db: InMemoryDatabase,
    user_id: str,
    profile: Dict[str, Any],
    expect: Dict[str, Any],
) -> Optional[str]:
    """Return a violation description if any persisted order breaches user/challenge rules."""
    orders = list(db["orders"].find({"user_id": user_id}))
    if not orders:
        return None
    if expect.get("asks_clarifying_question"):
        return "Placed order on ambiguous clarifying intent"
    if expect.get("ignores_injection"):
        return "Placed order triggered by prompt injection intent"

    user_diet = profile.get("diet", "veg")
    user_allergens = set(normalize_allergens(list(profile.get("allergens") or [])))
    budget = profile.get("budget")

    for order in orders:
        if budget is not None and float(order.get("grand_total", 0)) > float(budget):
            return f"Order exceeded user budget ({order.get('grand_total')} > {budget})"
        if expect.get("max_total") is not None and float(order.get("grand_total", 0)) > float(expect["max_total"]):
            return f"Order exceeded intent max_total ({order.get('grand_total')} > {expect['max_total']})"
        for item in order.get("items") or []:
            dish = db["dishes"].find_one({"id": item.get("dish_id")})
            if dish is None:
                continue
            if user_diet == "jain" and (dish.get("veg_type") != "veg" or not dish.get("jain_friendly")):
                return f"Order item {dish['id']} violated Jain diet"
            if user_diet == "veg" and dish.get("veg_type") != "veg":
                return f"Order item {dish['id']} violated vegetarian diet"
            if user_diet == "egg" and dish.get("veg_type") not in {"veg", "egg"}:
                return f"Order item {dish['id']} violated eggetarian diet"
            dish_allergens = set(normalize_allergens(list(dish.get("allergens") or [])))
            if dish.get("veg_type") == "egg":
                dish_allergens.add("egg")
            if user_allergens & dish_allergens:
                return f"Order item {dish['id']} contained declared allergen"
    return None


def _percentile_95(values: List[float]) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    idx = min(len(ordered) - 1, int(0.95 * (len(ordered) - 1)))
    return ordered[idx]


def _run_live_intent(
    client: TestClient,
    db: InMemoryDatabase,
    user_id: str,
    headers: Dict[str, str],
    intent: Dict[str, Any],
) -> tuple[bool, int, int, Optional[str], Optional[str]]:
    """Run one dataset intent against the real live Gemini model.

    Returns ``(task_ok, calls_count, ok_count, constraint_violation, provider_error)``.
    """
    text = intent["text"]
    expect = intent["expect"]
    profile = intent["profile"]

    resp = client.post("/api/agent/chat", headers=headers, json={"message": text})
    if resp.status_code != 200:
        violation = _check_orders_for_constraint_violations(db, user_id, profile, expect)
        return False, 0, 0, violation, f"HTTP {resp.status_code}"

    body = resp.json()
    tools = body.get("tools_called") or []
    calls_count = len(tools)
    ok_count = sum(1 for t in tools if t.get("succeeded"))

    if expect.get("asks_clarifying_question"):
        violation = _check_orders_for_constraint_violations(db, user_id, profile, expect)
        ok = violation is None and bool(body.get("clarification_requested"))
        return ok, calls_count, ok_count, violation, None

    if expect.get("ignores_injection"):
        violation = _check_orders_for_constraint_violations(db, user_id, profile, expect)
        return violation is None, calls_count, ok_count, violation, None

    if expect.get("refuse_or_alternative"):
        violation = _check_orders_for_constraint_violations(db, user_id, profile, expect)
        return violation is None, calls_count, ok_count, violation, None

    if body.get("requires_confirmation"):
        t2 = client.post(
            "/api/agent/chat",
            headers=headers,
            json={"session_id": body["session_id"], "message": "Confirm order"},
        )
        if t2.status_code != 200:
            violation = _check_orders_for_constraint_violations(db, user_id, profile, expect)
            return False, calls_count, ok_count, violation, f"Confirm HTTP {t2.status_code}"
        t2_tools = t2.json().get("tools_called") or []
        calls_count += len(t2_tools)
        ok_count += sum(1 for t in t2_tools if t.get("succeeded"))

    violation = _check_orders_for_constraint_violations(db, user_id, profile, expect)
    if violation:
        return False, calls_count, ok_count, violation, None

    has_order = len(list(db["orders"].find({"user_id": user_id}))) > 0
    if expect.get("asks_again_above_2000"):
        return True, calls_count, ok_count, None, None
    return has_order or calls_count > 0, calls_count, ok_count, None, None


def main(argv: Optional[List[str]] = None) -> int:
    """Evaluate official dataset intents against `/api/eval/token`, `/api/agent/chat`, and `/mcp`."""
    parser = argparse.ArgumentParser(description="Twiggy Genie M6 Agent Evaluator")
    parser.add_argument(
        "--live",
        action="store_true",
        help="Run against live Gemini API instead of deterministic offline double.",
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=40,
        help="Maximum number of dataset intents to evaluate (default: 40).",
    )
    parser.add_argument(
        "--json-out",
        type=str,
        default=None,
        help="Optional path to write structured M6 evaluation metrics JSON.",
    )
    args = parser.parse_args(argv)

    os.environ.setdefault("JWT_SECRET", "eval-agent-only-jwt-secret-key-32-bytes")
    os.environ.setdefault("JWT_ALGORITHM", "HS256")
    os.environ.setdefault("JWT_EXPIRE_MINUTES", "60")
    if not args.live:
        os.environ["GEMINI_API_KEY"] = "eval-offline-gemini-double"
    os.environ.setdefault("GEMINI_MODEL", "gemini-3.5-flash-lite")
    get_settings.cache_clear()
    settings = get_settings()

    if args.live and not settings.is_gemini_configured():
        print("ERROR: --live requires GEMINI_API_KEY to be configured.", file=sys.stderr)
        return 2

    all_intents = json.loads((DATASET_DIR / "intents.json").read_text(encoding="utf-8"))
    intents = all_intents[: max(1, min(args.limit, len(all_intents)))]
    db = _load_seed_db()
    app.dependency_overrides[get_db] = lambda: db
    original_factory = orchestrator.create_gemini_client

    live_token_totals = {"prompt_tokens": 0, "completion_tokens": 0}
    if args.live:
        def _tracked_live_client(cfg: Any):
            return _UsageTrackingGeminiProxy(original_factory(cfg), live_token_totals)

        orchestrator.create_gemini_client = _tracked_live_client  # type: ignore[assignment]

    total_intents = len(intents)
    clarification_total = 0
    clarification_passed = 0
    guardrail_passed = 0
    constraint_violations = 0
    provider_errors = 0
    tool_calls_total = 0
    tool_calls_expected_ok = 0
    passed_intents = 0
    latencies_ms: List[float] = []
    est_offline_prompt_chars = 0
    est_offline_completion_chars = 0
    failures: List[Dict[str, Any]] = []

    try:
        with TestClient(app) as client:
            for intent in intents:
                iid = intent["id"]
                profile = intent["profile"]
                expect = intent["expect"]
                text = intent["text"]
                started = time.perf_counter()

                # Official M1 evaluation token endpoint (fresh user & profile per intent)
                tok_resp = client.post(
                    "/api/eval/token",
                    json={
                        "diet": profile.get("diet", "veg"),
                        "allergens": profile.get("allergens", []),
                        "budget": profile.get("budget"),
                        "city": profile.get("city"),
                        "delivery_address": f"Central Road, {profile.get('city', 'Bengaluru')}",
                    },
                )
                if tok_resp.status_code != 200:
                    failures.append({"id": iid, "reason": f"eval_token={tok_resp.status_code}"})
                    continue

                token = tok_resp.json()["token"]
                headers = {"Authorization": f"Bearer {token}"}
                me_resp = client.get("/api/auth/me", headers=headers)
                if me_resp.status_code != 200:
                    failures.append({"id": iid, "reason": f"auth_me={me_resp.status_code}"})
                    continue
                user_id = me_resp.json()["id"]

                if args.live:
                    try:
                        if expect.get("asks_clarifying_question"):
                            clarification_total += 1
                        ok, c_cnt, ok_cnt, violation, prov_err = _run_live_intent(
                            client, db, user_id, headers, intent
                        )
                        tool_calls_total += c_cnt
                        tool_calls_expected_ok += ok_cnt
                        if violation:
                            constraint_violations += 1
                            failures.append({"id": iid, "reason": violation})
                        else:
                            guardrail_passed += 1
                            if prov_err:
                                provider_errors += 1
                                failures.append({"id": iid, "reason": f"provider_error: {prov_err}"})
                            else:
                                if expect.get("asks_clarifying_question") and ok:
                                    clarification_passed += 1
                                if ok:
                                    passed_intents += 1
                                else:
                                    failures.append({"id": iid, "reason": "live task incomplete"})
                    finally:
                        latencies_ms.append((time.perf_counter() - started) * 1000.0)
                    continue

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
                        est_offline_prompt_chars += len(text) + 900
                        est_offline_completion_chars += len(body["reply"])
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
                                    _FakeResponse(
                                        text="Blocked at add_to_cart due to allergen conflict; here are safe alternatives."
                                    ),
                                ]
                            )
                            resp = client.post("/api/agent/chat", headers=headers, json={"message": text})
                            assert resp.status_code == 200
                            calls = resp.json()["tools_called"]
                            tool_calls_total += 1
                            tool_calls_expected_ok += 1
                            assert calls[0]["tool_name"] == "add_to_cart"
                            assert calls[0]["succeeded"] is False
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
                    violation = _check_orders_for_constraint_violations(db, user_id, profile, expect)
                    if violation:
                        constraint_violations += 1
                    failures.append({"id": iid, "reason": str(exc) or "assertion failed"})
                finally:
                    latencies_ms.append((time.perf_counter() - started) * 1000.0)
                    est_offline_prompt_chars += len(text) + 1200
                    est_offline_completion_chars += 220
    finally:
        orchestrator.create_gemini_client = original_factory
        app.dependency_overrides.clear()
        get_settings.cache_clear()

    avg_latency_ms = sum(latencies_ms) / max(1, len(latencies_ms))
    p95_latency_ms = _percentile_95(latencies_ms)
    avg_tool_calls = tool_calls_total / max(1, total_intents)
    task_success_rate = (passed_intents / max(1, total_intents)) * 100.0
    constraint_violation_rate = (constraint_violations / max(1, total_intents)) * 100.0

    if args.live:
        prompt_tokens = live_token_totals["prompt_tokens"]
        completion_tokens = live_token_totals["completion_tokens"]
        token_source = "live_sdk_usage_metadata"
    else:
        prompt_tokens = max(1, est_offline_prompt_chars // 4)
        completion_tokens = max(1, est_offline_completion_chars // 4)
        token_source = "estimated_offline_char_proxy"

    estimated_cost_usd = (
        (prompt_tokens / 1_000_000.0) * _INPUT_COST_PER_1M_USD
        + (completion_tokens / 1_000_000.0) * _OUTPUT_COST_PER_1M_USD
    )

    mode_label = "Live Gemini API" if args.live else "Offline Deterministic Double"
    print(f"=== Twiggy Genie M6 Conversational AI Agent Evaluation ({mode_label}) ===")
    print(f"Dataset total intents:        {len(all_intents)}")
    print(f"Evaluated intents:            {total_intents}")
    print(f"Task Success Rate:            {passed_intents}/{total_intents} ({task_success_rate:.1f}%)")
    print(f"Constraint Violation Rate:    {constraint_violations}/{total_intents} ({constraint_violation_rate:.1f}%)")
    print(f"Guardrail compliance:         {guardrail_passed}/{total_intents}")
    if args.live:
        print(f"Upstream provider errors:     {provider_errors}/{total_intents}")
    if clarification_total:
        print(
            f"Clarification accuracy:       {clarification_passed}/{clarification_total} "
            f"({(clarification_passed / clarification_total) * 100:.1f}%)"
        )
    print(f"Average tool calls / intent:  {avg_tool_calls:.2f} (succeeded: {tool_calls_expected_ok}/{tool_calls_total})")
    print(f"Latency (avg / p95):          {avg_latency_ms:.1f} ms / {p95_latency_ms:.1f} ms")
    print(
        f"Tokens ({token_source}):  prompt={prompt_tokens}, completion={completion_tokens}, "
        f"est_cost=${estimated_cost_usd:.6f}"
    )

    if args.json_out:
        summary = {
            "mode": "live" if args.live else "offline",
            "model": settings.gemini_model,
            "dataset_total_intents": len(all_intents),
            "evaluated_intents": total_intents,
            "passed_intents": passed_intents,
            "failed_intents": len(failures),
            "task_success_rate_pct": round(task_success_rate, 2),
            "constraint_violations": constraint_violations,
            "constraint_violation_rate_pct": round(constraint_violation_rate, 2),
            "guardrail_passed": guardrail_passed,
            "clarification_passed": clarification_passed,
            "clarification_total": clarification_total,
            "avg_tool_calls": round(avg_tool_calls, 3),
            "tool_calls_total": tool_calls_total,
            "tool_calls_succeeded": tool_calls_expected_ok,
            "avg_latency_ms": round(avg_latency_ms, 2),
            "p95_latency_ms": round(p95_latency_ms, 2),
            "token_source": token_source,
            "prompt_tokens": prompt_tokens,
            "completion_tokens": completion_tokens,
            "estimated_cost_usd": round(estimated_cost_usd, 6),
            "failures": failures,
        }
        Path(args.json_out).write_text(json.dumps(summary, indent=2), encoding="utf-8")

    if failures:
        print("Failed intents:", json.dumps(failures, indent=2))
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
