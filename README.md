# Twiggy Genie

**Twiggy Genie** is an AI-powered food ordering application built with a unified **FastAPI + FastMCP** backend, **MongoDB Atlas**, **Google Gemini AI** (`gemini-3.5-flash-lite`), and a responsive **React** frontend (`frontend/`).

---

## Live Demo

| Service | Live URL | Notes |
| :--- | :--- | :--- |
| **Live Web App (Vercel)** | https://twiggy-genie-sigma-mauve.vercel.app | React + Vite 12-route SPA connected to Render |
| **Backend API (Render)** | https://twiggy-genie-backend-13qy.onrender.com | Unified FastAPI + FastMCP + Gemini AI service |
| **API Documentation (Swagger)** | https://twiggy-genie-backend-13qy.onrender.com/docs | Interactive REST API documentation |
| **OpenAPI Schema** | https://twiggy-genie-backend-13qy.onrender.com/openapi.json | Machine-readable OpenAPI specification |
| **MCP Endpoint (Streamable HTTP)** | https://twiggy-genie-backend-13qy.onrender.com/mcp | Requires Bearer JWT (`mcp:tools` scope) |
| **Backend Health** | https://twiggy-genie-backend-13qy.onrender.com/health | Liveness check (`200 OK`) |
| **Database Health** | https://twiggy-genie-backend-13qy.onrender.com/health/database | Verifies live MongoDB Atlas connectivity |

> **MCP Evaluator Note:** Direct unauthenticated requests to `https://twiggy-genie-backend-13qy.onrender.com/mcp` return `401 Unauthorized`. Obtain a temporary evaluation JWT via `POST https://twiggy-genie-backend-13qy.onrender.com/api/eval/token` (or log in via `POST /api/auth/login`) before connecting. See the **[MCP Evaluation Guide](docs/MCP_EVALUATION_GUIDE.md)** for full instructions, Python SDK connection steps, and all 8 tool schemas.
>
> **Hosting Note:** Render free-tier services may take ~30–50 seconds to wake up on the first request after idle periods.

---

## Test Login Credentials

**No fixed or shared demo credentials** are hardcoded in the repository or seeded in MongoDB. All user accounts are dynamically created and protected with `bcrypt` password hashing and HS256 Bearer JWTs (`scopes: ["mcp:tools"]`).

### Roles & Permissions

- **Standard Customer Account (`POST /api/auth/register`, `POST /api/auth/login`):** Full access to web UI routes, REST APIs, profile/memory preferences, cart/order lifecycle, Gemini AI chat, and `/mcp` tools—strictly scoped to the user's own `user_id` (`sub`). There is no shared admin role; cross-user resource access returns `403 Forbidden`.
- **Isolated Evaluation Account (`POST /api/eval/token`, `is_eval: true`):** Creates a fresh synthetic user (`eval_<id>@eval.twiggy-genie.local`) with customized `diet`, `allergens`, `budget`, and `city` and returns an MCP-ready Bearer JWT without affecting personal accounts.

### Option 1: Create & Log In via Web App or REST API

1. Open **https://twiggy-genie-sigma-mauve.vercel.app/register** (or submit `POST https://twiggy-genie-backend-13qy.onrender.com/api/auth/register`).
2. Provide `name` (min `2` chars), a valid `email`, `password` (min `8` chars), and optional `diet` (`veg` | `egg` | `nonveg` | `jain`), `allergens`, `budget`, and `city`.
3. Sign in anytime at **https://twiggy-genie-sigma-mauve.vercel.app/login** (or `POST /api/auth/login`) to obtain a Bearer JWT (`access_token`).

### Option 2: Generate an Isolated Token for REST & MCP Testing

```powershell
$evalResp = Invoke-RestMethod `
  -Method Post `
  -Uri "https://twiggy-genie-backend-13qy.onrender.com/api/eval/token" `
  -ContentType "application/json" `
  -Body '{"diet":"veg","allergens":["peanut"],"budget":400,"city":"Bengaluru"}'
$TOKEN = $evalResp.token
```

