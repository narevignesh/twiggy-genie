# Twiggy Genie — System Architecture

> **Status Notice:** **Twiggy Genie is deployed live in production.** The unified **FastAPI + FastMCP + Gemini AI** backend runs on **Render** (`https://twiggy-genie-backend-13qy.onrender.com`), the 12-route **React + Vite** frontend runs on **Vercel** (`https://twiggy-genie-sigma-mauve.vercel.app`), and data is hosted on **MongoDB Atlas** (`twiggy_genie`).

---

## High-Level System Architecture

All backend capabilities—REST APIs, Streamable HTTP MCP server (`/mcp`), Gemini AI agent orchestrator, and shared domain services—execute inside one FastAPI application (`backend/app/main.py`) backed by MongoDB Atlas (`twiggy_genie`) and Google's Gemini API (`gemini-3.5-flash-lite`).

```mermaid
flowchart TD
    UserClient["User / External MCP Client"]
    FutureUI["React SPA on Vercel (twiggy-genie-sigma-mauve.vercel.app)"]
    FastAPIApp["Single FastAPI Application on Render (twiggy-genie-backend-13qy.onrender.com)"]
    REST["REST APIs (backend/app/api/)"]
    MCP["MCP Server at /mcp (backend/app/mcp/)"]
    Agent["Gemini Agent Orchestrator (backend/app/agent/)"]
    Services["Shared Domain Services (backend/app/services/)"]
    GeminiAPI["Google Gemini API (gemini-3.5-flash-lite)"]
    MongoDB["MongoDB Atlas (Database: twiggy_genie)"]

    FutureUI -->|"HTTPS JSON + SSE"| FastAPIApp
    UserClient -->|"HTTPS + Bearer JWT"| FastAPIApp
    FastAPIApp --> REST
    FastAPIApp --> MCP
    FastAPIApp --> Agent
    REST -->|"Validated user_id"| Services
    MCP -->|"TokenVerifier user_id (mcp:tools)"| Services
    Agent -->|"Async generate_content + tool declarations"| GeminiAPI
    Agent -->|"Streamable HTTP + Bearer JWT (MCPToolClient)"| MCP
    Agent -->|"Session persistence (agent_sessions)"| Services
    Services -->|"PyMongo + Transactions / Fallbacks"| MongoDB
```

---

## Request, MCP Tool-Calling & Confirmation Flows

### Gemini Agent Multi-Turn Order Confirmation Lifecycle

```mermaid
sequenceDiagram
    participant U as Authenticated User
    participant API as POST /api/agent/chat
    participant G as guardrails.py
    participant LLM as Gemini API (gemini-3.5-flash-lite)
    participant MCP as FastMCP (/mcp)
    participant S as order_service.py
    participant DB as MongoDB Atlas

    U->>API: Message + Bearer JWT (+ optional session_id)
    API->>S: Load agent_sessions & user_profiles
    API->>MCP: Initialize session & list 8 tool schemas
    API->>LLM: System instruction + history + declarations
    LLM-->>API: Tool call: preview_order()
    API->>MCP: Forward preview_order() with Bearer JWT
    MCP->>S: generate_order_preview(user_id)
    S->>DB: Validate open restaurant, live prices, diet, allergens, budget
    S->>DB: Insert single-use confirmation_id (10m TTL)
    S-->>MCP: OrderPreviewResponse (requires_explicit_confirmation if total > Rs 2000)
    MCP-->>API: Tool output (wrapped with UNTRUSTED_CATALOG_OR_ORDER_DATA boundary)
    API-->>U: Present summary + ask explicit confirmation

    Note over U,API: Same-turn place_order or vague "looks good" is blocked by guardrails.py

    U->>API: "Confirm order"
    LLM-->>API: Tool call: place_order(confirmation_id, explicit_confirmed)
    API->>G: validate_place_order_guardrail() passes
    API->>MCP: Invoke place_order()
    MCP->>S: place_order() atomic confirmation find_one_and_update
    S->>DB: Transaction/rollback: insert orders + order_status_history + clear matching cart version
    S-->>API: OrderResponse (PLACED)
    API-->>U: Final confirmation & persisted order ID
```

