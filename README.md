# Twiggy Genie

**Twiggy Genie** is an AI-powered food ordering application built with a unified FastAPI + MCP backend, MongoDB Atlas, Gemini AI, and a React frontend.

---

## Project Status: Phase 1 (Setup, MongoDB Atlas & Dataset Import)

Phase 1 establishes the foundational repository structure and verified data layer:

- Unified backend layout inside `backend/` (`app/api/`, `app/services/`, `app/mcp/`, `app/main.py`)
- Separate `frontend/` (for Vercel deployment), `agent/`, `dataset/`, and `docs/` directories
- Python 3.11+ virtual environment (`.venv`) and FastAPI / PyMongo dependencies
- Secure environment configuration (`backend/.env.example` and Git-ignored `backend/.env`)
- Reusable synchronous MongoDB Atlas client (`twiggy_genie` database and 8 prepared collections)
- Safe dataset ZIP extraction into `dataset/extracted/` with path-traversal protection
- Idempotent dataset import (`backend/scripts/import_dataset.py`) and integrity verification (`backend/scripts/verify_database.py`)
- Minimal FastAPI health endpoints (`/`, `/health`, `/health/database`)

> **Note:** Phases 2+ (REST APIs, shared service logic, `/mcp` Streamable HTTP tools, Gemini AI agent, and React UI) are intentionally not implemented yet.

---

## Quick Start (Windows PowerShell)

```powershell
# 1. Create and activate virtual environment
python -m venv .venv
.\.venv\Scripts\Activate.ps1

# 2. Install backend dependencies
pip install -r backend\requirements.txt

# 3. Configure environment variables (edit with your credentials)
Copy-Item backend\.env.example backend\.env

# 4. Import dataset into MongoDB Atlas
python backend\scripts\import_dataset.py

# 5. Verify database connectivity and imported data
python backend\scripts\verify_database.py

# 6. Run unified FastAPI server locally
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