- Pass `Authorization: Bearer $TOKEN` when calling protected REST endpoints or connecting to `https://twiggy-genie-backend-13qy.onrender.com/mcp`.
- **Restrictions on Eval Accounts:** `/api/eval/token` creates an API/MCP-only synthetic user with a randomly generated unshared password hash (cannot sign in through the browser password form). All orders created by any account are simulated (`simulated_tracking: true`, `refund_supported: false`) with no payment gateway; please cancel test orders via `/api/orders/{order_id}/cancel` or `cancel_order` after verification.

---

## Project Objective & Tech Stack

- **Objective:** Enable users to discover restaurants, explore dietary-compliant menus, manage carts, preview orders safely, and place/track/cancel food orders either via REST APIs, a React web app, or natural-language conversation with an AI assistant powered by MCP tools—while strictly enforcing dietary, Jain, allergen, budget, and explicit confirmation (`> ₹2,000`) guardrails.
- **Backend Framework:** FastAPI, Uvicorn, Pydantic v2, `pydantic-settings`, Server-Sent Events (SSE)
- **Database:** MongoDB Atlas (`pymongo[srv]`, transactions + optimistic/atomic concurrency safeguards)
- **Authentication:** `bcrypt` password hashing + HS256 Bearer JWT (`PyJWT`) with `mcp:tools` scope
- **MCP Server:** Official `mcp` SDK (`FastMCP`) mounted at `/mcp` via Streamable HTTP inside the same FastAPI app
- **AI Agent:** Official `google-genai` SDK (`gemini-3.5-flash-lite` default) with streaming (`POST /api/agent/chat/stream`), native function calling over `/mcp`, and user-scoped preference memory (`agent_memories`)
- **Frontend:** React 19, Vite 6, React Router, Axios + Fetch SSE streaming, Bootstrap 5 + custom midnight-violet glassmorphism CSS, Lucide React, Framer Motion
- **Testing & Quality:** `pytest` (`InMemoryDatabase` fixture), headless Chrome E2E (`verify_e2e_browser.mjs` & `verify_e2e_regression.mjs`), opt-in live Gemini smoke & M6 evaluators, and isolated temp-DB Atlas verification
- **Live Hosting:** **Render** (`https://twiggy-genie-backend-13qy.onrender.com`) + **Vercel** (`https://twiggy-genie-sigma-mauve.vercel.app`) + **MongoDB Atlas**

---

## Project Status

| Phase / Module | Status | Scope Implemented |
| :--- | :--- | :--- |
| **Phase 1** | Complete | Repo scaffolding, `.venv`, MongoDB Atlas setup (`twiggy_genie`), path-safe ZIP import (`120` restaurants, `3,000` dishes), DB verification, health routes |
| **Module 2.1** | Complete | User registration, login, bcrypt hashing, HS256 JWT (`mcp:tools`), user-scoped profiles (`diet` incl. `veg`/`egg`/`eggetarian`/`nonveg`/`jain`, `allergens`, `budget`, `city`, `delivery_address`) |
| **Module 2.2** | Complete | Restaurant search, multi-filter discovery (`max_eta`, `max_prep_minutes`, `max_distance_km`, `sort_by="distance"`), availability checks, and Haversine/default ETA calculation |
| **Module 2.3** | Complete | Restaurant menu filtering (`veg_type`, Jain, price, spice, `max_prep_minutes`, allergen exclusions) and dish details |
| **Module 2.4** | Complete | User-scoped carts, single-restaurant enforcement, `replace_quantity`/`replace_cart` swaps, server-side Decimal pricing, delivery fee, optimistic `version` locking, and immediate diet/allergen/budget checks |
| **Module 2.5** | Complete | Order preview, diet/Jain/allergen/budget guardrails, SHA-256 snapshot hash, expiring single-use `confirmation_id` (`> ₹2,000` gate) |
| **Module 2.6** | Complete | Atomic order placement, conditional cart clearing, simulated status lifecycle (`PLACED → DELIVERED`), cancellation (`PLACED`/`ACCEPTED`), history |
| **Module 2.7** | Complete | E2E & security tests, real Atlas temp-DB transaction/concurrency checks, deterministic 34-intent backend evaluation |
| **Module 2.8** | Complete | FastMCP server mounted at `/mcp` (Streamable HTTP + Bearer JWT auth + 8 required MCP tools delegating to shared services) |
| **Module 2.9** | Complete | Gemini AI agent (`/api/agent/*`, `/api/agent/chat/stream` SSE) with `MCPToolClient`, prompt-injection wrapping, confirmation gates, `agent_sessions`, `agent_memories` preference memory (`/api/memory`), and M6 evaluator |
| **Modules 3.1 & 3.2 (React Frontend)** | Complete | 12-route React + Vite app integrated end-to-end with REST APIs, SSE chat streaming + live tool traces + Live Cart panel, live SSE order tracking, and Preference Memory controls |
| **Evaluation & Challenge Compliance** | Complete | `POST /api/eval/token` (with `eggetarian` and plural allergen normalization), `max_eta`/`max_prep_minutes`/`max_distance_km` filters, `replace_quantity`/`replace_cart` swaps, M6 offline/live evaluator, external HTTP `mcp` SDK test over TCP `uvicorn`, Chrome E2E (`A–H`), and Atlas verification |

