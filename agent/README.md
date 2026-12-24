# Twiggy Genie — Gemini AI Agent

The Gemini AI conversational ordering agent is implemented inside the unified backend at [`backend/app/agent/`](../backend/app/agent/__init__.py) alongside the FastAPI REST API (`backend/app/api/`) and FastMCP Streamable HTTP server (`/mcp` in `backend/app/mcp/`). It is live in production on **Render** (`https://twiggy-genie-backend-13qy.onrender.com`) and powers the **AI Genie** chat experience on **Vercel** (`https://twiggy-genie-sigma-mauve.vercel.app`). For external MCP client authentication and tool testing against `/mcp`, see [`docs/MCP_EVALUATION_GUIDE.md`](../docs/MCP_EVALUATION_GUIDE.md).

## Overview & Model Configuration

- **SDK:** Official `google-genai` SDK (`client.aio.models.generate_content`) with native function calling.
- **Configured Model:** `gemini-3.5-flash-lite` (read from `GEMINI_MODEL` in [`backend/app/config.py`](../backend/app/config.py#L44)).
- **API Key:** Read from `GEMINI_API_KEY` (`SecretStr`, never logged, committed, or forwarded to clients).
- **Iteration Cap:** `AGENT_MAX_TOOL_ITERATIONS` (default `8`, bounds `1`–`20`) caps tool-calling rounds per chat turn.

## Architecture & Core Components

| Component | File | Responsibility |
| :--- | :--- | :--- |
| **Orchestrator** | [`orchestrator.py`](../backend/app/agent/orchestrator.py) | `run_agent_chat()` & `run_agent_chat_stream()` load user profile, advisory `agent_memories`, & session history, map `/mcp` schemas to `types.FunctionDeclaration`, stream Gemini responses + MCP tool traces, enforce guardrails, retry transient `5xx` errors, and persist turns. |
| **MCP Client** | [`mcp_client.py`](../backend/app/agent/mcp_client.py) | `MCPToolClient` opens an authenticated Streamable HTTP `ClientSession` against `/mcp` using `httpx.ASGITransport(app=app)` and forwards the caller's Bearer JWT without exposing it to Gemini or persisting it. |
| **Guardrails** | [`guardrails.py`](../backend/app/agent/guardrails.py) | `build_system_instruction()`, `is_explicit_order_confirmation()`, `validate_place_order_guardrail()`, `sanitize_untrusted_text()`, and `wrap_tool_output_for_model()`. |
| **Session Service** | [`agent_session_service.py`](../backend/app/services/agent_session_service.py) | User-scoped persistence in MongoDB collection `agent_sessions` (`session_id` unique index, `user_id` index, max `40` retained messages, pending confirmation tracking). |
| **REST Router** | [`api/agent.py`](../backend/app/api/agent.py) | Authenticated `/api/agent/*` endpoints forwarding validated `current_user["id"]` and Bearer token to `run_agent_chat()` and `run_agent_chat_stream()`. |
| **Memory Service** | [`memory_service.py`](../backend/app/services/memory_service.py) | User-scoped `agent_memories` persistence (`/api/memory`), learning cuisines/dishes/spice softly from orders & notes without overriding explicit prompt constraints or strict dietary/allergen guardrails. |

### How Tool Declarations & Context Work

1. `MCPToolClient.list_tools()` fetches the live tool definitions registered on FastMCP (`/mcp`) for the authenticated session.
2. Each MCP tool (`name`, `description`, `inputSchema`) is converted into a `google.genai.types.FunctionDeclaration(parameters_json_schema=...)`.
3. `get_user_profile()` supplies saved `diet`, `allergens`, `budget`, and `city` into the system instruction (`build_system_instruction()`).
4. Tool responses from `search_restaurants`, `get_menu`, `view_cart`, and `preview_order` pass through `wrap_tool_output_for_model()` / `sanitize_untrusted_text()` to redact prompt-injection phrases and fence catalog text as untrusted data.

## Safety Guardrails & Authentication

- **Bearer JWT Auth & User Isolation:** Every `/api/agent/*` route requires a valid JWT (`get_current_user`). Cross-user `session_id` access returns `403 Forbidden`. Model-supplied `user_id` arguments are rejected (`blocked_by_guardrail=True`), and raw JWTs are scrubbed from tool arguments and never saved in `agent_sessions` or Gemini history.
- **Preview-Before-Place:** `place_order` is blocked programmatically unless a prior turn generated a `pending_confirmation` via `preview_order`. Same-turn `preview_order` + `place_order` is rejected.
- **Explicit Order Confirmation:** `is_explicit_order_confirmation()` rejects vague affirmations (`"looks good"`, `"ok"`, `"sounds good"`) and negated replies (`"don't"`, `"wait"`, `"cancel"`).
- **High-Value Orders (`> ₹2,000`):** When `pending_confirmation.requires_explicit_confirmation` is `True`, `place_order` is blocked unless `explicit_confirmed=True` after explicit confirmation.
- **Provider & Config Error Handling:** Missing `GEMINI_API_KEY` or provider errors map to sanitized `503 Service Unavailable`; upstream rate limits (`APIError(429)`) map to HTTP `429`. Inside `orchestrator.py`, `AgentServiceError` is deferred past `MCPToolClient.__aexit__` so `anyio` task groups exit cleanly without wrapping domain errors in `ExceptionGroup`.

## REST Endpoints (`/api/agent`)

| Method | Endpoint | Auth | Purpose |
| :--- | :--- | :--- | :--- |
| `POST` | `/api/agent/chat` | Bearer JWT | Run one conversational turn (`message`, optional `session_id`) -> returns `AgentChatResponse` with `reply`, `tools_called`, `requires_confirmation`, `pending_confirmation_id`, `clarification_requested`. |
| `POST` | `/api/agent/chat/stream` | Bearer JWT | Stream SSE events (`status`, `tool_start`, `tool_result`, `delta`, `done`, `error`) during a conversational turn. |
| `GET` | `/api/agent/sessions` | Bearer JWT | List all conversation sessions belonging strictly to the authenticated user. |
| `GET` | `/api/agent/sessions/{session_id}` | Bearer JWT | Retrieve message history and tool traces for one user-owned session (`403` if another user, `404` if missing). |
| `DELETE` | `/api/agent/sessions/{session_id}` | Bearer JWT | Delete one user-owned conversation session (`204 No Content`). |

## Running, Evaluating & Testing the Agent

```powershell
# 1. Start the unified FastAPI + MCP + Agent backend locally
.\.venv\Scripts\python.exe -m uvicorn app.main:app --app-dir backend --reload

# 2. Run automated Module 2.9 agent tests (scripted Gemini double + real /mcp + InMemoryDatabase)
.\.venv\Scripts\python.exe -m pytest backend\tests\test_agent.py -v

# 3. Run deterministic 40-intent offline evaluation against live /api/agent/chat + /mcp + guardrails
.\.venv\Scripts\python.exe backend\scripts\evaluate_agent.py

# 4. Run optional live Gemini API smoke test (requires valid GEMINI_API_KEY in backend/.env)
$env:RUN_LIVE_GEMINI_TESTS = "1"
.\.venv\Scripts\python.exe -m pytest backend\tests\test_agent.py -k live_gemini_smoke -v
Remove-Item Env:RUN_LIVE_GEMINI_TESTS -ErrorAction SilentlyContinue
```

> **Evaluation Distinction:** `evaluate_agent.py` uses a deterministic offline Gemini double against live FastAPI + `/mcp` + `InMemoryDatabase` (`40/40` intents, `6/6` clarification prompts, `40/40` guardrails, `114/114` MCP calls, `879.2 ms` avg / `1313.7 ms` p95) to test orchestration/guardrail logic reproducibly without paid quota. `test_agent_live_gemini_smoke` (`1 passed, 14 deselected`) and `evaluate_agent.py --live --limit 10` (`7/10` overall with 3 upstream `HTTP 429` quota errors on intents 8–10; `7/7` on non-rate-limited calls, `0/10` constraint violations, `10/10` guardrails) exercise the live Google Gemini API (`gemini-3.5-flash-lite`).
