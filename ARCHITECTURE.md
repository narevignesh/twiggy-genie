# Twiggy Genie — System Architecture

> **Status Notice:** Phase 1 (scaffolding, MongoDB Atlas, dataset import, health checks) and Phase 2 Modules 2.1–2.8 (authentication & user profiles, restaurant APIs, menu & dish APIs, cart management, order preview & confirmation, order placement/tracking/cancellation/history, backend testing/validation, and unified `/mcp` Streamable HTTP server) are implemented. Gemini AI agent (`agent/`) and React frontend (`frontend/`) are upcoming. **No services are deployed yet.**

---

## High-Level Combined Deployment Architecture

```text
+-------------------+          HTTPS / JSON          +---------------------------------------------------+
|                   | -----------------------------> |       Single FastAPI Application (Render)         |
|  React Frontend   |                                |         backend/app/main.py                       |
|    (Vercel)       | <----------------------------- |                                                   |
+-------------------+          SSE / JSON            |  - REST APIs: backend/app/api/                    |
                                                     |      auth.py, profile.py, restaurants.py,         |
                                                     |      menu.py, cart.py, orders.py                  |
                                                     |  - MCP Server (Streamable HTTP at /mcp):          |
                                                     |      backend/app/mcp/ (auth.py, server.py)       |
                                                     |  - Health Checks: /, /health, /health/database    |
                                                     +-------------------------+-------------------------+
                                                                               |
                                                                 calls shared  |
                                                                business logic |
                                                                               v
                                                     +---------------------------------------------------+
                                                     |     Shared Services: backend/app/services/        |
                                                     |      auth_service.py, profile_service.py,         |
                                                     |      restaurant_service.py, menu_service.py,      |
                                                     |      cart_service.py, order_service.py            |
                                                     |  (All MongoDB operations & critical domain rules) |
                                                     +-------------------------+-------------------------+
                                                                               |
                                       +---------------------------------------+---------------------------------------+
                                       |                                                                               |
                                       v                                                                               v
                        +------------------------------+                                                +------------------------------+
                        |       Gemini AI Agent        |                                                |        MongoDB Atlas         |
                        |         (agent/)             |                                                |   Database: twiggy_genie     |
                        |                              |                                                |                              |
                        |  - gemini-3.5-flash-lite     |                                                |  Collections:                |
                        |  - Dietary & allergen checks |                                                |   - users                    |
                        |  - Prompt-injection defense  |                                                |   - user_profiles            |
                        |  - Calls MCP tools at /mcp   |                                                |   - restaurants              |
                        +------------------------------+                                                |   - dishes                   |
                                                                                                        |   - carts                    |
                                                                                                        |   - orders                   |
                                                                                                        |   - order_confirmations      |
                                                                                                        |   - order_status_history     |
                                                                                                        +------------------------------+
```

---

## Implemented Backend Layers (Phase 2: Modules 2.1 & 2.2)

### 1. Unified FastAPI + MCP Backend (`backend/`)
- Hosted as a **single Render Web Service** using:
  ```bash
  uvicorn app.main:app --app-dir backend --host 0.0.0.0 --port $PORT
  ```
- **Single entry point** (`backend/app/main.py`):
  - Initializes required MongoDB unique and lookup indexes on startup (`lifespan`) when configured.
  - Serves health checks (`/`, `/health`, `/health/database`).
  - Mounts REST API routers from `backend/app/api/`:
    - `auth.py`: `/api/auth/register`, `/api/auth/login`, `/api/auth/me`
    - `profile.py`: `/api/profile` (`GET`, `PUT`, `PATCH`)
    - `restaurants.py`: `/api/restaurants`, `/api/restaurants/{restaurant_id}`, `/api/restaurants/{restaurant_id}/availability`
    - `menu.py`: `/api/restaurants/{restaurant_id}/menu`, `/api/dishes/{dish_id}`
    - `cart.py`: `/api/cart`, `/api/cart/items`, `/api/cart/items/{dish_id}`
    - `orders.py`: `/api/orders/preview`, `/api/orders`, `/api/orders/{order_id}`, `/api/orders/{order_id}/tracking`, `/api/orders/{order_id}/status`, `/api/orders/{order_id}/cancel`
    - `agent.py`: `/api/agent/chat`, `/api/agent/sessions`, `/api/agent/sessions/{session_id}`
  - Maps shared domain `ServiceError` subclasses (`401`, `403`, `404`, `409`, `422`, `429`, `503`) to JSON responses.
  - Mounts the MCP Streamable HTTP endpoint at `/mcp` (`backend/app/mcp/server.py`, `auth.py`) inside the same FastAPI process and `lifespan` (`_DynamicMCPASGIApp`).
  - Integrates the Gemini AI conversational agent (`backend/app/agent/`: `guardrails.py`, `mcp_client.py`, `orchestrator.py`) using `google-genai` native function calling over `/mcp` with user-scoped conversation persistence (`agent_session_service.py` on `agent_sessions`).
- **Strict layering rule**:
  - Both REST API routes (`backend/app/api/`) and MCP tools (`backend/app/mcp/server.py`) **call the same shared service functions** in `backend/app/services/` (`auth_service.py`, `profile_service.py`, `restaurant_service.py`, `menu_service.py`, `cart_service.py`, `order_service.py`).
  - MCP tools **never directly access MongoDB**; `TwiggyTokenVerifier` validates Bearer JWTs using `decode_access_token()` and `get_user_by_id()`, and all tool inputs enforce `extra="forbid"` so `user_id` cannot be spoofed.
