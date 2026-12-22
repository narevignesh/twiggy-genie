"""FastAPI entrypoint for Twiggy Genie unified backend."""

from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from pymongo.errors import PyMongoError

from app.api.agent import router as agent_router
from app.api.auth import router as auth_router
from app.api.cart import router as cart_router
from app.api.eval import router as eval_router
from app.api.memory import router as memory_router
from app.api.menu import router as menu_router
from app.api.orders import router as orders_router
from app.api.profile import router as profile_router
from app.api.restaurants import router as restaurants_router
from app.config import get_settings
from app.database import close_mongo_client, get_database, ping_database
from app.mcp import bind_fastapi_app, get_mcp_asgi_app, mcp_server
from app.services.agent_session_service import ensure_agent_session_indexes
from app.services.auth_service import ensure_auth_indexes
from app.services.cart_service import ensure_cart_indexes
from app.services.exceptions import ServiceError
from app.services.memory_service import ensure_memory_indexes
from app.services.order_service import (
    ensure_order_confirmation_indexes,
    ensure_order_indexes,
)

settings = get_settings()
_mcp_asgi_app = get_mcp_asgi_app()


@asynccontextmanager
async def lifespan(_app: FastAPI):
    """Initialize database indexes, run MCP session manager, and clean up on shutdown."""
    if settings.is_mongodb_configured():
        try:
            db = get_database()
            ensure_auth_indexes(db)
            ensure_cart_indexes(db)
            ensure_order_confirmation_indexes(db)
            ensure_order_indexes(db)
            ensure_agent_session_indexes(db)
            ensure_memory_indexes(db)
        except (PyMongoError, ValueError):
            pass
    session_manager = _mcp_asgi_app.refresh()
    async with session_manager.run():
        yield
    close_mongo_client()


app = FastAPI(
    title=settings.app_name,
    description="Twiggy Genie AI-powered food ordering backend.",
    version="0.2.0",
    lifespan=lifespan,
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
bind_fastapi_app(app)


@app.exception_handler(ServiceError)
def handle_service_error(_request: Request, exc: ServiceError) -> JSONResponse:
    """Convert shared service domain exceptions into JSON HTTP responses."""
    return JSONResponse(
        status_code=exc.status_code,
        content={"detail": exc.message},
    )


app.include_router(auth_router)
app.include_router(profile_router)
app.include_router(restaurants_router)
app.include_router(menu_router)
app.include_router(cart_router)
app.include_router(orders_router)
app.include_router(agent_router)
app.include_router(eval_router)
app.include_router(memory_router)


@app.get("/", tags=["root"])
def read_root():
    """Return basic service metadata."""
    return {
        "service": settings.app_name,
        "environment": settings.app_env,
        "phase": 2,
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


# Mount MCP Streamable HTTP Starlette app (/mcp) after all REST routes
app.mount("/", _mcp_asgi_app)
