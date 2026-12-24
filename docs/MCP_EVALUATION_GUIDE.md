# Twiggy Genie — MCP Evaluation Guide

This guide explains how to authenticate, discover tools (`tools/list`), and safely test all **8 MCP tools** on the live **Twiggy Genie** Streamable HTTP MCP server.

---

## Live Endpoints

| Resource | URL | Auth Required |
| :--- | :--- | :--- |
| **MCP Endpoint (Streamable HTTP)** | `https://twiggy-genie-backend-13qy.onrender.com/mcp` | **Yes** (`Authorization: Bearer <JWT>`, scope `mcp:tools`) |
| **Evaluation Token Endpoint** | `https://twiggy-genie-backend-13qy.onrender.com/api/eval/token` | No (issues an isolated temporary evaluator JWT) |
| **User Login / Register** | `https://twiggy-genie-backend-13qy.onrender.com/api/auth/login` | No (returns `access_token` with `mcp:tools` scope) |
| **Backend Health** | `https://twiggy-genie-backend-13qy.onrender.com/health` | No |
| **Database Health** | `https://twiggy-genie-backend-13qy.onrender.com/health/database` | No |
| **Swagger API Docs** | `https://twiggy-genie-backend-13qy.onrender.com/docs` | No |
| **OpenAPI Schema** | `https://twiggy-genie-backend-13qy.onrender.com/openapi.json` | No |
| **Live Web Frontend** | `https://twiggy-genie-sigma-mauve.vercel.app` | Web UI |

> **Important Authentication Requirement:**
> Direct unauthenticated requests to `https://twiggy-genie-backend-13qy.onrender.com/mcp` fail with **HTTP `401 Unauthorized`**. Obtain a Bearer JWT first via `POST /api/eval/token` (recommended for isolated evaluation) or `POST /api/auth/login`, then pass `Authorization: Bearer <TOKEN>` when connecting to `/mcp`.

> **Cold-Start Note:**
> The backend runs on Render's free tier. If the service has been idle, the first request to `/health` or `/api/eval/token` may take ~30–50 seconds while the container wakes up.

---

## Step 1: Obtain an Evaluation Bearer Token

Use `POST /api/eval/token` (`EvalTokenRequest`) to create an isolated temporary evaluator user + profile and receive `{"token": "<JWT>"}` with the `mcp:tools` scope.

### Request Schema (`EvalTokenRequest`)

All fields are optional; defaults are applied if omitted:

| Field | Type | Default | Constraints / Notes |
| :--- | :--- | :--- | :--- |
| `diet` | string | `"veg"` | `"veg"`, `"egg"`, `"nonveg"`, `"jain"` (aliases like `"vegetarian"`, `"eggetarian"`, `"non-veg"` are normalized) |
| `allergens` | string[] | `[]` | e.g. `["peanut", "dairy"]` |
| `budget` | number \| null | `null` | Optional positive budget cap in INR (`> 0`), e.g. `400` |
| `city` | string \| null | `null` | Optional default city (max 100 chars), e.g. `"Bengaluru"` |
| `delivery_address` | string \| null | `null` | Optional delivery address (max 300 chars) |
| `lat` | number \| null | `null` | Optional latitude (`-90` to `90`) |
| `lng` | number \| null | `null` | Optional longitude (`-180` to `180`) |

### Windows PowerShell Example

```powershell
$resp = Invoke-RestMethod `
  -Method Post `
  -Uri "https://twiggy-genie-backend-13qy.onrender.com/api/eval/token" `
  -ContentType "application/json" `
  -Body '{"diet":"veg","allergens":["peanut"],"budget":400,"city":"Bengaluru"}'

$env:TWIGGY_EVAL_TOKEN = $resp.token
```

### curl + jq (Bash / macOS / Linux)

```bash
export TWIGGY_EVAL_TOKEN=$(curl -sS -X POST "https://twiggy-genie-backend-13qy.onrender.com/api/eval/token" \
  -H "Content-Type: application/json" \
  -d '{"diet":"veg","allergens":["peanut"],"budget":400,"city":"Bengaluru"}' \
  | python3 -c "import sys, json; print(json.load(sys.stdin)['token'])")
```

> **Alternative:** Register and log in via `POST /api/auth/register` + `POST /api/auth/login` (see `/docs`) and use the returned `access_token` as your Bearer JWT.

---

## Step 2: Connect to `/mcp`, List Tools (`tools/list`), and Run Safe Checks

The live `/mcp` endpoint uses **MCP Streamable HTTP** (`FastMCP`). Live verification against `https://twiggy-genie-backend-13qy.onrender.com/mcp` was performed using the official Python `mcp` SDK (`streamable_http_client` + `ClientSession`).

### Verified Python `mcp` SDK Example

