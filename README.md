# Twiggy Genie

**Twiggy Genie** is an AI-powered food ordering application built with a unified FastAPI + MCP backend, MongoDB Atlas, Gemini AI, and a React frontend.

---

## Project Status

- **Phase 1 (Complete)**: Project scaffolding, `.venv`, MongoDB Atlas connection (`twiggy_genie`), safe dataset ZIP extraction, idempotent import (`120` restaurants, `3000` dishes), verification script, and health endpoints (`/`, `/health`, `/health/database`).
- **Phase 2 — Module 2.1 (Complete)**: Authentication (`POST /api/auth/register`, `POST /api/auth/login`, `GET /api/auth/me`) and user-scoped profile management (`GET /api/profile`, `PUT /api/profile`, `PATCH /api/profile`).
- **Phase 2 — Module 2.2 (Complete)**: Restaurant search, filtering, availability, and delivery ETA APIs (`GET /api/restaurants`, `GET /api/restaurants/{restaurant_id}`, `GET /api/restaurants/{restaurant_id}/availability`).
- **Phase 2 — Module 2.3 (Complete)**: Menu and dish APIs (`GET /api/restaurants/{restaurant_id}/menu`, `GET /api/dishes/{dish_id}`) with veg type, Jain-friendly, price, spice level, and allergen exclusion filters.
- **Phase 2 — Module 2.4 (Complete)**: User-scoped cart management APIs (`GET /api/cart`, `POST /api/cart/items`, `PATCH /api/cart/items/{dish_id}`, `DELETE /api/cart/items/{dish_id}`, `DELETE /api/cart`) with single-restaurant enforcement and decimal-safe pricing.
- **Phase 2 — Module 2.5 (Complete)**: Order preview and confirmation workflow (`POST /api/orders/preview`) with dietary/allergen/budget guardrails and single-use expiring `confirmation_id` tokens (explicit confirmation required strictly above ₹2,000).
- **Phase 2 — Module 2.6 (Complete)**: Order placement, simulated tracking, cancellation, and history APIs (`POST /api/orders`, `GET /api/orders`, `GET /api/orders/{order_id}`, `GET /api/orders/{order_id}/tracking`, `PATCH /api/orders/{order_id}/status`, `POST /api/orders/{order_id}/cancel`).
- **Phase 2 — Module 2.7 (Complete)**: Comprehensive backend testing & validation (E2E REST, security, isolated MongoDB Atlas integration & concurrency, and dataset intent guardrail evaluation).
- **Phase 2 — Module 2.8 (Complete)**: Unified FastMCP server mounted at `/mcp` over Streamable HTTP with Bearer JWT authentication, concurrency-safe user context propagation, and all 8 required MCP tools (`search_restaurants`, `get_menu`, `add_to_cart`, `view_cart`, `preview_order`, `place_order`, `track_order`, `cancel_order`).
- **Upcoming**: Gemini AI agent (`agent/`) and React frontend (`frontend/`).

---

## Module 2.2: Restaurant APIs

### Endpoints

| Method | Path | Description |
| :--- | :--- | :--- |
| `GET` | `/api/restaurants` | Search, filter, sort, and paginate restaurants with veg availability and ETA |
| `GET` | `/api/restaurants/{restaurant_id}` | Restaurant details, prep-time summary, veg/Jain dish counts, and ETA |
| `GET` | `/api/restaurants/{restaurant_id}/availability` | Open/closed status, `accepting_orders`, dish availability, and ETA breakdown |

### Query Parameters (`GET /api/restaurants`)

- `q`: Case-insensitive escaped keyword search across `name`, `cuisine`, `city`, and `description`
- `city`: Exact case-insensitive city filter
- `cuisine`: Exact case-insensitive cuisine filter
- `min_rating`: Minimum rating (`0.0` to `5.0`)
- `price_band`: Exact price band (`1` to `4`)
- `min_price_band` / `max_price_band`: Inclusive price-band range (`1` to `4`, cannot be combined with `price_band`)
- `veg_only`: `true` (restaurants with at least 1 `veg` dish) or `false`
- `is_open`: Filter by restaurant open/closed status (`true` / `false`)
- `lat` & `lng`: User coordinates (must be supplied together) for distance-based ETA
- `sort_by`: `rating` (default), `price_band`, `name`, or `eta`
- `sort_order`: `desc` (default) or `asc`
- `page` (`>= 1`, default `1`) & `page_size` (`1`–`100`, default `20`)

### Response Schemas