---

## Backend Layer Architecture (`backend/`)

### 1. Single Application Entry Point (`backend/app/main.py`)
- Live production deployment on a **single Render Web Service** (`https://twiggy-genie-backend-13qy.onrender.com`):
  ```bash
  uvicorn app.main:app --app-dir backend --host 0.0.0.0 --port $PORT
  ```
- **Lifespan management (`lifespan`):**
  - When `MONGODB_URI` is configured, initializes MongoDB indexes (`ensure_auth_indexes`, `ensure_cart_indexes`, `ensure_order_confirmation_indexes`, `ensure_order_indexes`, `ensure_agent_session_indexes`).
  - Refreshes and runs `_mcp_asgi_app.refresh()` (`StreamableHTTPSessionManager.run()`), then closes the singleton PyMongo client on shutdown.
- **Health endpoints:** `/`, `/health`, `/health/database`.
- **REST routers (`backend/app/api/`):**
  - `auth.py`: `/api/auth/register`, `/api/auth/login`, `/api/auth/me`
  - `eval.py`: `/api/eval/token`
  - `profile.py`: `/api/profile` (`GET`, `PUT`, `PATCH`)
  - `memory.py`: `/api/memory` (`GET`, `PATCH`, `DELETE`)
  - `restaurants.py`: `/api/restaurants` (incl. `max_eta`, `max_prep_minutes`, `max_distance_km`, `sort_by="distance"`), `/api/restaurants/{restaurant_id}`, `/api/restaurants/{restaurant_id}/availability`
  - `menu.py`: `/api/restaurants/{restaurant_id}/menu` (incl. `max_prep_minutes`), `/api/dishes/{dish_id}`
  - `cart.py`: `/api/cart`, `/api/cart/items`, `/api/cart/items/{dish_id}`
  - `orders.py`: `/api/orders/preview`, `/api/orders`, `/api/orders/{order_id}`, `/api/orders/{order_id}/tracking`, `/api/orders/{order_id}/stream` (SSE), `/api/orders/{order_id}/status`, `/api/orders/{order_id}/cancel`
  - `agent.py`: `/api/agent/chat`, `/api/agent/chat/stream` (SSE), `/api/agent/sessions`, `/api/agent/sessions/{session_id}`
- **Domain exception handler:** Maps shared `ServiceError` subclasses (`401`, `403`, `404`, `409`, `422`, `429`, `503`) cleanly to JSON without leaking database URIs, keys, or stack traces.
- **MCP mount:** Mounts `/mcp` (`_DynamicMCPASGIApp`) after all REST routers.

### 2. Authentication & Strict User Isolation
- Passwords hashed with **bcrypt**; never stored or returned in API responses.
- `POST /api/auth/register` and `POST /api/auth/login` mint **HS256 JWTs** (`create_access_token`) containing `sub`, `iat`, `exp`, `jti`, and `scopes: ["mcp:tools"]`.
- REST routes depend on `get_current_user` (`app/api/dependencies.py`).
- MCP requests validate Bearer JWTs via `TwiggyTokenVerifier` (`app/mcp/auth.py`), enforcing `required_scopes=["mcp:tools"]` and reading per-request `user_id` from `get_access_token()`.
- Every MCP tool sets `extra="forbid"` on its argument model; agent orchestration also explicitly rejects any tool call containing `user_id`. No user-owned resource (`user_profiles`, `carts`, `order_confirmations`, `orders`, `agent_sessions`) trusts client-supplied user IDs.