---

## Dataset Summary

- **Restaurants:** `120` (`R001`–`R120`) across **6 supported cities**: `Bengaluru`, `Mumbai`, `Delhi`, `Hyderabad`, `Chennai`, `Pune`.
- **Dishes:** `3,000` (`D0001`–`D3000`, `25` per restaurant) with `veg_type` (`veg`, `egg`, `nonveg`), `jain_friendly`, `spice_level` (`1`–`5`), `allergens`, `price`, `prep_minutes`, and `rating`.
- **Intents (`intents.json`):** `40` evaluation scenarios covering dietary/allergen conflicts, budgets, high-value confirmation (`> ₹2,000`), prompt injections inside catalog descriptions, and `6` underspecified clarification requests.

---

## Project Structure

```text
twiggy-genie/
├── backend/
│   ├── app/
│   │   ├── api/           # REST routers (auth, eval, profile, memory, restaurants, menu, cart, orders, agent)
│   │   ├── agent/         # Gemini orchestrator, Streamable HTTP MCPToolClient, guardrails
│   │   ├── mcp/           # FastMCP server (/mcp) & Bearer JWT verifier (mcp:tools scope)
│   │   ├── schemas/       # Pydantic v2 request/response models
│   │   ├── services/      # Shared business rules, Decimal INR totals & MongoDB transactions/rollbacks
│   │   ├── utils/         # Security helpers (bcrypt, PyJWT)
│   │   ├── config.py      # Pydantic BaseSettings & production validation
│   │   ├── database.py    # PyMongo Atlas singleton & credential redaction
│   │   └── main.py        # Unified FastAPI entry point mounting REST + SSE + /mcp
│   ├── scripts/           # Dataset import, DB verification, Atlas concurrency, M6 intent/agent evaluators
│   ├── tests/             # Isolated pytest suite (106 offline tests + opt-in live Gemini smoke)
│   ├── .env.example       # Backend environment variable template (placeholders only)
│   └── requirements.txt   # Production Python dependencies
├── frontend/
│   ├── public/            # Static SVG favicon
│   ├── scripts/           # Headless Chrome live regression script
│   ├── src/
│   │   ├── assets/        # Food visual assets & dish mapping
│   │   ├── components/    # Reusable UI, navigation, search, cards & modals
│   │   ├── context/       # AppContext (auth JWT session, live cart, theme persistence, toasts)
│   │   ├── layouts/       # MainLayout & MinimalLayout shells
│   │   ├── pages/         # 12 React Router views (Welcome, Auth, Home, Menu, Cart, Preview, Orders, Tracking, AI Chat, Profile)
│   │   ├── routes/        # Route definitions & protected wrappers
│   │   ├── services/      # Axios REST clients & Fetch SSE streams
│   │   └── styles/        # Midnight-violet glassmorphism CSS & light/dark theme tokens
│   ├── .env.example       # Frontend environment variable template
│   ├── vercel.json        # Vercel SPA fallback rewrite rules
│   └── README.md          # Frontend build & deployment guide
├── agent/README.md        # Detailed Gemini agent & safety documentation
├── docs/
│   ├── MCP_EVALUATION_GUIDE.md
│   ├── PHASE1_SETUP.md
│   └── RENDER_DEPLOYMENT.md
├── dataset/               # Source ZIP & extracted restaurants, dishes, and intents
├── render.yaml            # Render Web Service blueprint
├── ARCHITECTURE.md        # System architecture, diagrams, data model & trade-offs
├── AI_USAGE.md            # Transparent log of AI-assisted development & verification
└── README.md
```