- `RestaurantListResponse`: `{ items: RestaurantSummary[], total, page, page_size, total_pages }`
- `RestaurantDetailResponse`: `RestaurantSummary` + `{ min_prep_minutes, max_prep_minutes, avg_prep_minutes, accepting_orders }`
- `RestaurantAvailabilityResponse`: `{ restaurant_id, name, is_open, accepting_orders, open_hours, total_dishes, veg_dish_count, jain_friendly_count, has_veg, eta, unavailable_reason }`
- `ETAInfo`: `{ prep_minutes, travel_minutes, distance_km, eta_minutes, eta_basis }`

### ETA Calculation Logic

- **Preparation time (`prep_minutes`)**: Rounded average `prep_minutes` across the restaurant's dishes (defaults to `20` minutes if a restaurant has no dishes).
- **Distance-based (`lat` and `lng` provided)**: Great-circle distance (`distance_km`) via the Haversine formula, `travel_minutes = max(5, round((distance_km / 25.0) * 60 + 5))`, `eta_basis = "distance_based"`.
- **Default estimate (no coordinates)**: `distance_km = null`, `travel_minutes = 15`, `eta_basis = "default_estimate"`.
- **Total ETA**: `eta_minutes = prep_minutes + travel_minutes`.

---

## Module 2.3: Menu APIs

### Endpoints

| Method | Path | Description |
| :--- | :--- | :--- |
| `GET` | `/api/restaurants/{restaurant_id}/menu` | Retrieve, filter, sort, and paginate a restaurant's menu |
| `GET` | `/api/dishes/{dish_id}` | Retrieve dish details, allergen info, and parent restaurant status |

### Query Parameters (`GET /api/restaurants/{restaurant_id}/menu`)

- `q`: Case-insensitive escaped keyword search on dish `name`
- `veg_type`: `veg`, `egg`, or `nonveg`
- `jain_friendly`: `true` or `false`
- `min_price` / `max_price`: Inclusive price range in rupees (`>= 0`)
- `spice_level` or `min_spice_level` / `max_spice_level`: Spice level (`0` to `5`)
- `exclude_allergens`: Comma-separated or repeated allergen names to exclude (e.g., `peanut,dairy`)
- `sort_by`: `rating` (default), `price`, `spice_level`, `prep_minutes`, or `name`
- `sort_order`: `desc` (default) or `asc`
- `page` (`>= 1`, default `1`) & `page_size` (`1`–`100`, default `25`)

---

## Module 2.4: Cart Management APIs

All cart endpoints require `Authorization: Bearer <token>` and are strictly scoped to the authenticated user.

### Endpoints

| Method | Path | Description |
| :--- | :--- | :--- |
| `GET` | `/api/cart` | View the authenticated user's cart with recalculated totals |
| `POST` | `/api/cart/items` | Add a dish (or increment quantity if already present) |
| `PATCH` | `/api/cart/items/{dish_id}` | Update quantity of an existing cart item (`1`–`50`) |
| `DELETE` | `/api/cart/items/{dish_id}` | Remove an item from the cart and recalculate totals |
| `DELETE` | `/api/cart` | Clear all items from the authenticated user's cart |

### Cart Business Rules & Pricing

- **Ownership & Isolation**: Each user has at most one cart (`carts.user_id` unique index); cross-user access is blocked.
- **Single-Restaurant Rule**: A cart can hold items from only one open restaurant at a time. Adding from another restaurant returns `409 Conflict` prompting the user to clear the cart first.
- **Duplicate Dish Rule**: Adding a dish already in the cart increments its quantity (up to `MAX_CART_ITEM_QUANTITY=50`).
- **Server-Side Decimal Pricing**: Prices are always read from MongoDB `dishes` using `Decimal` (`ROUND_HALF_UP` to 2 decimal places). Client-supplied price fields are rejected.
- **Delivery Fee Policy (Configurable)**: Empty carts have `0.00` delivery fee. Non-empty carts use `DELIVERY_FEE_INR` (default `30.00` INR) unless `subtotal >= FREE_DELIVERY_THRESHOLD_INR` (default `500.00` INR), in which case delivery is `0.00` INR. Currency defaults to `INR`.

---

## Module 2.5: Order Preview & Confirmation

### Endpoint

| Method | Path | Description |
| :--- | :--- | :--- |
| `POST` | `/api/orders/preview` | Validate cart, diet, allergens, and budget; compute totals & ETA; issue a single-use `confirmation_id` without placing an order |

### Guardrails & Confirmation Rules

