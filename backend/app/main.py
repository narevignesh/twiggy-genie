"""FastAPI entrypoint for Twiggy Genie unified backend."""

from contextlib import asynccontextmanager
import logging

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
from app.database import (
    _sanitize_error,
    close_mongo_client,
    get_cluster_host,
    get_database,
    ping_database,
)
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
logging.basicConfig(
    level=getattr(logging, settings.log_level, logging.INFO),
    format="%(asctime)s %(levelname)s [%(name)s] %(message)s",
)
logger = logging.getLogger("twiggy_genie.main")
_mcp_asgi_app = get_mcp_asgi_app()


@asynccontextmanager
async def lifespan(_app: FastAPI):
    """Validate configuration, initialize database indexes, run MCP session manager, and shut down cleanly."""
    runtime_settings = get_settings()
    logger.info(
        "Starting %s (env=%s, db=%s, cluster_host=%s, gemini_configured=%s, cors_origins=%d, mcp_path=/mcp)",
        runtime_settings.app_name,
        runtime_settings.app_env,
        runtime_settings.mongodb_database,
        get_cluster_host() or "unconfigured",
        runtime_settings.is_gemini_configured(),
        len(runtime_settings.cors_origins),
    )

    if runtime_settings.is_production():
        prod_errors = runtime_settings.validate_production_readiness()
        if prod_errors:
            for err in prod_errors:
                logger.error("Production configuration error: %s", err)
            raise RuntimeError(
                "Refusing production startup due to invalid configuration: "
                + "; ".join(prod_errors)
            )
        if not runtime_settings.is_gemini_configured():
            logger.warning(
                "GEMINI_API_KEY is missing or placeholder in production; AI agent routes will return 503."
            )

    if runtime_settings.is_mongodb_configured():
        try:
            db = get_database()
            ensure_auth_indexes(db)
            ensure_cart_indexes(db)
            ensure_order_confirmation_indexes(db)
            ensure_order_indexes(db)
            ensure_agent_session_indexes(db)
            ensure_memory_indexes(db)
            logger.info("Verified MongoDB indexes on startup.")
        except (PyMongoError, ValueError) as exc:
            logger.error(
                "MongoDB startup index initialization failed: %s",
                _sanitize_error(exc),
            )

    session_manager = _mcp_asgi_app.refresh()
    async with session_manager.run():
        yield
    close_mongo_client()
    logger.info("Shutdown complete for %s.", runtime_settings.app_name)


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
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=[
        "Authorization",
        "Content-Type",
        "Accept",
        "Cache-Control",
        "Mcp-Session-Id",
        "MCP-Protocol-Version",
        "Last-Event-ID",
    ],
    expose_headers=["Mcp-Session-Id"],
)
bind_fastapi_app(app)


@app.exception_handler(ServiceError)
def handle_service_error(_request: Request, exc: ServiceError) -> JSONResponse:
    """Convert shared service domain exceptions into JSON HTTP responses."""
    return JSONResponse(
        status_code=exc.status_code,
        content={"detail": exc.message},
    )


@app.exception_handler(Exception)
def handle_unexpected_error(request: Request, exc: Exception) -> JSONResponse:
    """Prevent internal tracebacks or credentials from leaking on unhandled errors."""
    logger.error(
        "Unhandled error on %s %s: %s",
        request.method,
        request.url.path,
        _sanitize_error(exc),
    )
    return JSONResponse(
        status_code=500,
        content={"detail": "Internal server error."},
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