---

## Implemented REST API Reference

All routes except `/`, `/health`, `/health/database`, `/api/auth/register`, and `/api/auth/login` enforce Bearer JWT authentication (`Authorization: Bearer <token>`) and strict user ownership (`user_id` derived exclusively from JWT `sub`).

### Health & Authentication & Profiles

| Method | Path | Auth | Description |
| :--- | :--- | :--- | :--- |
| `GET` | `/` | Public | Service metadata |
| `GET` | `/health` | Public | Application liveness status |
| `GET` | `/health/database` | Public | MongoDB Atlas ping connectivity check (`200` / `503`) |
| `POST` | `/api/auth/register` | Public | Create user + profile, return `UserResponse` and JWT (`mcp:tools` scope) |
| `POST` | `/api/auth/login` | Public | Verify password and issue JWT (`mcp:tools` scope) |
| `GET` | `/api/auth/me` | Bearer JWT | Return current authenticated user |
| `POST` | `/api/eval/token` | Public | Create a fresh isolated evaluation user & profile (`diet`, `allergens`, `city`, `budget`) and return `{"token": "..."}` valid for REST and `/mcp` |
| `GET` / `PUT` / `PATCH` | `/api/profile` | Bearer JWT | Read, replace, or partially update user `diet`, `allergens`, `budget`, `city`, `delivery_address`, `lat`, `lng` |
| `GET` / `PATCH` / `DELETE` | `/api/memory` | Bearer JWT | View, update, or clear learned AI preference memory (`agent_memories`) |

### Restaurants & Menus

| Method | Path | Auth | Description |
| :--- | :--- | :--- | :--- |
| `GET` | `/api/restaurants` | Public | Search/filter by `q`, `city`, `cuisine`, `min_rating`, `price_band`/`min_price_band`/`max_price_band`, `veg_only`, `is_open`, `max_eta`, `max_prep_minutes`, `max_distance_km`, `lat`/`lng`, `sort_by` (`rating`/`price_band`/`name`/`eta`/`distance`), `sort_order`, `page`, `page_size` |
| `GET` | `/api/restaurants/{restaurant_id}` | Public | Restaurant details, prep times (`min`/`max`/`avg`), `accepting_orders`, ETA |
| `GET` | `/api/restaurants/{restaurant_id}/availability` | Public | Open/closed status, dish counts (`veg`, `jain_friendly`), `unavailable_reason`, ETA |
| `GET` | `/api/restaurants/{restaurant_id}/menu` | Public | Filter menu by `q`, `veg_type`, `jain_friendly`, `min_price`/`max_price`, `max_prep_minutes`, spice range, `exclude_allergens`, sorting, pagination |
| `GET` | `/api/dishes/{dish_id}` | Public | Dish details, allergen list, and parent restaurant open status |

**ETA Calculation:** `prep_minutes` (rounded avg across dishes, default `20`) + `travel_minutes` (`max(5, round((distance_km / 25.0) * 60 + 5))` via Haversine when `lat`/`lng` provided, or `15` min `default_estimate`).

### Cart Management

| Method | Path | Auth | Description |
| :--- | :--- | :--- | :--- |
| `GET` | `/api/cart` | Bearer JWT | View user-owned cart with recalculated Decimal totals & `version` |
| `POST` | `/api/cart/items` | Bearer JWT | Add dish, increment, set exact `quantity` (`replace_quantity=true`), or atomically swap (`replace_cart=true`); enforces diet, declared allergens, and delivery-fee-inclusive budget (`422`), plus single open restaurant (`409`) |
| `PATCH` | `/api/cart/items/{dish_id}` | Bearer JWT | Update cart item quantity (`1`–`50`) and recalculate totals |
| `DELETE` | `/api/cart/items/{dish_id}` | Bearer JWT | Remove dish from cart (`404` if absent) |
| `DELETE` | `/api/cart` | Bearer JWT | Clear authenticated user's cart |

