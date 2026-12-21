# Twiggy Genie

**Twiggy Genie** is an AI-powered food ordering application built with a unified FastAPI + MCP backend, MongoDB Atlas, Gemini AI, and a React frontend.

---

## Project Status

- **Phase 1 (Complete)**: Project scaffolding, `.venv`, MongoDB Atlas connection (`twiggy_genie`), safe dataset ZIP extraction, idempotent import (`120` restaurants, `3000` dishes), verification script, and health endpoints (`/`, `/health`, `/health/database`).
- **Phase 2 — Module 2.1 (Complete)**: Authentication (`POST /api/auth/register`, `POST /api/auth/login`, `GET /api/auth/me`) and user-scoped profile management (`GET /api/profile`, `PUT /api/profile`, `PATCH /api/profile`).
- **Phase 2 — Module 2.2 (Complete)**: Restaurant search, filtering, availability, and delivery ETA APIs (`GET /api/restaurants`, `GET /api/restaurants/{restaurant_id}`, `GET /api/restaurants/{restaurant_id}/availability`).
- **Phase 2 — Module 2.3 (Complete)**: Menu and dish APIs (`GET /api/restaurants/{restaurant_id}/menu`, `GET /api/dishes/{dish_id}`) with veg type, Jain-friendly, price, spice level, and allergen exclusion filters.
- **Upcoming**: Phase 2 Modules 2.4–2.7 (cart, order preview/confirmation, order placement/tracking, full integration testing), Phase 3 (`/mcp` server & Gemini AI agent), and React frontend.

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

# 5. Run unified FastAPI server locally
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
