"""Authenticated Streamable HTTP MCP client wrapper for the Gemini AI agent."""

from __future__ import annotations

import json
from typing import Any, Dict, List, Optional

import httpx
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client


def _extract_tool_payload(result: Any) -> Dict[str, Any]:
    """Normalize an MCP CallToolResult into a plain dictionary without exposing internals."""
    structured = getattr(result, "structuredContent", None)
    if isinstance(structured, dict):
        return dict(structured)

    texts: List[str] = []
    for item in getattr(result, "content", []) or []:
        text = getattr(item, "text", None)
        if isinstance(text, str) and text.strip():
            texts.append(text)

    combined = "\n".join(texts).strip()
    if combined:
        try:
            parsed = json.loads(combined)
            if isinstance(parsed, dict):
                return parsed
            return {"result": parsed}
        except ValueError:
            return {"message": combined}

    return {}


class MCPToolClient:
    """Async context manager connecting to Twiggy Genie's /mcp endpoint via Bearer JWT."""

    def __init__(
        self,
        bearer_token: str,
        fastapi_app: Optional[Any] = None,
        mcp_path: str = "/mcp",
    ) -> None:
        if not bearer_token or not bearer_token.strip():
            raise ValueError("Authenticated bearer token is required for MCP tool calls.")
        self._bearer_token = bearer_token.strip()
        self._fastapi_app = fastapi_app
        self._mcp_path = mcp_path
        self._http_client: Optional[httpx.AsyncClient] = None
        self._transport_cm: Optional[Any] = None
        self._session_cm: Optional[Any] = None
        self._session: Optional[ClientSession] = None

    async def __aenter__(self) -> "MCPToolClient":
        target_app = self._fastapi_app
        if target_app is None:
            from app.main import app as main_app

            target_app = main_app

        transport = httpx.ASGITransport(app=target_app)
        self._http_client = httpx.AsyncClient(
            transport=transport,
            base_url="http://testserver",
            headers={"Authorization": f"Bearer {self._bearer_token}"},
            timeout=30.0,
        )
        self._transport_cm = streamable_http_client(
            f"http://testserver{self._mcp_path}",
            http_client=self._http_client,
        )
        read_stream, write_stream, _ = await self._transport_cm.__aenter__()
        self._session_cm = ClientSession(read_stream, write_stream)
        self._session = await self._session_cm.__aenter__()
        await self._session.initialize()
        return self

    async def __aexit__(self, exc_type: Any, exc_val: Any, exc_tb: Any) -> None:
        try:
            if self._session_cm is not None:
                await self._session_cm.__aexit__(exc_type, exc_val, exc_tb)
        finally:
            try:
                if self._transport_cm is not None:
                    await self._transport_cm.__aexit__(exc_type, exc_val, exc_tb)
            finally:
                if self._http_client is not None:
                    await self._http_client.aclose()

    async def list_tools(self) -> List[Dict[str, Any]]:
        """Return tool descriptors registered on the authenticated MCP server."""
        if self._session is None:
            raise RuntimeError("MCPToolClient must be used inside 'async with'.")
        response = await self._session.list_tools()
        tools: List[Dict[str, Any]] = []
        for tool in getattr(response, "tools", []) or []:
            tools.append(
                {
                    "name": tool.name,
                    "description": tool.description or "",
                    "parameters": tool.inputSchema or {"type": "object", "properties": {}},
                }
            )
        return tools

    async def call_tool(
        self,
        name: str,
        arguments: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """Invoke an MCP tool and return a normalized result dictionary."""
        if self._session is None:
            raise RuntimeError("MCPToolClient must be used inside 'async with'.")

        safe_args = dict(arguments or {})
        try:
            result = await self._session.call_tool(name, safe_args)
        except Exception as exc:
            return {
                "ok": False,
                "error": f"MCP tool '{name}' failed: {type(exc).__name__}",
            }

        payload = _extract_tool_payload(result)
        is_error = bool(getattr(result, "isError", False))
        if is_error:
            error_text = (
                payload.get("error")
                or payload.get("detail")
                or payload.get("message")
                or f"Tool '{name}' returned an error."
            )
            return {
                "ok": False,
                "error": str(error_text),
                "data": payload,
            }

        return {
            "ok": True,
            "data": payload,
        }