```python
import asyncio
import os
import httpx
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client

MCP_URL = "https://twiggy-genie-backend-13qy.onrender.com/mcp"
TOKEN = os.environ["TWIGGY_EVAL_TOKEN"]


async def main() -> None:
    headers = {"Authorization": f"Bearer {TOKEN}"}
    async with httpx.AsyncClient(headers=headers, timeout=60.0) as http_client:
        async with streamable_http_client(MCP_URL, http_client=http_client) as (read, write, _):
            async with ClientSession(read, write) as session:
                await session.initialize()

                tools = await session.list_tools()
                print("MCP Tools:", [tool.name for tool in tools.tools])

                restaurants = await session.call_tool(
                    "search_restaurants",
                    arguments={"city": "Bengaluru", "veg_only": True, "page_size": 3},
                )
                print("search_restaurants output:", restaurants.content[0].text[:400])


asyncio.run(main())
```

### Connecting with MCP Inspector or Other Streamable HTTP Clients

To inspect and invoke tools using **MCP Inspector** (or any Streamable HTTP-capable MCP client):

1. Generate an isolated `$TWIGGY_EVAL_TOKEN` using **Step 1** above (`POST /api/eval/token`).
2. Start MCP Inspector (`npx @modelcontextprotocol/inspector`) or open your Streamable HTTP MCP client UI.
3. Configure the connection:
   - **Transport Type:** `Streamable HTTP`
   - **URL:** `https://twiggy-genie-backend-13qy.onrender.com/mcp`
   - **Custom Header:** `Authorization` → `Bearer <TWIGGY_EVAL_TOKEN>`
4. Click **Connect**, then run **List Tools** (`tools/list`) to confirm all `8` tools appear.
5. Safely test read-only tools before mutating state:
   - `search_restaurants` with `{"city": "Bengaluru", "veg_only": true, "page_size": 3}`
   - `get_menu` with `{"restaurant_id": "R001", "veg_type": "veg", "page_size": 5}`

*(Note: Programmatic end-to-end verification against `https://twiggy-genie-backend-13qy.onrender.com/mcp` was executed with the official Python `mcp` SDK `streamable_http_client` above rather than an automated MCP Inspector GUI run.)*

---

## Step 3: Available MCP Tools (`8` Tools)

Every MCP tool derives `user_id` strictly from the authenticated Bearer JWT and delegates to shared backend services (`backend/app/services/`), enforcing server-side dietary/allergen, budget, single-restaurant cart, and confirmation rules.

| Tool Name | Required Arguments | Optional Arguments & Defaults | Purpose |
| :--- | :--- | :--- | :--- |
| `search_restaurants` | *(none)* | `q`, `city`, `cuisine`, `min_rating`, `price_band`, `min_price_band`, `max_price_band`, `veg_only`, `is_open`, `max_eta`, `max_prep_minutes`, `max_distance_km`, `lat`, `lng`, `sort_by="rating"` (`rating\|price_band\|name\|eta\|distance`), `sort_order="desc"` (`asc\|desc`), `page=1`, `page_size=10` | Discover restaurants with filters, ETA estimation, and pagination. |
| `get_menu` | `restaurant_id` | `q`, `veg_type` (`veg\|egg\|nonveg`), `jain_friendly`, `min_price`, `max_price`, `spice_level`, `min_spice_level`, `max_spice_level`, `max_prep_minutes`, `exclude_allergens`, `sort_by="rating"` (`rating\|price\|spice_level\|prep_minutes\|name`), `sort_order="desc"`, `page=1`, `page_size=12` | Fetch a restaurant's menu filtered by diet, spice, prep time, price, and allergens. |
| `add_to_cart` | `dish_id` | `quantity=1` (`1..50`), `restaurant_id`, `replace_quantity=False`, `replace_cart=False` | Add or update items in the user's cart. Enforces allergen exclusions, diet/budget guardrails, and single-restaurant cart rules. |
| `view_cart` | *(none)* | *(none)* | Inspect the user's current cart, items, subtotal, delivery fee, and grand total. |
| `preview_order` | *(none)* | `delivery_address`, `lat`, `lng` | Recompute server-side totals from MongoDB catalog prices and issue a single-use 10-minute `confirmation_id` without placing an order. |
| `place_order` | `confirmation_id` | `explicit_confirmed=False` | Consume a valid `confirmation_id` atomically and create a simulated order (`refund_supported=False`). Orders with `grand_total > ₹2,000` require `explicit_confirmed=True`. |
| `track_order` | `order_id` | *(none)* | Retrieve live order status, simulated tracking stage, ETA, and status history. |
| `cancel_order` | `order_id` | `reason` | Cancel an eligible order (`placed` or `preparing`) and record cancellation history. |

---

## Safe End-to-End Evaluation Notes

- **Use `/api/eval/token` for testing:** Each token maps to an isolated evaluation account so personal user carts and orders are untouched.
- **No Real Payments:** Order placement creates simulated order records in MongoDB (`refund_supported=False`); no payment gateway or real money is involved.
- **Preview-Before-Place Guardrail:** `place_order` rejects missing, expired, reused, or drifted `confirmation_id` values and enforces `explicit_confirmed=True` whenever `grand_total > ₹2,000`.
- **Clean Up Test Orders:** If you invoke `place_order` during evaluation, cancel the test order afterward via `cancel_order(order_id=...)` or inspect its lifecycle with `track_order(order_id=...)`.
