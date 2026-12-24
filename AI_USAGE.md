# AI Usage Log — Twiggy Genie

This document records where AI tools were used both during development and inside the live **Twiggy Genie** application, along with human engineering ownership, code review, and verification.

## AI Tools Used

- **Development Assistant:** **Google Antigravity (Gemini AI coding assistant)** — used for planning assistance, implementation scaffolding, refactoring, debugging support, test drafting, and documentation updates.
- **Runtime Application LLM:** **Google Gemini API (`gemini-3.5-flash-lite`)** via the official `google-genai` SDK inside `backend/app/agent/`.

## AI-Powered Features in the Application

- **Natural-Language Food Ordering (`POST /api/agent/chat`, `/api/agent/chat/stream`):** Converts natural-language food queries, dietary/allergen constraints, cart edits, and order confirmations into native function calls routed through the authenticated `/mcp` Streamable HTTP server.
- **Streaming Tool-Call Trace & Live Cart Sync:** Streams incremental Gemini tokens (`delta`) alongside `tool_start` / `tool_result` events to `frontend/src/pages/AIChat.jsx` while refreshing the UI's live cart and order widgets.
- **Soft Preference Memory (`agent_memories`, `/api/memory`):** Records non-binding favorite cuisines, spice tolerance, and dishes to improve recommendations without ever relaxing strict `user_profiles` diet, Jain, allergen, or budget rules.
- **Custom Food Photography Assets (`frontend/src/assets/images/`):** Pre-generated static culinary/branding visuals checked into the frontend asset bundle for crisp dark/light glassmorphic rendering.

## How AI Assisted vs. What the Developer Reviewed & Verified

| Area | How AI Assistance Was Used | Developer Implementation, Review & Verification |
| :--- | :--- | :--- |
| **Planning & Phase 1 Scaffolding** | Assisted in planning module milestones (`Phase 1`, `2.1–2.9`, `3.1–3.2`) and drafting `backend/app/` scaffolding, ZIP path-traversal checks, and `import_dataset.py`. | Developer enforced the single unified Render FastAPI + `/mcp` architecture (instead of a separate MCP microservice), inspected the `120` restaurants / `3,000` dishes / `40` intents dataset, and verified live Atlas seeding via `verify_database.py`. |
| **Backend Services, Auth & MCP (`2.1–2.8`)** | Assisted in drafting Pydantic schemas, FastAPI routers, shared service modules, FastMCP `/mcp` integration, and MongoDB transaction / rollback patterns. | Developer audited every REST path, all `8` exact MCP tool names, `> ₹2,000` confirmation rules, atomic `find_one_and_update` checks, Decimal INR calculations, and `mcp:tools` JWT scope enforcement (`auth_service.py`). |
| **Gemini Agent & Guardrails (`2.9`)** | Assisted in implementing `google-genai` native function calling, Streamable HTTP `MCPToolClient`, `place_order` confirmation gates, and `agent_sessions`. | Developer updated the default model to `gemini-3.5-flash-lite` after verifying `gemini-2.5-flash` returned upstream `404`, verified prompt-injection boundaries (`R007`), and enforced programmatic budget/diet checks inside backend services rather than relying on prompts alone. |
| **Debugging, Tests & Evaluators** | Assisted in diagnosing `OrderPreview.jsx` React StrictMode double-confirmation issues, CORS preflight headers, accessibility `id`/`name` warnings, and drafting `pytest` / M6 evaluator scripts. | Developer ran and inspected actual test runs: `106 passed, 1 skipped` backend pytest suite, `34/34` backend intent checks, `40/40` offline M6 agent checks, `1` live Gemini smoke test, `--live --limit 10` (`7/10`, 3 upstream `HTTP 429` documented transparently), Atlas `7/7` integration checks, and headless Chrome E2E verification (`0` console errors). |
| **React Frontend, SSE & UI Polish (`3.1–3.2`)** | Assisted in implementing SSE hooks (`agentService.js`, `orderService.js`), `/api/memory` UI controls, Markdown chat rendering, dark/light theme readability, and favicon setup. | Developer supplied visual design direction/concept references, reviewed layout behavior across viewports, and verified live Vercel ↔ Render integration end-to-end. |
| **Documentation & Submission Audit** | Assisted in auditing and updating `README.md`, `ARCHITECTURE.md`, `agent/README.md`, `docs/PHASE1_SETUP.md`, `docs/RENDER_DEPLOYMENT.md`, `docs/MCP_EVALUATION_GUIDE.md`, and `frontend/README.md`. | Developer cross-checked claims against source schemas, live URLs, Git commit history, secret scans (`backend/.env` excluded), and actual command outputs before pushing. |
