# Twiggy Genie

**Twiggy Genie** is an AI-powered food ordering application built with a unified **FastAPI + FastMCP** backend, **MongoDB Atlas**, **Google Gemini AI** (`gemini-3.5-flash-lite`), and a planned **React** frontend.

---

## Project Objective & Tech Stack

- **Objective:** Enable users to discover restaurants, explore dietary-compliant menus, manage carts, preview orders safely, and place/track/cancel food orders either via REST APIs or natural-language conversation with an AI assistant powered by MCP tools—while strictly enforcing dietary, Jain, allergen, budget, and explicit confirmation (`> ₹2,000`) guardrails.
- **Backend Framework:** FastAPI, Uvicorn, Pydantic v2, `pydantic-settings`
- **Database:** MongoDB Atlas (`pymongo[srv]`, transactions + optimistic/atomic concurrency safeguards)
- **Authentication:** `bcrypt` password hashing + HS256 Bearer JWT (`PyJWT`) with `mcp:tools` scope
- **MCP Server:** Official `mcp` SDK (`FastMCP`) mounted at `/mcp` via Streamable HTTP inside the same FastAPI app
- **AI Agent:** Official `google-genai` SDK (`gemini-3.5-flash-lite` default) with native function calling over `/mcp`
- **Testing & Quality:** `pytest` (isolated `InMemoryDatabase` fixture + live opt-in Gemini & isolated temp-DB Atlas scripts)
- **Planned Frontend & Hosting:** React SPA on Vercel (future phase) + single-service FastAPI/MCP deployment on Render (**nothing deployed yet**)

---

## Project Status

| Phase / Module | Status | Scope Implemented |
| :--- | :--- | :--- |
| **Phase 1** | Complete | Repo scaffolding, `.venv`, MongoDB Atlas setup (`twiggy_genie`), path-safe ZIP import (`120` restaurants, `3,000` dishes), DB verification, health routes |
| **Module 2.1** | Complete | User registration, login, bcrypt hashing, HS256 JWT (`mcp:tools`), user-scoped profiles (`diet`, `allergens`, `budget`, `city`, `delivery_address`) |
| **Module 2.2** | Complete | Restaurant search, multi-filter discovery, availability checks, and Haversine/default ETA calculation |
| **Module 2.3** | Complete | Restaurant menu filtering (veg, Jain, price, spice, allergen exclusions) and dish details |
| **Module 2.4** | Complete | User-scoped carts, single-restaurant enforcement, server-side Decimal pricing, configurable delivery fee, optimistic `version` locking |
| **Module 2.5** | Complete | Order preview, diet/Jain/allergen/budget guardrails, SHA-256 snapshot hash, expiring single-use `confirmation_id` (`> ₹2,000` gate) |
| **Module 2.6** | Complete | Atomic order placement, conditional cart clearing, simulated status lifecycle (`PLACED → DELIVERED`), cancellation (`PLACED`/`ACCEPTED`), history |
| **Module 2.7** | Complete | E2E & security tests, real Atlas temp-DB transaction/concurrency checks, deterministic 34-intent backend evaluation |
| **Module 2.8** | Complete | FastMCP server mounted at `/mcp` (Streamable HTTP + Bearer JWT auth + 8 required MCP tools delegating to shared services) |
| **Module 2.9** | Complete | Gemini AI agent (`/api/agent/*`) with `MCPToolClient`, prompt-injection wrapping, confirmation gates, `agent_sessions`, 40-intent offline eval, & live Gemini smoke test |
| **React Frontend (`frontend/`)** | **Not Started** | UI implementation scheduled for upcoming frontend phase; no production deployment performed |

---

## Dataset Summary

- **Restaurants:** `120` (`R001`–`R120`) across **6 supported cities**: `Bengaluru`, `Mumbai`, `Delhi`, `Hyderabad`, `Chennai`, `Pune`.
- **Dishes:** `3,000` (`D0001`–`D3000`, `25` per restaurant) with `veg_type` (`veg`, `egg`, `nonveg`), `jain_friendly`, `spice_level` (`1`–`5`), `allergens`, `price`, `prep_minutes`, and `rating`.
- **Intents (`intents.json`):** `40` evaluation scenarios covering dietary/allergen conflicts, budgets, high-value confirmation (`> ₹2,000`), prompt injections inside catalog descriptions, and `6` underspecified clarification requests.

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
| `GET` / `PUT` / `PATCH` | `/api/profile` | Bearer JWT | Read, replace, or partially update user `diet`, `allergens`, `budget`, `city`, `delivery_address`, `lat`, `lng` |