**Delivery Fee Policy:** Empty cart = `0.00` INR; non-empty cart = `DELIVERY_FEE_INR` (default `30.00` INR), waived to `0.00` INR when `subtotal >= FREE_DELIVERY_THRESHOLD_INR` (default `500.00` INR). Totals use `Decimal` (`ROUND_HALF_UP`).

### Order Preview, Placement, Tracking & Cancellation

| Method | Path | Auth | Description |
| :--- | :--- | :--- | :--- |
| `POST` | `/api/orders/preview` | Bearer JWT | Re-validate live prices, open status, diet/Jain/allergens/budget; issue `confirmation_id` (`10`-minute TTL, `requires_explicit_confirmation=true` if `grand_total > 2000.00`) |
| `POST` | `/api/orders` | Bearer JWT | Atomically consume `confirmation_id`, insert immutable order snapshot + history, conditionally clear cart |
| `GET` | `/api/orders` | Bearer JWT | Paginated user-owned order history (newest first) |
| `GET` | `/api/orders/{order_id}` | Bearer JWT | Retrieve user-owned order details and status timeline (`403` if owned by another user) |
| `GET` | `/api/orders/{order_id}/tracking` | Bearer JWT | Retrieve simulated tracking timeline (`PLACED → ACCEPTED → PREPARING → OUT_FOR_DELIVERY → DELIVERED`) |
| `GET` | `/api/orders/{order_id}/stream` | Bearer JWT | Subscribe to real-time SSE tracking updates (`event: tracking`) until terminal status (`DELIVERED` / `CANCELLED`) |
| `PATCH` | `/api/orders/{order_id}/status` | Bearer JWT | Advance valid simulated status transitions (`409` on invalid jumps or terminal orders) |
| `POST` | `/api/orders/{order_id}/cancel` | Bearer JWT | Cancel order when `PLACED` or `ACCEPTED` (`409` once `PREPARING`+ or terminal) |

### Gemini AI Agent (`/api/agent/*`)

| Method | Path | Auth | Description |
| :--- | :--- | :--- | :--- |
| `POST` | `/api/agent/chat` | Bearer JWT | Send natural-language message (`message`, optional `session_id`) to `gemini-3.5-flash-lite` orchestrator invoking `/mcp` tools |
| `POST` | `/api/agent/chat/stream` | Bearer JWT | Stream SSE events (`status`, `tool_start`, `tool_result`, `delta`, `done`, `error`) during a multi-turn Gemini + MCP conversation |
| `GET` | `/api/agent/sessions` | Bearer JWT | List user-owned conversation sessions |
| `GET` | `/api/agent/sessions/{session_id}` | Bearer JWT | Retrieve conversation history & tool-call trace (`403` cross-user, `404` missing) |
| `DELETE` | `/api/agent/sessions/{session_id}` | Bearer JWT | Delete user-owned session (`204 No Content`) |

---

## MCP Server Integration (`/mcp`)

FastMCP runs inside `backend/app/main.py` at `/mcp` (Streamable HTTP). Every tool call validates `Authorization: Bearer <jwt>` (`mcp:tools` scope), rejects unknown/spoofed arguments (`additionalProperties: false`), derives `user_id` strictly from JWT claims, and calls shared services in `backend/app/services/`.

