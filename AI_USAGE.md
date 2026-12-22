# AI Usage Log — Twiggy Genie

This document records where AI coding assistance was used across Twiggy Genie while maintaining human engineering oversight, verification, and security controls.

## Summary of AI Assistance

| Area | How AI Assistance Was Used | Human Oversight & Verification |
| :--- | :--- | :--- |
| **Phase 1 Scaffolding & Data Import** | Assisted in structuring `backend/app/`, ZIP path-traversal guards, bulk upsert dataset importer (`import_dataset.py`), and verification scripts. | Dataset (`120` restaurants, `3,000` dishes, `40` intents) inspected directly; real MongoDB Atlas import & connectivity verified by execution. |
| **Architecture & Backend Modules (2.1–2.8)** | Assisted in drafting Pydantic schemas, FastAPI routers, shared service modules, FastMCP `/mcp` integration, and MongoDB transaction / rollback patterns. | Every REST endpoint, MCP tool name, business rule (`> ₹2,000` confirmation, atomic `find_one_and_update`, Decimal INR math), and auth scope (`mcp:tools`) was audited and tested. |
| **Gemini Agent Integration (Module 2.9)** | Assisted in implementing `google-genai` native function calling orchestration, Streamable HTTP `MCPToolClient`, programmatic `place_order` confirmation gates, and session persistence. | Prompt-injection boundaries, explicit confirmation checks, live `gemini-3.5-flash-lite` API smoke testing, and key/secret exclusion verified directly. |
| **Automated Tests & Evaluators** | Assisted in writing isolated `pytest` suites (`conftest.py` `InMemoryDatabase` + FastAPI `TestClient`), `verify_atlas_integration.py`, `evaluate_backend_intents.py`, and M6 offline/`--live` `evaluate_agent.py`. | Test assertions and outputs verified directly via command runs; offline scripted doubles (`97 passed, 1 skipped`, `34/34` backend, offline `40/40`), live Gemini (`1` smoke PASS; `--live --limit 10`: `7/10` with 3 upstream `HTTP 429` quota errors), and external HTTP `mcp` SDK TCP tests (`8/8` tools) are documented separately without fabricated results. |
| **React Frontend, SSE Streaming & Memory** | Assisted in implementing `POST /api/agent/chat/stream`, `GET /api/orders/{order_id}/stream`, `agent_memories` (`/api/memory`), and the 12-route React + Vite app (`AIChat.jsx` Live Cart panel, `OrderTracking.jsx`, `Profile.jsx`). | Verified via `vite build`, `pytest` SSE/memory tests, StrictMode race debugging on `OrderPreview.jsx`, and full-stack headless Chrome E2E (`0` console errors, `0` runtime exceptions). |
| **Documentation** | Assisted in auditing and updating `README.md`, `ARCHITECTURE.md`, `agent/README.md`, `docs/PHASE1_SETUP.md`, and `backend/.env.example`. | Documentation claims cross-checked against source code, git commits, secret scans, and actual test execution output. |