- **Diet & Allergens**: Validates every cart item against the user's `user_profiles` (`veg`, `egg`, `nonveg`, `jain`, and `allergens`) using live MongoDB dish records. Missing/uncertain `allergens` data is rejected conservatively when the user has allergen restrictions. Conflicting previews are rejected (`422`) without modifying the cart.
- **Budget**: When `profile.budget` is configured, previews whose server-calculated `grand_total > budget` are rejected (`422`) showing both totals. No default budget is invented if unset.
- **₹2,000 Confirmation Gate**: `requires_explicit_confirmation` is `true` only when `grand_total > 2000.00` (`false` when `<= 2000.00`, including exactly `2000.00`).
- **Confirmation ID Lifecycle**: Cryptographically random (`CONF_...`), stored server-side in `order_confirmations`, bound to `user_id`, `cart_id`, `cart_version`, and SHA-256 `snapshot_hash`, single-use (consumed atomically via `find_one_and_update`), expires after `ORDER_CONFIRMATION_TTL_MINUTES` (default `10` minutes), and automatically invalidated if the cart or dish prices change.

---

## Module 2.6: Order Placement, Tracking & Cancellation

All order endpoints require `Authorization: Bearer <token>` and enforce user ownership.

### Endpoints

| Method | Path | Description |
| :--- | :--- | :--- |
| `POST` | `/api/orders` | Atomically consume `confirmation_id`, persist immutable order snapshot, and conditionally clear matching cart |
| `GET` | `/api/orders` | Paginated order history for the authenticated user (newest first) |
| `GET` | `/api/orders/{order_id}` | Retrieve user-owned order snapshot and persisted status timeline |
| `GET` | `/api/orders/{order_id}/tracking` | Retrieve persisted order tracking details and status timeline |
| `PATCH` | `/api/orders/{order_id}/status` | Advance order through valid simulated lifecycle transitions |
| `POST` | `/api/orders/{order_id}/cancel` | Cancel an eligible order (`PLACED` or `ACCEPTED`) |

### Order Lifecycle, Cancellation & Limitations

- **Status Lifecycle**: `PLACED → ACCEPTED → PREPARING → OUT_FOR_DELIVERY → DELIVERED` (invalid jumps or updates to terminal `DELIVERED`/`CANCELLED` orders return `409 Conflict`).
- **Consistency Strategy**: Multi-collection order placement, status transitions, and cancellations run inside a MongoDB `ClientSession` transaction when connected to a replica-set deployment (such as MongoDB Atlas), and fall back to compensating rollbacks with atomic `find_one_and_update` checks on standalone/in-memory databases so `orders` and `order_status_history` do not silently diverge.
- **Cancellation Rules**: Orders can be cancelled only while `PLACED` or `ACCEPTED`. Cancellation once `PREPARING`, `OUT_FOR_DELIVERY`, `DELIVERED`, or already `CANCELLED` is rejected (`409 Conflict`).
- **Tracking Limitation**: Tracking uses persisted `orders` and `order_status_history` transitions (`simulated_tracking: true`); live GPS/courier telemetry is not implemented.
- **Refund Limitation**: Payment gateway integration and refund processing are **not supported** (`refund_supported: false`).

---

## Module 2.8: MCP Server Integration (`/mcp`)

The MCP server runs inside the same FastAPI process using **FastMCP** and **Streamable HTTP** transport at `/mcp`.

### Authentication & Client Configuration

- Every request to `/mcp` requires `Authorization: Bearer <jwt_token>` issued by `POST /api/auth/login` or `POST /api/auth/register`.
- Missing, invalid, or expired tokens return `401 Unauthorized` (`WWW-Authenticate: Bearer`).
- `user_id` is derived strictly from the validated JWT `sub` claim in per-request `ContextVar` state (`get_access_token()`), never accepted from tool arguments (`additionalProperties: false` on all tool schemas).

Example MCP client connection settings:

```json
{
  "url": "http://127.0.0.1:8000/mcp",
  "transport": "streamable-http",
  "headers": {
    "Authorization": "Bearer <YOUR_JWT_ACCESS_TOKEN>"
  }
}
```

### Implemented MCP Tools (8)