| Tool Name | Key Arguments | Purpose & Guardrails |
| :--- | :--- | :--- |
| `search_restaurants` | `q`, `city`, `cuisine`, `min_rating`, `price_band`, `min_price_band`, `max_price_band`, `veg_only`, `is_open`, `max_eta`, `max_prep_minutes`, `max_distance_km`, `lat`, `lng`, `sort_by`, `sort_order`, `page`, `page_size` | Search/filter/paginate restaurants with live ETA, prep-time, distance filtering/sorting & regex-escaped queries |
| `get_menu` | `restaurant_id`, `q`, `veg_type`, `jain_friendly`, `min_price`, `max_price`, `max_prep_minutes`, `spice_level`, `min_spice_level`, `max_spice_level`, `exclude_allergens`, `sort_by`, `sort_order`, `page`, `page_size` | Explore restaurant dishes with dietary, prep-time & allergen filtering |
| `add_to_cart` | `dish_id`, `quantity` (`1`–`50`), optional `restaurant_id`, `replace_quantity`, `replace_cart` | Server-priced cart mutation/modification/swap enforcing diet, allergens, budget & single open restaurant |
| `view_cart` | *(none — derived from JWT)* | Return current cart line items, totals, and `version` |
| `preview_order` | optional `delivery_address`, `lat`, `lng` | Validate diet/Jain/allergens/budget and issue `confirmation_id` without placing an order |
| `place_order` | `confirmation_id`, `explicit_confirmed` (`bool`) | Atomically consume confirmation (`explicit_confirmed=True` required strictly above ₹2,000) |
| `track_order` | `order_id` | Return user-owned order and simulated `status_history` |
| `cancel_order` | `order_id`, optional `reason` | Cancel eligible `PLACED`/`ACCEPTED` orders (no refund support) |

See [docs/MCP_EVALUATION_GUIDE.md](docs/MCP_EVALUATION_GUIDE.md) for live `/mcp` evaluation against `https://twiggy-genie-backend-13qy.onrender.com/mcp` and [agent/README.md](agent/README.md) for detailed Gemini AI agent safety rules (`preview_order` before `place_order`, rejecting vague confirmations like `"looks good"`, prompt-injection sandboxing, and provider error mapping).

---

## Setup & Installation (Windows PowerShell)

For initial Phase 1 setup details and troubleshooting, see [docs/PHASE1_SETUP.md](docs/PHASE1_SETUP.md).

```powershell
# 1. Create and activate Python 3.11/3.12 virtual environment
python -m venv .venv
.\.venv\Scripts\Activate.ps1

# 2. Install backend dependencies
pip install -r backend\requirements.txt

# 3. Configure environment variables (never commit backend/.env)
Copy-Item backend\.env.example backend\.env
# Edit backend\.env to set MONGODB_URI, GEMINI_API_KEY, JWT_SECRET (GEMINI_MODEL defaults to gemini-3.5-flash-lite)

# 4. Import dataset into MongoDB Atlas & verify collections/counts
python backend\scripts\import_dataset.py
python backend\scripts\verify_database.py

# 5. Start the unified FastAPI + MCP (/mcp) + Agent backend locally
uvicorn app.main:app --app-dir backend --reload

# 6. Start the React frontend locally in a second terminal (optional)
cd frontend
Copy-Item .env.example .env
npm install
npm run dev
```

### Environment Configuration (`.env.example`)

Two template files document all configuration keys with safe placeholders (never commit real `.env` files—they remain gitignored, and neither `.env.example` file contains live credentials):

- **[`backend/.env.example`](backend/.env.example):**
  - **Server & URLs:** `APP_ENV` (`development` | `staging` | `production`), `HOST`, `PORT`, `LOG_LEVEL`, `PUBLIC_BASE_URL` (public backend HTTPS origin used for MCP metadata).
  - **Database:** `MONGODB_URI` (MongoDB Atlas `mongodb+srv://...` URI), `MONGODB_DATABASE` (`twiggy_genie`).
  - **AI Agent:** `GEMINI_API_KEY` (Google AI Studio secret), `GEMINI_MODEL` (default `gemini-3.5-flash-lite`), `AGENT_MAX_TOOL_ITERATIONS` (`1`–`20`, default `8`).
  - **Authentication & Security:** `JWT_SECRET` (`>= 32` random bytes required in production), `JWT_ALGORITHM` (`HS256`), `JWT_EXPIRE_MINUTES` (`1440`), `MCP_ALLOWED_HOSTS` (optional Host allowlist), `CORS_ORIGINS` (exact allowed frontend origins; wildcard `*` is rejected when `APP_ENV=production`).
  - **Commerce & Guardrail Policy:** `APP_CURRENCY` (`INR`), `DELIVERY_FEE_INR` (`30.0`), `FREE_DELIVERY_THRESHOLD_INR` (`500.0`), `MAX_CART_ITEM_QUANTITY` (`50`), `ORDER_CONFIRMATION_TTL_MINUTES` (`10`), `HIGH_VALUE_CONFIRMATION_THRESHOLD_INR` (`2000.0`).