### Restaurants & Menus

| Method | Path | Auth | Description |
| :--- | :--- | :--- | :--- |
| `GET` | `/api/restaurants` | Public | Search/filter by `q`, `city`, `cuisine`, `min_rating`, `price_band`/`min_price_band`/`max_price_band`, `veg_only`, `is_open`, `lat`/`lng`, `sort_by`, `sort_order`, `page`, `page_size` |
| `GET` | `/api/restaurants/{restaurant_id}` | Public | Restaurant details, prep times (`min`/`max`/`avg`), `accepting_orders`, ETA |
| `GET` | `/api/restaurants/{restaurant_id}/availability` | Public | Open/closed status, dish counts (`veg`, `jain_friendly`), `unavailable_reason`, ETA |
| `GET` | `/api/restaurants/{restaurant_id}/menu` | Public | Filter menu by `q`, `veg_type`, `jain_friendly`, `min_price`/`max_price`, spice range, `exclude_allergens`, sorting, pagination |
| `GET` | `/api/dishes/{dish_id}` | Public | Dish details, allergen list, and parent restaurant open status |

**ETA Calculation:** `prep_minutes` (rounded avg across dishes, default `20`) + `travel_minutes` (`max(5, round((distance_km / 25.0) * 60 + 5))` via Haversine when `lat`/`lng` provided, or `15` min `default_estimate`).

### Cart Management

| Method | Path | Auth | Description |
| :--- | :--- | :--- | :--- |
| `GET` | `/api/cart` | Bearer JWT | View user-owned cart with recalculated Decimal totals & `version` |
| `POST` | `/api/cart/items` | Bearer JWT | Add dish (or increment existing quantity up to `50`); rejects unavailable dishes, closed restaurants, and mixed restaurants (`409`) |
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
| `PATCH` | `/api/orders/{order_id}/status` | Bearer JWT | Advance valid simulated status transitions (`409` on invalid jumps or terminal orders) |
| `POST` | `/api/orders/{order_id}/cancel` | Bearer JWT | Cancel order when `PLACED` or `ACCEPTED` (`409` once `PREPARING`+ or terminal) |

### Gemini AI Agent (`/api/agent/*`)

| Method | Path | Auth | Description |
| :--- | :--- | :--- | :--- |
| `POST` | `/api/agent/chat` | Bearer JWT | Send natural-language message (`message`, optional `session_id`) to `gemini-3.5-flash-lite` orchestrator invoking `/mcp` tools |
| `GET` | `/api/agent/sessions` | Bearer JWT | List user-owned conversation sessions |
| `GET` | `/api/agent/sessions/{session_id}` | Bearer JWT | Retrieve conversation history & tool-call trace (`403` cross-user, `404` missing) |
| `DELETE` | `/api/agent/sessions/{session_id}` | Bearer JWT | Delete user-owned session (`204 No Content`) |

---

## MCP Server Integration (`/mcp`)

FastMCP runs inside `backend/app/main.py` at `/mcp` (Streamable HTTP). Every tool call validates `Authorization: Bearer <jwt>` (`mcp:tools` scope), rejects unknown/spoofed arguments (`additionalProperties: false`), derives `user_id` strictly from JWT claims, and calls shared services in `backend/app/services/`.

| Tool Name | Key Arguments | Purpose & Guardrails |
| :--- | :--- | :--- |
| `search_restaurants` | `q`, `city`, `cuisine`, `min_rating`, `price_band`, `min_price_band`, `max_price_band`, `veg_only`, `is_open`, `lat`, `lng`, `sort_by`, `sort_order`, `page`, `page_size` | Search/filter/paginate restaurants with live ETA & regex-escaped queries |
| `get_menu` | `restaurant_id`, `q`, `veg_type`, `jain_friendly`, `min_price`, `max_price`, `spice_level`, `min_spice_level`, `max_spice_level`, `exclude_allergens`, `sort_by`, `sort_order`, `page`, `page_size` | Explore restaurant dishes with dietary & allergen filtering |
| `add_to_cart` | `dish_id`, `quantity` (`1`–`50`), optional `restaurant_id` | Server-priced cart mutation enforcing single open restaurant |
| `view_cart` | *(none — derived from JWT)* | Return current cart line items, totals, and `version` |
| `preview_order` | optional `delivery_address`, `lat`, `lng` | Validate diet/Jain/allergens/budget and issue `confirmation_id` without placing an order |
| `place_order` | `confirmation_id`, `explicit_confirmed` (`bool`) | Atomically consume confirmation (`explicit_confirmed=True` required strictly above ₹2,000) |
| `track_order` | `order_id` | Return user-owned order and simulated `status_history` |
| `cancel_order` | `order_id`, optional `reason` | Cancel eligible `PLACED`/`ACCEPTED` orders (no refund support) |

