# Twiggy Genie — Phase 1 Setup Guide

This guide covers setting up the **Twiggy Genie** development environment on Windows (PowerShell) for **Phase 1: Project Setup, MongoDB Atlas Connection & Dataset Import**.

---

## 1. Python Setup

Install **Python 3.11** or **Python 3.12**. Verify your Python version in PowerShell:

```powershell
python --version
```

---

## 2. Virtual Environment (Windows PowerShell)

Create and activate a virtual environment named `.venv` at the repository root:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```

If PowerShell blocks script activation, run:

```powershell
Set-ExecutionPolicy -ExecutionPolicy RemoteSigned -Scope CurrentUser
.\.venv\Scripts\Activate.ps1
```

---

## 3. Dependency Installation

Install the Phase 1 Python dependencies from `backend\requirements.txt`:

```powershell
pip install -r backend\requirements.txt
```

Installed packages include `fastapi`, `uvicorn`, `pymongo[srv]` (with `dnspython` for `mongodb+srv://`), `python-dotenv`, `pydantic`, `pydantic-settings`, and (added in later Phase 2 modules) `PyJWT`, `bcrypt`, `mcp`, `httpx`, `google-genai`, and `pytest`.

---

## 4. Environment Variable Setup

Copy `backend\.env.example` to `backend\.env` and fill in your credentials:

```powershell
Copy-Item backend\.env.example backend\.env
```

Required variables in `backend\.env`:

```env
MONGODB_URI=mongodb+srv://<USERNAME>:<PASSWORD>@cluster0.hzixxnh.mongodb.net/
MONGODB_DATABASE=twiggy_genie

GEMINI_API_KEY=<your_gemini_api_key>
GEMINI_MODEL=gemini-3.5-flash-lite
AGENT_MAX_TOOL_ITERATIONS=8

JWT_SECRET=<replace_with_a_secure_random_secret>

APP_ENV=development
```

> **Note:** Phase 1 originally listed `gemini-2.5-flash` as the model placeholder; Module 2.9 updated the active default to `gemini-3.5-flash-lite` because Google deprecated `gemini-2.5-flash` (`404 NOT_FOUND`) for new API keys. See [backend/.env.example](../backend/.env.example) for all optional pricing, JWT, and MCP configuration variables.

> **Security Notes**
> - Never commit `backend\.env` or `.venv/` to Git (both are excluded in `.gitignore`).
> - Never print `MONGODB_URI`, passwords, or `GEMINI_API_KEY` in logs or terminal output.
> - `backend\app\config.py` loads `backend\.env` (falling back to a root `.env` if present).

---

## 5. MongoDB Atlas Configuration

1. Ensure your Atlas cluster (`cluster0.hzixxnh.mongodb.net`) is running.
2. Add your local IP address (or temporary dev access) under **Network Access** in MongoDB Atlas.
3. Verify your database user under **Database Access** has read/write permissions on the `twiggy_genie` database.
4. Phase 1 prepares the following 8 collections in `twiggy_genie`:
   - `users`
   - `user_profiles`
   - `restaurants`
   - `dishes`
   - `carts`
   - `orders`
   - `order_confirmations`
   - `order_status_history`

---

## 6. Dataset ZIP Extraction

Place the dataset ZIP file inside `dataset\` (e.g., `dataset\1797832421911-twiggy_genie_v1.zip`).

- The import script automatically detects the ZIP file in `dataset\` and extracts it into `dataset\extracted\`.
- Path traversal protection validates every ZIP member path so nothing can be extracted outside `dataset\extracted\`.
- The original ZIP file is preserved untouched.
- Both JSON (`restaurants.json`, `dishes.json`) and CSV (`restaurants.csv`, `dishes.csv`) formats are supported, with JSON preferred when present.

---

## 7. Dataset Import

Run the duplicate-safe bulk upsert script:

```powershell
python backend\scripts\import_dataset.py
```

What it does:
- Extracts the dataset ZIP into `dataset\extracted\` if not already extracted.
- Loads restaurants and dishes while preserving all original fields and dataset IDs (`R001`–`R120`, `D0001`–`D3000`).
- Creates unique indexes on `restaurants.id` and `dishes.id` (plus an index on `dishes.restaurant_id`).
- Uses `UpdateOne(..., upsert=True)` bulk writes so re-running does not create duplicates.

---

## 8. Database & Configuration Verification

Run the verification script:

```powershell
python backend\scripts\verify_database.py
```

It checks:
- MongoDB Atlas connectivity (`admin.command("ping")`).
- Database name (`twiggy_genie`) and availability of all 8 required collections.
- Restaurant and dish record counts and sample documents.
- Restaurant-to-dish relationship integrity via `restaurant_id`.
- Absence of duplicate IDs and missing required fields.
- Gemini API configuration presence (without printing the key).

---

## 9. FastAPI Startup

Start the FastAPI development server:

```powershell
uvicorn app.main:app --app-dir backend --reload
```

Available Phase 1 endpoints:
- `GET /` — Service metadata
- `GET /health` — Application liveness status
- `GET /health/database` — MongoDB Atlas ping status

> **Architecture Note:** In Phase 2 (Modules 2.1–2.9), REST APIs (`backend\app\api\`), shared business logic (`backend\app\services\`), the MCP Streamable HTTP server (`backend\app\mcp\` mounted at `/mcp`), and the Gemini AI agent (`backend\app\agent\`) all run inside this single FastAPI application (`backend\app\main.py`), which also initializes `agent_sessions` alongside the 8 core collections. Target production deployment is a single Render Web Service (`uvicorn app.main:app --app-dir backend --host 0.0.0.0 --port $PORT`), while `frontend\` will be built and deployed separately on Vercel.

---

## 10. Common Setup Errors & Solutions

| Error | Cause | Solution |
| :--- | :--- | :--- |
| `Activate.ps1 cannot be loaded because running scripts is disabled` | PowerShell execution policy | Run `Set-ExecutionPolicy -ExecutionPolicy RemoteSigned -Scope CurrentUser` |
| `ConfigurationError: The "dnspython" module must be installed` | Missing SRV dependency | Ensure `pymongo[srv]` is installed via `pip install -r backend\requirements.txt` |
| `ServerSelectionTimeoutError` / DNS timeout | Atlas IP allowlist or network block | Add your IP in MongoDB Atlas **Network Access** and check outbound firewall/DNS |
| `OperationFailure: bad auth` | Invalid MongoDB username/password | Update `MONGODB_URI` in `backend\.env` with valid Atlas credentials |
| `MONGODB_URI is missing or still contains placeholder values` | `.env` not created or still has template values | Copy `backend\.env.example` to `backend\.env` and set real credentials |