- **[`frontend/.env.example`](frontend/.env.example):**
  - `VITE_API_BASE_URL` (points to `http://localhost:8000` locally or `https://twiggy-genie-backend-13qy.onrender.com` in Vercel) and `VITE_APP_NAME` (`Twiggy Genie`).

### Deployment Instructions

- **Backend + MCP (Render):** Deployed as a single Web Service from [`render.yaml`](render.yaml) (`pip install -r backend/requirements.txt`, start command below), with `APP_ENV=production`, `MONGODB_URI`, `GEMINI_API_KEY`, `JWT_SECRET`, `CORS_ORIGINS` (exact Vercel origin), and `PUBLIC_BASE_URL` set in Render Environment Variables:

```bash
uvicorn app.main:app --app-dir backend --host 0.0.0.0 --port $PORT
```

- **Frontend (Vercel):** Deployed separately on **Vercel** (`https://twiggy-genie-sigma-mauve.vercel.app`) with `Root Directory: frontend`, [`frontend/vercel.json`](frontend/vercel.json) SPA rewrites, `npm run build` (`dist/`), and `VITE_API_BASE_URL=https://twiggy-genie-backend-13qy.onrender.com`. See [docs/RENDER_DEPLOYMENT.md](docs/RENDER_DEPLOYMENT.md) and [frontend/README.md](frontend/README.md) for full checklists.

---

## Testing & Evaluation

Twiggy Genie separates isolated offline verification from live external service checks:

| Check Type | Command | What It Verifies & Latest Verified Result |
| :--- | :--- | :--- |
| **Automated Backend Suite** *(Isolated `InMemoryDatabase`)* | `.\.venv\Scripts\python.exe -m pytest backend\tests -v` | Covers auth/eval token (`eggetarian`), profiles/memory, restaurants (`max_eta`/`max_prep_minutes`/`max_distance_km`), menus, cart `replace_quantity`/`replace_cart` & diet/allergen/budget guardrails, order preview/placement/transactions/SSE, E2E & security, CORS, `/mcp`, and Gemini agent/streaming. Latest result: **`106 passed, 1 skipped`** (`test_agent_live_gemini_smoke`), `1` `StarletteDeprecationWarning`. |
| **Live Gemini Smoke Test** *(Opt-in external API + `InMemoryDatabase`)* | `$env:RUN_LIVE_GEMINI_TESTS="1"; .\.venv\Scripts\python.exe -m pytest backend\tests\test_agent.py -k live_gemini_smoke -v` | Exercises real `generativelanguage.googleapis.com` (`gemini-3.5-flash-lite`), Bearer JWT auth, and `/mcp` tool discovery without placing any real order. Latest result: **`1 passed, 14 deselected`**. |
| **Backend Guardrail Evaluator** *(Offline REST + `InMemoryDatabase`)* | `.\.venv\Scripts\python.exe backend\scripts\evaluate_backend_intents.py` | Evaluates deterministic backend/service guardrails against `intents.json`: **`34/34` (`100.0%`) backend-evaluated intents passed**, **`6` clarification intents** separated for the agent evaluator. |
| **M6 Agent Evaluator (Offline & `--live`)** *(Exercises `POST /api/eval/token` + `/api/agent/chat` + `/mcp`)* | `.\.venv\Scripts\python.exe backend\scripts\evaluate_agent.py` *(or `--live --limit 10`)* | Offline across `40` intents: **`40/40` (`100.0%`) Task Success, `0/40` (`0.0%`) Constraint Violations, `6/6` clarification, `2.85` avg tool calls (`114/114`), `879.2 ms` avg / `1313.7 ms` p95**. Live `--live --limit 10` sample (`gemini-3.5-flash-lite`): **`7/10` (`70.0%`) Task Success (`7/7` on non-rate-limited calls; intents 8–10 hit upstream `HTTP 429` quota errors), `0/10` (`0.0%`) Constraint Violations, `10/10` guardrails, `1/1 (100.0%)` clarification accuracy, `3.80` avg tool calls (`37/38`), `212,552` prompt / `2,218` completion tokens (`$0.022142`)**. |
| **Isolated MongoDB Atlas Check** *(Real Atlas DB + temp DB dropped)* | `.\.venv\Scripts\python.exe backend\scripts\verify_database.py` & `verify_atlas_integration.py` | `verify_database.py`: **PASS** (`120` restaurants, `3,000` dishes). `verify_atlas_integration.py`: **`7/7` passed** (unique indexes, 6-thread concurrent transactions, cancel race, temp DB dropped, production `twiggy_genie` untouched). |
| **External TCP Streamable HTTP MCP Client** *(Real `uvicorn` TCP server + `mcp` SDK)* | External Streamable HTTP client connecting to `http://127.0.0.1:<port>/mcp` | Verified all **`8/8` MCP tools**, `eggetarian` `/api/eval/token`, `max_distance_km`/`max_prep_minutes`, `replace_quantity`/`replace_cart`, order placement, and cross-user `403` isolation against Atlas (`PASS`). Desktop GUI clients (Claude Desktop, Cursor, MCP Inspector) were not separately tested. |
| **Frontend Production Build & Headless Chrome E2E** | `cd frontend; npm run build` | Vite bundle built cleanly (`✓ 2035 modules`, `17.71s`). Full-stack Chrome E2E passed all workflows (`A–H`: Auth, Discovery, Cart, StrictMode-safe OrderPreview, OrderPlacement, SSE Tracking/Cancel, live Gemini AI Chat + MCP + Live Cart panel, Profile isolation, `mobileOverflow: false`, `0` console/runtime errors). |

