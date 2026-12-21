"""Twiggy Genie MCP server package mounted at /mcp inside the unified FastAPI app."""

from app.mcp.server import bind_fastapi_app, get_mcp_asgi_app, mcp_server

__all__ = ["bind_fastapi_app", "get_mcp_asgi_app", "mcp_server"]
