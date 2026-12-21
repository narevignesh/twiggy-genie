# Twiggy Genie — Gemini AI Agent

The Gemini AI conversational agent lives inside the unified backend package at `backend/app/agent/` alongside the FastAPI REST API (`backend/app/api/`) and FastMCP Streamable HTTP server (`/mcp` in `backend/app/mcp/`).

## Implemented Modules (`backend/app/agent/`)

- `guardrails.py`: Prompt-injection defense for untrusted catalog data, strict explicit order confirmation parsing (`is_explicit_order_confirmation`), same-turn `place_order` blocking, and `> ₹2,000` (`explicit_confirmed=True`) enforcement.
- `mcp_client.py`: Authenticated `MCPToolClient` connecting to `/mcp` via Streamable HTTP (`httpx.ASGITransport` + `streamable_http_client`) using the authenticated user's Bearer JWT without ever persisting or exposing tokens to Gemini.
- `orchestrator.py`: Multi-turn `run_agent_chat()` loop using the official `google-genai` SDK (`client.aio.models.generate_content`) with native function declarations from `/mcp`, user profile context, rate-limit/provider error handling (`429` / `503`), and session persistence via `agent_session_service.py`.

## REST Endpoints (`backend/app/api/agent.py`)

- `POST /api/agent/chat` — Send a natural-language ordering message (with optional `session_id`) using Bearer JWT authentication.
- `GET /api/agent/sessions` — List conversation sessions owned by the authenticated user.
- `GET /api/agent/sessions/{session_id}` — Inspect session history and tool trace for the authenticated owner.
- `DELETE /api/agent/sessions/{session_id}` — Delete a user-owned conversation session.