### 3. Shared Services Layer (`backend/app/services/`)
Both REST handlers (`backend/app/api/`) and MCP tools (`backend/app/mcp/server.py`) delegate exclusively to shared service modules (`auth_service.py`, `profile_service.py`, `restaurant_service.py`, `menu_service.py`, `cart_service.py`, `order_service.py`, `agent_session_service.py`):
- **Restaurants (`restaurant_service.py`):** Regex-escaped keyword search, multi-filter discovery (`max_eta`, `max_prep_minutes`, `max_distance_km`, `sort_by="distance"`), veg/Jain counts from `dishes`, average dish `prep_minutes` (default `20`), and Haversine ETA (`travel_minutes = max(5, round((distance_km / 25.0) * 60 + 5))` when coordinates provided; `15` min `default_estimate` otherwise).
- **Menus (`menu_service.py`):** Dish lookup, parent restaurant status, veg/Jain/price/prep-time (`max_prep_minutes`)/spice/allergen-exclusion filtering.
- **Carts (`cart_service.py`):** One cart per user, single open restaurant enforcement (`409` on cross-restaurant add unless `replace_cart=True`), quantity replacement (`replace_quantity=True`), add/update-time dietary (`veg`, `egg`/`eggetarian`, `jain`), allergen, and budget guardrail enforcement (`validate_dish_diet_and_allergens` + budget check, `422`), live dish prices via `Decimal` (`ROUND_HALF_UP`), configurable delivery fee (`DELIVERY_FEE_INR=30.0`, free above `FREE_DELIVERY_THRESHOLD_INR=500.0`), and optimistic locking via `version` increment.
- **Orders (`order_service.py`):**
  - Preview validates open restaurant, available dishes, diet (`veg`, `egg`, `nonveg`, `jain`), conservative allergen checks (missing `allergens` blocks restricted users), configured budget, SHA-256 `snapshot_hash`, and `10`-minute expiring single-use `confirmation_id`.
  - Placement requires valid unexpired confirmation (`explicit_confirmed=True` if `grand_total > 2000.00`), atomically transitions `status` from `pending` to `used` via `find_one_and_update`, inserts an immutable `orders` snapshot + initial `order_status_history` event, and clears the cart only if `id`, `user_id`, and `version` match.
  - Lifecycle: `PLACED → ACCEPTED → PREPARING → OUT_FOR_DELIVERY → DELIVERED` (`CANCELLED` allowed only from `PLACED` or `ACCEPTED`).

### 4. MCP Streamable HTTP Integration (`backend/app/mcp/`)
- Built with `FastMCP` (`streamable_http_path="/mcp"`), wrapped in `_DynamicMCPASGIApp` so Starlette/FastAPI lifespan restarts cleanly across requests and tests.
- Registers the exact 8 tools (`search_restaurants`, `get_menu`, `add_to_cart`, `view_cart`, `preview_order`, `place_order`, `track_order`, `cancel_order`).
- Does not import PyMongo queries directly; every database read/write happens inside shared backend services.

### 5. Gemini AI Agent (`backend/app/agent/`)
- **`mcp_client.py` (`MCPToolClient`):** Opens an authenticated Streamable HTTP `ClientSession` against `/mcp` (`httpx.ASGITransport`), forwarding the caller's Bearer JWT in-memory for the turn without saving or passing the JWT to Gemini.
- **`orchestrator.py` (`run_agent_chat`, `run_agent_chat_stream`):** Uses `google-genai` (`generate_content` / `generate_content_stream`) with `gemini-3.5-flash-lite` and transient `5xx` retry backoff, loads user profile + advisory preference memory (`agent_memories`), retains up to `20` messages of session history (`agent_sessions`), streams SSE events (`status`, `tool_start`, `tool_result`, `delta`, `done`, `error`), and bounds tool loops by `AGENT_MAX_TOOL_ITERATIONS` (`8`).
- **`memory_service.py`:** Learns soft cuisine, dish, restaurant, and spice preferences from placed orders and explicit chat notes into `agent_memories` (viewable/editable/clearable via `/api/memory`; never overrides explicit prompt instructions or strict profile constraints).
- **`guardrails.py`:** Enforces prior-turn `preview_order`, explicit confirmation wording (`is_explicit_order_confirmation`), high-value `explicit_confirmed` check (`> ₹2,000`), `user_id` argument rejection, and catalog prompt-injection sanitization/wrapping.

---

## Frontend Architecture (`frontend/`)

The frontend is a standalone **React 19 + Vite 6 + React Router** SPA hosted on **Vercel** (`https://twiggy-genie-sigma-mauve.vercel.app`) with client-side rewrite rules in [`frontend/vercel.json`](frontend/vercel.json):