| Tool | Shared Service | Purpose |
| :--- | :--- | :--- |
| `search_restaurants` | `restaurant_service.list_restaurants` | Search/filter restaurants by city, cuisine, rating, price band, veg availability, open status, sorting, and pagination |
| `get_menu` | `menu_service.get_restaurant_menu` | Retrieve/filter restaurant menu by veg type, Jain-friendly, price range, spice level, and excluded allergens |
| `add_to_cart` | `cart_service.add_item_to_cart` | Add dish with server-side pricing, single-restaurant rule, and optimistic cart versioning |
| `view_cart` | `cart_service.get_cart` | Return cart items, restaurant info, subtotal, delivery fee, grand total, and cart `version` |
| `preview_order` | `order_service.generate_order_preview` | Enforce diet/allergen/budget guardrails and issue expiring single-use `confirmation_id` (`> ₹2,000` explicit confirmation gate) |
| `place_order` | `order_service.place_order` | Atomically consume `confirmation_id`, persist immutable order, and conditionally clear cart |
| `track_order` | `order_service.get_order_tracking` | Return user-owned order and persisted simulated `status_history` |
| `cancel_order` | `order_service.cancel_order` | Cancel eligible (`PLACED` / `ACCEPTED`) user-owned orders (refunds not supported) |

- **Error Handling & Security**: Service errors (`NotFoundError`, `ConflictError`, `ValidationServiceError`, `ForbiddenError`, `ServiceError`) map to safe MCP `ToolError` messages without exposing raw MongoDB exceptions, credentials, or stack traces. Restaurant and dish descriptions are returned strictly as untrusted data.

---

## Module 2.9: Gemini AI Agent Integration (`/api/agent/*`)

The conversational ordering agent runs inside the same FastAPI backend (`backend/app/agent/`) using the official Google GenAI SDK (`google-genai`) with native function calling over the authenticated Streamable HTTP MCP server (`/mcp`).

### Agent REST Endpoints (Bearer JWT Required)

| Method | Path | Purpose |
| :--- | :--- | :--- |
| `POST` | `/api/agent/chat` | Multi-turn conversational turn invoking MCP tools via Gemini |
| `GET` | `/api/agent/sessions` | List conversation sessions owned by the authenticated user |
| `GET` | `/api/agent/sessions/{session_id}` | Retrieve message history and tool trace for one user-owned session |
| `DELETE` | `/api/agent/sessions/{session_id}` | Delete a user-owned conversation session |

### Environment Variables

- `GEMINI_API_KEY`: Google Gemini API key (configured locally in `backend/.env`; never committed).
- `GEMINI_MODEL`: Target Gemini model (defaults to `gemini-3.5-flash-lite`).
- `AGENT_MAX_TOOL_ITERATIONS`: Maximum native tool-calling iterations per turn (defaults to `8`).

### Safety & Confirmation Guardrails

- **Preview-Before-Place**: `place_order` cannot run without a prior `preview_order` turn and is blocked programmatically in the same turn as `preview_order`.
- **Explicit Confirmation**: Vague affirmations such as `"looks good"`, `"ok"`, or `"sounds good"` are rejected; explicit authorization is required before calling `place_order`.
- **High-Value Gate (`> ₹2,000`)**: Orders strictly above ₹2,000 require `explicit_confirmed=true` and explicit confirmation.
- **Diet, Jain, Allergen & Budget Rules**: User profile constraints and backend MCP validations cannot be bypassed.
- **Prompt Injection Defense & User Isolation**: Untrusted restaurant/dish text is sanitized and wrapped with a data boundary; `user_id` is derived strictly from the validated Bearer JWT (`user_id` tool arguments are blocked), and raw JWTs are never stored in session history or sent to Gemini.

---

## Quick Start & Testing (Windows PowerShell)

```powershell
# 1. Activate virtual environment
.\.venv\Scripts\Activate.ps1

# 2. Install backend dependencies
pip install -r backend\requirements.txt

# 3. Verify database connectivity and imported data
python backend\scripts\verify_database.py

# 4. Run automated backend tests (isolated in-memory DB fixtures)
.\.venv\Scripts\python.exe -m pytest backend\tests -v

# 5. Run isolated MongoDB Atlas integration & concurrency verification (uses temp DB, drops after)
.\.venv\Scripts\python.exe backend\scripts\verify_atlas_integration.py

# 6. Run backend dataset intent guardrail evaluation (34 backend-evaluable of 40 intents)
.\.venv\Scripts\python.exe backend\scripts\evaluate_backend_intents.py

# 7. Run offline conversational AI agent evaluation across all 40 intents (scripted Gemini double + real /mcp)
.\.venv\Scripts\python.exe backend\scripts\evaluate_agent.py

# 8. Run unified FastAPI server locally
uvicorn app.main:app --app-dir backend --reload
```

Target production command (single Render Web Service):

```bash
uvicorn app.main:app --app-dir backend --host 0.0.0.0 --port $PORT
```

---

## Documentation

- [Phase 1 Setup Guide](docs/PHASE1_SETUP.md)
- [Intended System Architecture](ARCHITECTURE.md)
