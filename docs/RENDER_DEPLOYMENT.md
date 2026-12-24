# Twiggy Genie — Backend Deployment Guide (Render)

This guide covers deploying the unified **FastAPI + FastMCP (`/mcp`) + Gemini AI Agent** backend (`backend/`) as a single **Render Web Service**, backed by **MongoDB Atlas** and paired with the separate **React** SPA (`frontend/`) for **Vercel**.

---

## Render Service Configuration

Twiggy Genie can be deployed either via [`render.yaml`](../render.yaml) (Blueprint) or manually as a Render **Web Service**:

| Setting | Recommended Value (Repo Root) | Alternative Value (`Root Directory = backend`) |
| :--- | :--- | :--- |
| **Service Type** | Web Service | Web Service |
| **Repository** | `https://github.com/narevignesh/twiggy-genie` | `https://github.com/narevignesh/twiggy-genie` |
| **Branch** | `main` | `main` |
| **Runtime** | Python (`3.11.9` via `PYTHON_VERSION`) | Python (`3.11.9` via `PYTHON_VERSION`) |
| **Root Directory** | *(blank / repository root)* | `backend` |
| **Build Command** | `pip install -r backend/requirements.txt` | `pip install -r requirements.txt` |
| **Start Command** | `uvicorn app.main:app --app-dir backend --host 0.0.0.0 --port $PORT` | `uvicorn app.main:app --host 0.0.0.0 --port $PORT` |
| **Health Check Path** | `/health` | `/health` |

> **Notes:**
> - Never use `--reload` in production.
> - Render automatically sets `$PORT`; binding `--host 0.0.0.0 --port $PORT` ensures external health checks and traffic route properly.
> - `backend/requirements.txt` contains runtime-only dependencies (including `uvicorn[standard]` and `pymongo[srv]` for `mongodb+srv://`). Development/test tooling lives in `backend/requirements-dev.txt`.

---

## Render Environment Variables

Configure all values in **Render Dashboard → Environment** (never commit real secrets or `.env` files to Git):

| Variable | Required | Purpose | Example Placeholder | Where Value Comes From |
| :--- | :--- | :--- | :--- | :--- |
| `PYTHON_VERSION` | Optional | Pin compatible Python runtime | `3.11.9` | Python 3.11 recommended |
| `APP_ENV` | **Required** | Enables production config checks & safe errors | `production` | Set literally to `production` |
| `LOG_LEVEL` | Optional | Application log verbosity (`DEBUG`/`INFO`/`WARNING`/`ERROR`) | `INFO` | Operational preference |
| `MONGODB_URI` | **Required** | MongoDB Atlas SRV connection string | `mongodb+srv://<USERNAME>:<PASSWORD>@cluster0.xxxxx.mongodb.net/` | MongoDB Atlas **Connect → Drivers** |
| `MONGODB_DATABASE` | **Required** | Target MongoDB database name | `twiggy_genie` | Seeded Atlas database name |
| `GEMINI_API_KEY` | **Required** | Google Gemini API key for `/api/agent/*` | `<your_gemini_api_key>` | Google AI Studio |
| `GEMINI_MODEL` | Optional | Gemini model used by orchestrator | `gemini-3.5-flash-lite` | Verified compatible model |
| `JWT_SECRET` | **Required** | HS256 signing secret (`>= 32` random bytes in production) | `<generate_64_hex_random_secret>` | e.g. `python -c "import secrets; print(secrets.token_hex(32))"` |
| `JWT_ALGORITHM` | Optional | JWT signing algorithm | `HS256` | Default `HS256` |
| `JWT_EXPIRE_MINUTES` | Optional | Access token lifetime in minutes | `1440` | Default `1440` (24 hours) |
| `CORS_ORIGINS` | **Required** | Comma-separated or JSON array of exact allowed frontend URLs (no `*`) | `https://your-app.vercel.app,http://localhost:5173` | Exact Vercel production origin (+ local dev if needed) |
| `PUBLIC_BASE_URL` | Optional | Public Render HTTPS URL (for MCP auth metadata) | `https://your-service.onrender.com` | Copy from Render service URL once created |
| `MCP_ALLOWED_HOSTS` | Optional | Optional Host header allowlist for extra DNS-rebinding check | `[]` *(or `your-service.onrender.com`)* | Render hostname |
| `APP_CURRENCY` | Optional | Billing currency code | `INR` | Default `INR` |
| `DELIVERY_FEE_INR` | Optional | Delivery charge below threshold | `30.0` | Default `30.0` |
| `FREE_DELIVERY_THRESHOLD_INR` | Optional | Free-delivery subtotal threshold | `500.0` | Default `500.0` |
| `MAX_CART_ITEM_QUANTITY` | Optional | Maximum quantity per line item | `50` | Default `50` |
| `ORDER_CONFIRMATION_TTL_MINUTES` | Optional | Single-use preview confirmation expiry | `10` | Default `10` |
| `HIGH_VALUE_CONFIRMATION_THRESHOLD_INR` | Optional | Explicit confirmation threshold | `2000.0` | Default `2000.0` |
| `AGENT_MAX_TOOL_ITERATIONS` | Optional | Max tool-calling rounds per chat turn | `8` | Default `8` (`1`–`20`) |

