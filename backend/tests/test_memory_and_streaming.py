"""Tests for Good-to-Have features: G1 Streaming Agent SSE, G2 Preference Memory, G3 Live Order SSE."""

from __future__ import annotations

import json
from types import SimpleNamespace
from typing import Any, Dict, List

import httpx
import pytest

import app.agent.orchestrator as orchestrator
from app.api.dependencies import get_db
from app.main import app
from app.services.memory_service import (
    clear_user_memory,
    get_user_memory,
    learn_from_placed_order,
    patch_user_memory,
)
from app.schemas.memory import AgentMemoryPatchRequest
from app.services.exceptions import ForbiddenError


class _FakeFunctionCall:
    def __init__(self, name: str, args: Dict[str, Any]):
        self.name = name
        self.args = args


class _FakePart:
    def __init__(self, *, text: str | None = None, function_call: _FakeFunctionCall | None = None):
        self.text = text
        self.function_call = function_call


class _FakeResponse:
    def __init__(self, *, text: str = "", function_calls: List[_FakeFunctionCall] | None = None):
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


class _FakeStreamingModels:
    def __init__(self, outcomes: List[_FakeResponse]):
        self._outcomes = list(outcomes)
        self.configs: List[Any] = []

    async def generate_content(self, *, model: str, contents: Any, config: Any):
        self.configs.append(config)
        return self._outcomes.pop(0) if self._outcomes else _FakeResponse(text="Done.")


class _FakeGeminiClient:
    def __init__(self, outcomes: List[_FakeResponse]):
        self.models = _FakeStreamingModels(outcomes)
        self.aio = SimpleNamespace(models=self.models)


@pytest.fixture()
def stream_db(fake_db):
    fake_db["restaurants"].insert_one(
        {
            "id": "R001",
            "name": "Spice Garden",
            "city": "Bengaluru",
            "cuisine": "South Indian",
            "description": "Traditional South Indian spot.",
            "lat": 12.9716,
            "lng": 77.5946,
            "rating": 4.7,
            "open_hours": "09:00-23:00",
            "is_open": True,
            "price_band": 2,
        }
    )
    fake_db["dishes"].insert_one(
        {
            "id": "D0001",
            "restaurant_id": "R001",
            "name": "Ghee Roast Dosa",
            "veg_type": "veg",
            "jain_friendly": False,
            "spice_level": 2,
            "allergens": ["dairy"],
            "price": 180,
            "prep_minutes": 10,
            "rating": 4.6,
        }
    )
    return fake_db


def _register_user(client, email: str, diet: str = "veg", city: str = "Bengaluru"):
    resp = client.post(
        "/api/auth/register",
        json={
            "name": email.split("@")[0],
            "email": email,
            "password": "StrongPass123!",
            "diet": diet,
            "city": city,
            "budget": 1000,
        },
    )
    assert resp.status_code == 201
    return resp.json()["user"]["id"], resp.json()["access_token"]


def _parse_sse_events(raw_text: str) -> List[Dict[str, Any]]:
    events: List[Dict[str, Any]] = []
    for block in raw_text.strip().split("\n\n"):
        if not block.strip() or block.startswith(":"):
            continue
        ev_name = "message"
        data_lines: List[str] = []
        for line in block.splitlines():
            if line.startswith("event:"):
                ev_name = line[6:].strip()
            elif line.startswith("data:"):
                data_lines.append(line[5:].strip())
        if data_lines:
            events.append({"event": ev_name, "data": json.loads("\n".join(data_lines))})
    return events


def test_memory_crud_learning_isolation_and_clear(client, stream_db):
    """G2: Memory learns from placed orders/notes, enforces user isolation, and supports view/edit/clear."""
    user_a, token_a = _register_user(client, "mem_a@example.com")
    user_b, _token_b = _register_user(client, "mem_b@example.com")
    headers_a = {"Authorization": f"Bearer {token_a}"}

    # Initial memory is empty
    init_mem = client.get("/api/memory", headers=headers_a)
    assert init_mem.status_code == 200
    assert init_mem.json()["favorite_cuisines"] == []
    assert init_mem.json()["total_orders_learned"] == 0

    # Place an order via REST -> memory learns cuisine, dish, restaurant, spice level
    assert (
        client.post(
            "/api/cart/items",
            headers=headers_a,
            json={"dish_id": "D0001", "quantity": 1},
        ).status_code
        == 200
    )
    prev = client.post("/api/orders/preview", headers=headers_a).json()
    placed = client.post(
        "/api/orders",
        headers=headers_a,
        json={"confirmation_id": prev["confirmation_id"]},
    )
    assert placed.status_code == 201

    learned = client.get("/api/memory", headers=headers_a).json()
    assert "South Indian" in learned["favorite_cuisines"]
    assert "Ghee Roast Dosa" in learned["favorite_dishes"]
    assert "Spice Garden" in learned["recent_restaurants"]
    assert learned["preferred_spice_max"] == 2
    assert learned["total_orders_learned"] == 1

    # User can patch memory manually
    patched = client.patch(
        "/api/memory",
        headers=headers_a,
        json={"custom_notes": ["Loves crispy dosas"], "preferred_spice_max": 3},
    )
    assert patched.status_code == 200
    assert patched.json()["custom_notes"] == ["Loves crispy dosas"]
    assert patched.json()["preferred_spice_max"] == 3

    # Cross-user access blocked at shared service layer
    with pytest.raises(ForbiddenError):
        get_user_memory(user_id=user_a, actor_user_id=user_b, db=stream_db)
    with pytest.raises(ForbiddenError):
        patch_user_memory(
            user_id=user_a,
            payload=AgentMemoryPatchRequest(custom_notes=["hijack"]),
            actor_user_id=user_b,
            db=stream_db,
        )
    with pytest.raises(ForbiddenError):
        clear_user_memory(user_id=user_a, actor_user_id=user_b, db=stream_db)

    # Clear wipes all learned preferences cleanly
    cleared = client.delete("/api/memory", headers=headers_a)
    assert cleared.status_code == 200
    assert cleared.json()["favorite_cuisines"] == []
    assert cleared.json()["favorite_dishes"] == []
    assert cleared.json()["total_orders_learned"] == 0