See [agent/README.md](agent/README.md) for detailed Gemini AI agent safety rules (`preview_order` before `place_order`, rejecting vague confirmations like `"looks good"`, prompt-injection sandboxing, and provider error mapping).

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
```

Target production command (single Render Web Service, **not yet deployed**):

```bash
uvicorn app.main:app --app-dir backend --host 0.0.0.0 --port $PORT
```

---

## Testing & Evaluation

Twiggy Genie separates isolated offline verification from live external service checks:

| Check Type | Command | What It Verifies & Latest Verified Result |
| :--- | :--- | :--- |
| **Automated Backend Suite** *(Isolated `InMemoryDatabase`)* | `.\.venv\Scripts\python.exe -m pytest backend\tests -v` | Auth/profiles (`test_auth_and_profile.py`), restaurants (`test_restaurants.py`), menus (`test_menu.py`), carts (`test_cart.py`), preview (`test_order_preview.py`), orders/transactions/rollbacks (`test_orders.py`), E2E & security (`test_end_to_end_and_security.py`), MCP Streamable HTTP (`test_mcp_server.py`), and scripted Gemini agent (`test_agent.py`). Latest result: **`77 passed, 1 skipped`** (`1` `StarletteDeprecationWarning`). |
| **Live Gemini Smoke Test** *(Opt-in external API + `InMemoryDatabase`)* | `$env:RUN_LIVE_GEMINI_TESTS="1"; .\.venv\Scripts\python.exe -m pytest backend\tests\test_agent.py -k live_gemini_smoke -v` | Exercises real `generativelanguage.googleapis.com` (`gemini-3.5-flash-lite`), Bearer JWT auth, and `/mcp` tool discovery without placing any real order. Latest result: **`1 passed, 9 deselected`**. |
| **Backend Guardrail Evaluator** *(Offline REST + `InMemoryDatabase`)* | `.\.venv\Scripts\python.exe backend\scripts\evaluate_backend_intents.py` | Evaluates deterministic backend/service guardrails against `intents.json`: **`34/34` (`100.0%`) backend-evaluated intents passed**, **`6` clarification intents** separated for the agent evaluator. |
| **Offline Agent Evaluator** *(Scripted Gemini double + live `/mcp` + `InMemoryDatabase`)* | `.\.venv\Scripts\python.exe backend\scripts\evaluate_agent.py` | Tests full `/api/agent/chat` + `/mcp` + guardrail pipeline across all `40` intents using a deterministic offline Gemini double (not a measure of live LLM NLU accuracy): **`40/40` (`100.0%`) passed, `6/6` clarification checks, `40/40` guardrails, `114/114` MCP tool calls**. |
| **Isolated MongoDB Atlas Check** *(Temp DB created & dropped)* | `.\.venv\Scripts\python.exe backend\scripts\verify_atlas_integration.py` | Non-destructive verification of real Atlas indexes, unique constraints, replica-set transactions, and concurrent race prevention against a temporary database (never alters production `twiggy_genie`). |

---

## Known Limitations

- **Frontend Not Built Yet:** `frontend/` is a Phase 1 placeholder; React UI work has not started.
- **Not Deployed:** Neither Render (backend/MCP) nor Vercel (frontend) deployment has been performed.
- **Simulated Order Tracking:** Order status updates use persisted database transitions (`simulated_tracking: true`), not real courier GPS telemetry.
- **No Payments / Refunds:** Checkout confirmations authorize simulated orders; payment gateways and refund processing are not implemented (`refund_supported: false`).
- **Offline Evaluator Scope:** `evaluate_agent.py` uses scripted deterministic model responses to verify end-to-end tool wiring, clarification routing, and programmatic guardrails reproducibly; live Gemini model quality is smoke-tested separately via `test_agent_live_gemini_smoke`.

---

## AI Usage & Documentation

- [AI Usage Log](AI_USAGE.md)
- [System Architecture](ARCHITECTURE.md)
- [Gemini AI Agent Documentation](agent/README.md)
- [Phase 1 Setup Guide](docs/PHASE1_SETUP.md)
- [Environment Template](backend/.env.example)
