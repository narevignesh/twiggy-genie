# Twiggy Genie — Intended System Architecture

> **Status Notice:** This document describes the **intended target architecture** across all project phases. Currently, only **Phase 1** (project scaffolding, MongoDB Atlas connectivity, dataset import, and FastAPI health endpoints) is implemented. **No services are deployed yet.**

---

## High-Level Combined Deployment Architecture

```text
+-------------------+          HTTPS / JSON          +---------------------------------------------------+
|                   | -----------------------------> |       Single FastAPI Application (Render)         |
|  React Frontend   |                                |         backend/app/main.py                       |
|    (Vercel)       | <----------------------------- |                                                   |
+-------------------+          SSE / JSON            |  - REST APIs: backend/app/api/                    |
                                                     |  - MCP Server (Streamable HTTP at /mcp):          |
                                                     |      backend/app/mcp/                             |
                                                     |  - Health Checks: /, /health, /health/database    |
                                                     +-------------------------+-------------------------+
                                                                               |
                                                                 calls shared  |
                                                                business logic |
                                                                               v
                                                     +---------------------------------------------------+
                                                     |     Shared Services: backend/app/services/        |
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
                        |  - Model: gemini-2.5-flash   |                                                |  Collections:                |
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

## Architectural Rules & Component Responsibilities (Planned)

### 1. Unified FastAPI + MCP Backend (`backend/`)
- Hosted as a **single Render Web Service** using:
  ```bash
  uvicorn app.main:app --app-dir backend --host 0.0.0.0 --port $PORT
  ```
- **Single entry point** (`backend/app/main.py`):
  - Serves health checks (`/`, `/health`, `/health/database`).
  - Mounts REST API routers from `backend/app/api/`.
  - Mounts the MCP Streamable HTTP endpoint at `/mcp` from `backend/app/mcp/`.
- **Strict layering rule**:
  - Both REST API routes (`backend/app/api/`) and MCP tools (`backend/app/mcp/`) **must call the same shared service functions** in `backend/app/services/`.
  - MCP tools **must not directly access MongoDB**; all database queries, mutations, and critical business rules live in `backend/app/services/`.

### 2. React Frontend (`frontend/`)
- Deployed separately on **Vercel**.
- Provides interactive restaurant/menu browsing, cart management, and conversational AI ordering, communicating with the unified Render backend over HTTPS.

### 3. Gemini AI Agent (`agent/`)
- Powered by Google Gemini (`gemini-2.5-flash`).
- Connects to the MCP Streamable HTTP endpoint at `/mcp` to discover restaurants, inspect menus, manage carts, and place orders while respecting dietary/allergen constraints, confirmation gates, and prompt-injection defenses.

### 4. MongoDB Atlas (`twiggy_genie`)
- Cloud-hosted MongoDB persistence layer storing seeded catalog data (`restaurants`, `dishes`) and transactional/user collections (`users`, `user_profiles`, `carts`, `orders`, `order_confirmations`, `order_status_history`).
- Enforces unique dataset ID indexes (`restaurants.id`, `dishes.id`) and relational lookup indexes (`dishes.restaurant_id`).