---

## Known Limitations

- **Live Deployment Status:** Both **Render** (`https://twiggy-genie-backend-13qy.onrender.com`, unified FastAPI + `/mcp` + Atlas) and **Vercel** (`https://twiggy-genie-sigma-mauve.vercel.app`, React SPA) are live and verified end-to-end (`frontend/scripts/verify_e2e_regression.mjs` + authenticated `mcp` SDK checks against `/mcp`). Render free-tier containers may sleep after inactivity (~30–50s cold start).
- **Simulated Order Tracking:** Order status updates use persisted database transitions pushed via SSE (`simulated_tracking: true`), not real courier GPS telemetry.
- **No Payments / Refunds:** Checkout confirmations authorize simulated orders; payment gateways and refund processing are not implemented (`refund_supported: false`).
- **Live LLM Variability:** Live Gemini (`gemini-3.5-flash-lite`) occasionally exhibits upstream `503` capacity spikes (mitigated with 3-attempt backoff retries) and may under-account for the ₹30 delivery fee on in-chat natural-language spend caps unless set in `profile.budget`.

---

## AI Usage & Documentation

Twiggy Genie uses **Google Gemini (`gemini-3.5-flash-lite`)** at runtime for natural-language ordering over `/mcp` (plus conversation SSE streaming and `agent_memories` preference memory) and was built with **Antigravity / Gemini AI coding assistance** under human architectural, security, guardrail, and test review. Full details are recorded in [AI_USAGE.md](AI_USAGE.md).

- [MCP Evaluation Guide](docs/MCP_EVALUATION_GUIDE.md)
- [AI Usage Log](AI_USAGE.md)
- [System Architecture](ARCHITECTURE.md)
- [Gemini AI Agent Documentation](agent/README.md)
- [Phase 1 Setup Guide](docs/PHASE1_SETUP.md)
- [Render Backend Deployment Guide](docs/RENDER_DEPLOYMENT.md)
- [Frontend Deployment & Setup](frontend/README.md)
- [Render Blueprint](render.yaml)
- [Environment Template](backend/.env.example)