> **Fail-Fast Production Guard:** When `APP_ENV=production`, startup refuses to boot if `MONGODB_URI` is missing/placeholder, `JWT_SECRET` is missing/placeholder/`< 32` bytes, or `CORS_ORIGINS` is empty or contains `*`.

---

## MongoDB Atlas Configuration

1. **Obtain Connection String:**
   - Open **MongoDB Atlas → Database → Connect → Drivers (Python 3.8+)**.
   - Copy the `mongodb+srv://...` URI and set the database user credentials.
2. **Database User Permissions:**
   - Create a dedicated least-privilege application database user with **Read and write to any database** (or scoped to `twiggy_genie` `readWrite`). Never reuse admin/root dashboard passwords.
3. **Network Access Settings for Render:**
   - Render Free/Starter Web Services use **dynamic shared outbound IP addresses** unless configured with Static Outbound IPs on a paid plan.
   - Option A *(Paid Render plan)*: Allowlist Render's listed static outbound IPs in **Atlas → Security → Network Access**.
   - Option B *(Free/Starter plan)*: Add `0.0.0.0/0` in **Atlas → Security → Network Access** so dynamic Render IPs can reach Atlas, paired with strong database user passwords, TLS/SRV encryption, and least-privilege user permissions.
   - **Limitation:** `0.0.0.0/0` permits TCP reachability from any IP at the firewall layer, making strong credentials and rotated passwords mandatory.
4. **Verify Dataset Seeded Before Live Traffic:**
   - Confirm `restaurants` (`120` documents) and `dishes` (`3,000` documents) exist in `twiggy_genie` (run `python backend/scripts/verify_database.py` locally against Atlas if unsure).

---

## Gemini Configuration

1. Generate a Gemini API key in **Google AI Studio** (`GEMINI_API_KEY`).
2. Add `GEMINI_API_KEY` as a secret environment variable directly in Render (**never** commit to Git or `render.yaml`).
3. Leave `GEMINI_MODEL=gemini-3.5-flash-lite` unless intentionally upgrading and re-testing live responses.
4. Missing or invalid keys do not crash REST/MCP health routes; `/api/agent/*` fails safely with HTTP `503` without exposing credentials.

---

## Live Production Deployment

