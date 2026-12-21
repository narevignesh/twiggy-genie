"""FastAPI entrypoint for Twiggy Genie Phase 1."""

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.responses import JSONResponse

from app.config import get_settings
from app.database import close_mongo_client, ping_database


@asynccontextmanager
async def lifespan(_app: FastAPI):
    """Manage application startup and clean database client shutdown."""
    yield
    close_mongo_client()


settings = get_settings()

app = FastAPI(
    title=settings.app_name,
    description="Twiggy Genie AI-powered food ordering backend (Phase 1 setup).",
    version="0.1.0",
    lifespan=lifespan,
)


@app.get("/", tags=["root"])
def read_root():
    """Return basic service metadata."""
    return {
        "service": settings.app_name,
        "environment": settings.app_env,
        "phase": 1,
        "status": "running",
    }


@app.get("/health", tags=["health"])
def health_check():
    """Return basic application liveness status."""
    return {
        "status": "ok",
        "service": settings.app_name,
        "environment": settings.app_env,
    }


@app.get("/health/database", tags=["health"])
def database_health_check():
    """Verify MongoDB Atlas connectivity via ping."""
    ok, details = ping_database()
    status_code = 200 if ok else 503
    payload = {
        "status": "ok" if ok else "unavailable",
        **details,
    }
    return JSONResponse(status_code=status_code, content=payload)