- **Validation & Security**:
  - Request/response validation via Pydantic schemas (`backend/app/schemas/`).
  - Query inputs are strictly validated and regex-escaped (`re.escape`) to prevent MongoDB operator injection; internal `_id` fields are projected out; database errors never leak connection URIs or credentials; restaurant `description` fields are treated strictly as untrusted data.

### 2. Restaurant ETA & Availability Logic (`backend/app/services/restaurant_service.py`)
- Computes dish availability counts (`total_dishes`, `veg_dish_count`, `jain_friendly_count`, `has_veg`) from `dishes` via indexed `restaurant_id` lookup.
- Computes `prep_minutes` from the rounded average of the restaurant's dish `prep_minutes` (default `20` if no dishes).
- When `lat` and `lng` are provided, computes Haversine `distance_km` and `travel_minutes = max(5, round((distance_km / 25.0) * 60 + 5))` (`eta_basis = "distance_based"`). Otherwise uses `travel_minutes = 15` (`eta_basis = "default_estimate"`).
- `accepting_orders` requires both `is_open == True` and `total_dishes > 0`.

### 3. Automated Test Coverage (`backend/tests/`)
- `backend/tests/conftest.py`: Isolated in-memory PyMongo collection/database test double overriding `get_db` (never touches production MongoDB Atlas).
- `backend/tests/test_auth_and_profile.py`: Registration, login, bcrypt hashing, Bearer JWT validation/expiration, profile `GET`/`PUT`/`PATCH`, cross-user isolation.
- `backend/tests/test_restaurants.py`: Search & regex-injection safety, city/cuisine/rating/price-band/veg-availability/open-closed filters, detail & availability endpoints, invalid/missing IDs, pagination/sorting, Haversine ETA calculation, invalid query parameters, and sanitized `503` database error handling.
- `backend/tests/test_menu.py`: Restaurant menu retrieval, dish detail lookup, keyword & regex-injection safety, veg_type/jain_friendly/price/spice_level/exclude_allergens filters, sorting/pagination, invalid/missing IDs, invalid query parameters, and sanitized `503` database error handling.
- `backend/tests/test_cart.py`: Empty & populated cart views, add/increment/update/remove/clear flows, single-restaurant conflict, closed restaurant & unavailable dish rejection, dish-restaurant mismatch, quantity boundary validation, decimal-safe pricing & live MongoDB price recalculation, configurable delivery-fee threshold, user ownership & isolation, unauthorized access (`401`), and sanitized `503` database error handling.
- `backend/tests/test_order_preview.py`: Eligible order preview (without placing an order), empty cart & unauthenticated rejection, missing/closed restaurant & unavailable dish checks, live price & delivery-fee recalculation, dietary (veg/Jain) & conservative allergen (including missing allergen data) guardrails, budget validation, ₹2,000 confirmation threshold (below/equal/above), confirmation ownership, expiry, cart/price invalidation, single-use, multi-threaded atomic consumption, tamper protection, and sanitized `503` database error handling.
- `backend/tests/test_orders.py`: Order placement with valid & high-value confirmation, duplicate/concurrent/expired/foreign/tampered confirmation prevention, cart version & snapshot drift rejection, conditional cart-clearing race protection, simulated lifecycle tracking (`PLACED` → `DELIVERED`), cancellation eligibility & duplicate rejection, user-isolated paginated order history, and sanitized `503` database error handling.
- `backend/tests/test_end_to_end_and_security.py`: Full end-to-end journey across Modules 2.1–2.6, concurrent cart version conflict, missing/invalid/expired JWT enforcement on all protected routes, payload spoofing & NoSQL operator injection rejection, oversized input bounds, and credential non-leakage.
- `backend/scripts/verify_atlas_integration.py` & `backend/scripts/evaluate_backend_intents.py`: Non-destructive MongoDB Atlas transaction/index/concurrency verification (using a temporary database) and deterministic backend guardrail evaluation against `intents.json`.
- `backend/tests/test_mcp_server.py`: Streamable HTTP `/mcp` protocol tests via `mcp.client.streamable_http`, Bearer JWT auth rejection (`401`), all 8 tool schemas & `user_id` spoofing rejection, full ordering flow & REST consistency, dietary/allergen/budget/high-value guardrails, prompt-injection safety, concurrent session user isolation, and safe DB error handling.
- `backend/tests/test_agent.py` & `backend/scripts/evaluate_agent.py`: Multi-turn Gemini agent API tests (mocked `google-genai` client + real `/mcp` Streamable HTTP transport), same-turn & vague-confirmation (`"looks good"`) `place_order` blocking, `> ₹2,000` explicit confirmation enforcement, `user_id` injection blocking, prompt-injection sanitization, cross-user session isolation, Gemini `429`/`503` error sanitization, and 40-intent offline conversational evaluation.

> **Upcoming Frontend Note:** Modules 2.1–2.9 (REST APIs, MCP Server `/mcp`, and Gemini AI Agent) are implemented in `backend/`. Only the React frontend (`frontend/`) remains for Phase 4.

### 4. Planned Components (Upcoming Phases)
- **React Frontend (`frontend/`)**: Deployed separately on **Vercel**.