def test_agent_streaming_sse_emits_tool_trace_deltas_and_loads_memory(client, stream_db, monkeypatch):
    """G1 + G2: /api/agent/chat/stream streams status, tool_start, tool_result, delta, done events."""
    user_id, token = _register_user(client, "stream_user@example.com")
    headers = {"Authorization": f"Bearer {token}"}

    learn_from_placed_order(
        user_id=user_id,
        order_doc={
            "restaurant_id": "R001",
            "restaurant_name": "Spice Garden",
            "items": [{"dish_id": "D0001", "name": "Ghee Roast Dosa"}],
        },
        db=stream_db,
    )

    fake_client = _FakeGeminiClient(
        [
            _FakeResponse(
                function_calls=[_FakeFunctionCall("search_restaurants", {"city": "Bengaluru"})]
            ),
            _FakeResponse(text="Found Spice Garden in Bengaluru for you!"),
        ]
    )
    monkeypatch.setenv("GEMINI_API_KEY", "test-stream-key")
    monkeypatch.setattr(orchestrator, "create_gemini_client", lambda _cfg: fake_client)

    with client.stream(
        "POST",
        "/api/agent/chat/stream",
        headers=headers,
        json={"message": "Find me dinner and remember I prefer less spicy food"},
    ) as resp:
        assert resp.status_code == 200
        assert "text/event-stream" in resp.headers["content-type"]
        raw = "".join(resp.iter_text())

    events = _parse_sse_events(raw)
    event_names = [ev["event"] for ev in events]
    assert "status" in event_names
    assert "tool_start" in event_names
    assert "tool_result" in event_names
    assert "delta" in event_names
    assert event_names[-1] == "done"

    done_payload = events[-1]["data"]
    assert done_payload["reply"] == "Found Spice Garden in Bengaluru for you!"
    assert done_payload["tools_called"][0]["tool_name"] == "search_restaurants"
    assert done_payload["tools_called"][0]["succeeded"] is True

    # Confirm learned memory + explicit preference note were included as advisory context
    sys_instruction = fake_client.models.configs[0].system_instruction
    assert "South Indian" in sys_instruction
    assert "NEVER override explicit current-turn" in sys_instruction
    mem_after = client.get("/api/memory", headers=headers).json()
    assert any("mild" in note.lower() for note in mem_after["custom_notes"])


@pytest.mark.anyio
async def test_live_order_tracking_sse_stream_pushes_initial_and_status_updates(stream_db):
    """G3: GET /api/orders/{order_id}/stream pushes SSE tracking snapshot & rejects non-owners."""
    app.dependency_overrides[get_db] = lambda: stream_db
    try:
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app),
            base_url="http://testserver",
        ) as ac:
            reg1 = await ac.post(
                "/api/auth/register",
                json={
                    "name": "Tracker One",
                    "email": "track_sse1@example.com",
                    "password": "StrongPassword123!",
                    "diet": "veg",
                    "city": "Bengaluru",
                },
            )
            reg2 = await ac.post(
                "/api/auth/register",
                json={
                    "name": "Tracker Two",
                    "email": "track_sse2@example.com",
                    "password": "StrongPassword123!",
                    "diet": "veg",
                    "city": "Bengaluru",
                },
            )
            h1 = {"Authorization": f"Bearer {reg1.json()['access_token']}"}
            h2 = {"Authorization": f"Bearer {reg2.json()['access_token']}"}

            await ac.post("/api/cart/items", headers=h1, json={"dish_id": "D0001", "quantity": 1})
            prev = (await ac.post("/api/orders/preview", headers=h1)).json()
            order = (
                await ac.post("/api/orders", headers=h1, json={"confirmation_id": prev["confirmation_id"]})
            ).json()
            order_id = order["order_id"]

            # User 2 forbidden from User 1's SSE stream
            forbidden = await ac.get(f"/api/orders/{order_id}/stream?once=true", headers=h2)
            assert forbidden.status_code == 403

            # User 1 receives initial PLACED tracking snapshot via SSE
            stream1 = await ac.get(f"/api/orders/{order_id}/stream?once=true", headers=h1)
            assert stream1.status_code == 200
            assert "text/event-stream" in stream1.headers["content-type"]
            events1 = _parse_sse_events(stream1.text)
            assert len(events1) == 1
            assert events1[0]["event"] == "tracking"
            assert events1[0]["data"]["status"] == "PLACED"

            # Advance status to DELIVERED -> terminal stream closes automatically after delivering snapshot
            for nxt in ("ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED"):
                tr = await ac.patch(f"/api/orders/{order_id}/status", headers=h1, json={"status": nxt})
                assert tr.status_code == 200

            stream_done = await ac.get(f"/api/orders/{order_id}/stream", headers=h1)
            assert stream_done.status_code == 200
            events_done = _parse_sse_events(stream_done.text)
            assert events_done[0]["data"]["status"] == "DELIVERED"
            assert len(events_done[0]["data"]["status_history"]) == 5
    finally:
        app.dependency_overrides.clear()