- **Routing (`src/routes/AppRouter.jsx`):** Exposes 12 routes (`/`, `/login`, `/register`, `/home`, `/restaurants/:restaurantId`, `/menu`, `/cart`, `/order-preview`, `/orders`, `/orders/:orderId/tracking`, `/ai-chat`, `/profile`), guarding authenticated views while permitting public browsing on discovery/menu pages.
- **API & SSE Transport (`src/services/`):**
  - `api.js` configures Axios against `import.meta.env.VITE_API_BASE_URL` (defaulting to `http://127.0.0.1:8000` locally and `https://twiggy-genie-backend-13qy.onrender.com` on Vercel) and automatically attaches `Authorization: Bearer <token>`.
  - `agentService.js` (`POST /api/agent/chat/stream`) and `orderService.js` (`GET /api/orders/{order_id}/stream`) consume Fetch SSE streams with `Authorization` headers to render incremental AI replies, live MCP tool-call traces, live cart sync, and real-time order progress updates.
- **Global State (`src/context/AppContext.jsx`):** Manages persisted JWT session restoration (`/api/auth/me` + `/api/profile`), cart synchronization, theme selection (dark default + light theme), and toast notifications.

---

## Data Models, Collections & Database Indexes

MongoDB Atlas database `twiggy_genie` contains **10 collections** (`users`, `user_profiles`, `restaurants`, `dishes`, `carts`, `order_confirmations`, `orders`, `order_status_history`, `agent_sessions`, `agent_memories`):

| Collection | Key Fields & Relationships | Indexes Enforced |
| :--- | :--- | :--- |
| `users` | `id`, `name`, `email`, `password_hash`, `created_at` | `uq_user_id` (`id` unique), `uq_user_email` (`email` unique) |
| `user_profiles` | `user_id` -> `users.id`, `diet`, `allergens`, `budget`, `city`, `delivery_address`, `lat`, `lng` | `uq_profile_user_id` (`user_id` unique) |
| `restaurants` | `id` (`R001`–`R120`), `name`, `city`, `cuisine`, `description`, `lat`, `lng`, `rating`, `open_hours`, `is_open`, `price_band` | `uq_restaurant_id` (`id` unique) |
| `dishes` | `id` (`D0001`–`D3000`), `restaurant_id` -> `restaurants.id`, `name`, `veg_type`, `jain_friendly`, `spice_level`, `allergens`, `price`, `prep_minutes`, `rating` | `uq_dish_id` (`id` unique), `idx_dish_restaurant_id` (`restaurant_id`) |
| `carts` | `id`, `user_id`, `restaurant_id`, `items`, `subtotal`, `delivery_fee`, `grand_total`, `version` | `uq_cart_user_id` (`user_id` unique), `uq_cart_id` (`id` unique) |
| `order_confirmations` | `confirmation_id`, `user_id`, `cart_id`, `cart_version`, `snapshot_hash`, `grand_total`, `requires_explicit_confirmation`, `status`, `expires_at` | `uq_confirmation_id` (`confirmation_id` unique), `idx_confirmation_user_id` (`user_id`) |
| `orders` | `id`, `confirmation_id` -> `order_confirmations`, `user_id`, `restaurant_id`, `items`, `totals`, `status`, `simulated_tracking`, `refund_supported` | `uq_order_id` (`id` unique), `uq_order_confirmation_id` (`confirmation_id` unique), `idx_order_user_id` (`user_id`) |
| `order_status_history` | `order_id` -> `orders.id`, `from_status`, `to_status`, `note`, `changed_by`, `changed_at` | `idx_history_order_id` (`order_id`) |
| `agent_sessions` | `session_id`, `user_id`, `messages` (no JWTs/secrets), `pending_confirmation`, `created_at`, `updated_at` | `uq_agent_session_id` (`session_id` unique), `idx_agent_session_user_id` (`user_id`) |
| `agent_memories` | `user_id`, `favorite_cuisines`, `preferred_spice_max`, `favorite_dishes`, `recent_restaurants`, `custom_notes`, `total_orders_learned` | `uq_memory_user_id` (`user_id` unique) |

---

## Transactions, Concurrency & Error Handling