- **Live Backend API + MCP (Render):** `https://twiggy-genie-backend-13qy.onrender.com`
- **Live Frontend SPA (Vercel):** `https://twiggy-genie-sigma-mauve.vercel.app` (`Root Directory: frontend`, [`frontend/vercel.json`](../frontend/vercel.json), `VITE_API_BASE_URL=https://twiggy-genie-backend-13qy.onrender.com`)
- **Health Check:** https://twiggy-genie-backend-13qy.onrender.com/health
- **Database Readiness:** https://twiggy-genie-backend-13qy.onrender.com/health/database
- **Swagger UI:** https://twiggy-genie-backend-13qy.onrender.com/docs
- **OpenAPI JSON:** https://twiggy-genie-backend-13qy.onrender.com/openapi.json
- **MCP Endpoint:** `https://twiggy-genie-backend-13qy.onrender.com/mcp`

> For step-by-step evaluator instructions on authenticating and testing all 8 MCP tools against the live Render deployment, see [`docs/MCP_EVALUATION_GUIDE.md`](MCP_EVALUATION_GUIDE.md).

---

## MCP Usage (Unified Endpoint)

Because FastMCP is mounted inside the same FastAPI process, the remote Streamable HTTP MCP server runs at:

```text
https://twiggy-genie-backend-13qy.onrender.com/mcp
```

- **Transport:** Streamable HTTP (`POST`, `GET`, `DELETE`, `OPTIONS`)
- **Authentication:** `Authorization: Bearer <jwt>` obtained from `POST /api/auth/login`, `POST /api/auth/register`, or `POST /api/eval/token` (all issue the required `mcp:tools` scope).
- **Tools Exposed (`8`):** `search_restaurants`, `get_menu`, `add_to_cart`, `view_cart`, `preview_order`, `place_order`, `track_order`, `cancel_order`.
- Production `CORS_ORIGINS` on Render includes `http://localhost:5173`, `http://127.0.0.1:5173`, and `https://twiggy-genie-sigma-mauve.vercel.app`, with `PUBLIC_BASE_URL=https://twiggy-genie-backend-13qy.onrender.com`.

---

## Deployment Verification Checklist

After deploying on Render (`BASE_URL=https://twiggy-genie-backend-13qy.onrender.com`), verify in order:

```powershell
$BASE = "https://twiggy-genie-backend-13qy.onrender.com"

# 1. Health & Database Readiness & OpenAPI Docs
Invoke-RestMethod "$BASE/health"
Invoke-RestMethod "$BASE/health/database"
# Also open $BASE/docs in a browser

# 2. Authentication (register or eval token)
$auth = Invoke-RestMethod -Method Post -Uri "$BASE/api/eval/token" -ContentType "application/json" -Body '{"diet":"veg","allergens":["peanuts"],"city":"Bengaluru","budget":500}'
$headers = @{ Authorization = "Bearer $($auth.token)" }

# 3. Restaurant Search & Menu Retrieval
Invoke-RestMethod "$BASE/api/restaurants?city=Bengaluru&veg_only=true&page_size=5"
Invoke-RestMethod "$BASE/api/restaurants/R001/menu?veg_type=veg&page_size=5"

# 4. Cart -> Order Preview -> Order Placement -> Order Tracking
Invoke-RestMethod -Method Post -Uri "$BASE/api/cart/items" -Headers $headers -ContentType "application/json" -Body '{"dish_id":"D0001","quantity":1}'
$preview = Invoke-RestMethod -Method Post -Uri "$BASE/api/orders/preview" -Headers $headers -ContentType "application/json" -Body '{}'
$order = Invoke-RestMethod -Method Post -Uri "$BASE/api/orders" -Headers $headers -ContentType "application/json" -Body ("{""confirmation_id"":""$($preview.confirmation_id)"",""explicit_confirmed"":true}")
Invoke-RestMethod "$BASE/api/orders/$($order.order_id)/tracking" -Headers $headers
```

5. **Verify `/mcp` Streamable HTTP:** Connect an MCP Streamable HTTP client to `$BASE/mcp` with `Authorization: Bearer <token>`, confirm `list_tools` returns all `8` tools, and confirm unauthenticated requests to `$BASE/mcp` return HTTP `401`.