- **Atomic Confirmation Consumption:** `order_confirmations` uses conditional `find_one_and_update` matching `confirmation_id`, `user_id`, `status="pending"`, `expires_at > now`, and cart/snapshot fingerprint so concurrent placement attempts yield at most one winner.
- **Transactions + Fallback Strategy:** When connected to MongoDB Atlas (replica set supporting multi-document ACID transactions), `place_order`, `transition_order_status`, and `cancel_order` execute inside `client.start_session()` transactions. When running against standalone MongoDB or `InMemoryDatabase`, operations fall back to atomic conditional `find_one_and_update` updates plus explicit compensating rollbacks on failure (verified by dedicated rollback and race-condition tests in `test_orders.py` and real Atlas tests in `verify_atlas_integration.py`).
- **Error Sanitization:** MongoDB URIs/credentials are redacted via regex in `database.py` (`_sanitize_error`); agent provider exceptions never echo `GEMINI_API_KEY` or raw user JWTs in HTTP responses or `agent_sessions`.

---

## Configuration & Security Considerations

- All settings load via Pydantic `BaseSettings` (`backend/app/config.py`) from environment variables / `backend/.env` (see [`backend/.env.example`](backend/.env.example)).
- **Security Controls:**
  - Regex metacharacters in search queries (`q`, `city`, `cuisine`) are escaped (`re.escape`).
  - Restaurant/dish descriptions (`R007`, etc.) contain embedded prompt-injection strings in the dataset; both APIs and the Gemini agent treat them strictly as untrusted data (`sanitize_untrusted_text()` redacts known override directives and `wrap_tool_output_for_model()` wraps responses).
  - Synchronous PyMongo + `InMemoryDatabase` overrides (`app.dependency_overrides[get_db]`) ensure automated tests never mutate production MongoDB Atlas data.

---

## Architectural Trade-Offs, Limitations & Production Deployment

- **Unified FastAPI + MCP Process vs. Separate Microservices:** Running `/mcp` inside the same FastAPI process avoids network hops, duplicated validation logic, and multi-service hosting complexity on Render, at the cost of coupling backend and MCP scaling into one process.
- **In-Process `ASGITransport` MCP Client for Gemini Agent:** `MCPToolClient` exercises the genuine FastMCP Streamable HTTP protocol + JWT `TwiggyTokenVerifier` stack without requiring loopback HTTP sockets inside serverless/container environments, while still isolating business rules in shared services.
- **Current System Limitations:**
  - **Render Free-Tier Cold Starts:** Idle backend instances spin down and can take ~30–50 seconds to answer the initial wake-up request.
  - **Simulated Order Tracking & Checkout:** Order status transitions are simulated/persisted in MongoDB (`simulated_tracking: true`), and payment/refund gateways are not integrated (`refund_supported: false`).
  - **External LLM Quotas:** Live Gemini inference (`gemini-3.5-flash-lite`) depends on upstream Google API availability and rate limits (`429` / `503` surfaced cleanly as structured errors after bounded retries).
- **Live Production Deployment Topology:**
  - **Backend + MCP (`backend/`):** Deployed as a single **Render Web Service** (`https://twiggy-genie-backend-13qy.onrender.com`) running `uvicorn app.main:app --app-dir backend --host 0.0.0.0 --port $PORT`, exposing REST APIs, `/docs`, `/health`, `/health/database`, and authenticated `/mcp`.
  - **Database:** **MongoDB Atlas** (`twiggy_genie` cluster).
  - **Frontend (`frontend/`):** Deployed separately on **Vercel** (`https://twiggy-genie-sigma-mauve.vercel.app`) with `Root Directory: frontend`, [`frontend/vercel.json`](frontend/vercel.json) SPA rewrites, and `VITE_API_BASE_URL=https://twiggy-genie-backend-13qy.onrender.com`.
  - **External MCP Evaluation:** See [`docs/MCP_EVALUATION_GUIDE.md`](docs/MCP_EVALUATION_GUIDE.md) for `/api/eval/token` and Bearer JWT setup against `https://twiggy-genie-backend-13qy.onrender.com/mcp`.
