"""Gemini AI conversational orchestrator invoking Twiggy Genie MCP tools."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from google import genai
from google.genai import errors as genai_errors
from google.genai import types
from pymongo.database import Database

from app.agent.guardrails import (
    build_system_instruction,
    validate_place_order_guardrail,
    wrap_tool_output_for_model,
)
from app.agent.mcp_client import MCPToolClient
from app.config import Settings, get_settings
from app.schemas.agent import AgentChatResponse, AgentToolCallRecord
from app.services.agent_session_service import (
    append_session_turn,
    get_or_create_session,
)
from app.services.exceptions import NotFoundError, ServiceError
from app.services.profile_service import get_user_profile

_CLARIFICATION_CUES = (
    "which ",
    "what kind",
    "what would you like",
    "could you clarify",
    "please clarify",
    "please specify",
    "let me know which",
    "which dish",
    "which restaurant",
    "which city",
    "confirm",
)


class AgentServiceError(ServiceError):
    """Domain error raised for Gemini AI configuration or provider failures."""


def create_gemini_client(settings: Settings) -> genai.Client:
    """Instantiate the official Google GenAI SDK client from settings."""
    if not settings.is_gemini_configured() or settings.gemini_api_key is None:
        raise AgentServiceError(
            "Gemini AI agent is not configured. Please set GEMINI_API_KEY.",
            status_code=503,
        )
    return genai.Client(api_key=settings.gemini_api_key.get_secret_value())


def _build_gemini_contents(
    prior_messages: List[Dict[str, Any]],
    user_message: str,
) -> List[types.Content]:
    """Convert stored user/assistant turns into Gemini Content objects (no secrets)."""
    contents: List[types.Content] = []
    for entry in prior_messages[-20:]:
        role = entry.get("role")
        text = str(entry.get("content") or "").strip()
        if not text:
            continue
        gemini_role = "model" if role == "assistant" else "user"
        contents.append(
            types.Content(
                role=gemini_role,
                parts=[types.Part.from_text(text=text)],
            )
        )

    contents.append(
        types.Content(
            role="user",
            parts=[types.Part.from_text(text=user_message)],
        )
    )
    return contents


def _extract_text_from_response(response: Any) -> str:
    """Extract clean assistant text from a Gemini GenerateContentResponse."""
    text = getattr(response, "text", None)
    if isinstance(text, str) and text.strip():
        return text.strip()

    chunks: List[str] = []
    for candidate in getattr(response, "candidates", []) or []:
        content = getattr(candidate, "content", None)
        for part in getattr(content, "parts", []) or []:
            part_text = getattr(part, "text", None)
            if isinstance(part_text, str) and part_text.strip():
                chunks.append(part_text.strip())
    return "\n".join(chunks).strip()


def _extract_function_calls(response: Any) -> List[Any]:
    """Extract native function_call parts from a Gemini response."""
    direct = getattr(response, "function_calls", None)
    if direct:
        return list(direct)

    calls: List[Any] = []
    for candidate in getattr(response, "candidates", []) or []:
        content = getattr(candidate, "content", None)
        for part in getattr(content, "parts", []) or []:
            fc = getattr(part, "function_call", None)
            if fc is not None:
                calls.append(fc)
    return calls


def _sanitize_logged_args(arguments: Dict[str, Any]) -> Dict[str, Any]:
    """Drop any sensitive keys if a model ever hallucinated them into tool arguments."""
    blocked_keys = {"token", "jwt", "authorization", "password", "api_key", "secret"}
    return {
        str(k): v
        for k, v in arguments.items()
        if str(k).lower() not in blocked_keys
    }


def _detect_clarification(reply: str, tools_called: List[AgentToolCallRecord]) -> bool:
    """Identify whether the assistant asked a clarifying question instead of executing."""
    lowered = reply.lower()
    if "?" not in reply:
        return False
    if not tools_called:
        return True
    return any(cue in lowered for cue in _CLARIFICATION_CUES)


async def run_agent_chat(
    *,
    user_id: str,
    bearer_token: str,
    user_message: str,
    session_id: Optional[str] = None,
    db: Optional[Database] = None,
    gemini_client: Optional[Any] = None,
    fastapi_app: Optional[Any] = None,
) -> AgentChatResponse:
    """Execute one authenticated multi-turn Gemini + MCP conversation turn."""
    settings = get_settings()
    if gemini_client is None:
        gemini_client = create_gemini_client(settings)

    session = get_or_create_session(user_id=user_id, session_id=session_id, db=db)
    resolved_session_id = session["session_id"]

    try:
        profile = get_user_profile(user_id=user_id, actor_user_id=user_id, db=db)
    except NotFoundError:
        profile = None

    pending_confirmation: Optional[Dict[str, Any]] = session.get("pending_confirmation")
    system_instruction = build_system_instruction(profile, pending_confirmation)
    contents = _build_gemini_contents(session.get("messages") or [], user_message)

    tools_called: List[AgentToolCallRecord] = []
    preview_called_this_turn = False
    reply_text = ""
    deferred_error: Optional[AgentServiceError] = None

    async with MCPToolClient(bearer_token=bearer_token, fastapi_app=fastapi_app) as mcp:
        try:
            mcp_tools = await mcp.list_tools()
            allowed_tool_names = {tool["name"] for tool in mcp_tools}
            declarations = [
                types.FunctionDeclaration(
                    name=tool["name"],
                    description=tool["description"],
                    parameters_json_schema=tool["parameters"],
                )
                for tool in mcp_tools
            ]
            tool_config = (
                types.Tool(function_declarations=declarations) if declarations else None
            )
            generate_config = types.GenerateContentConfig(
                system_instruction=system_instruction,
                tools=[tool_config] if tool_config is not None else None,
                temperature=0.2,
            )

            for _ in range(settings.agent_max_tool_iterations):
                try:
                    response = await gemini_client.aio.models.generate_content(
                        model=settings.gemini_model,
                        contents=contents,
                        config=generate_config,
                    )
                except genai_errors.APIError as exc:
                    code = getattr(exc, "code", None)
                    if code == 429:
                        raise AgentServiceError(
                            "Gemini AI rate limit exceeded. Please retry shortly.",
                            status_code=429,
                        ) from exc
                    raise AgentServiceError(
                        "Gemini AI provider returned an error while generating a response.",
                        status_code=503,
                    ) from exc
                except Exception as exc:
                    raise AgentServiceError(
                        "Gemini AI service is currently unavailable.",
                        status_code=503,
                    ) from exc

                function_calls = _extract_function_calls(response)
                if not function_calls:
                    reply_text = _extract_text_from_response(response)
                    break

                candidates = getattr(response, "candidates", []) or []
                if candidates and getattr(candidates[0], "content", None) is not None:
                    contents.append(candidates[0].content)
                else:
                    contents.append(
                        types.Content(
                            role="model",
                            parts=[
                                types.Part(function_call=fc)
                                for fc in function_calls
                            ],
                        )
                    )

                response_parts: List[types.Part] = []
                for fc in function_calls:
                    tool_name = str(getattr(fc, "name", "") or "")
                    raw_args = dict(getattr(fc, "args", None) or {})
                    safe_args = _sanitize_logged_args(raw_args)

                    if tool_name not in allowed_tool_names:
                        err_msg = f"Unsupported tool '{tool_name}' is not available."
                        tools_called.append(
                            AgentToolCallRecord(
                                tool_name=tool_name or "unknown",
                                arguments=safe_args,
                                succeeded=False,
                                blocked_by_guardrail=True,
                                error_message=err_msg,
                            )
                        )
                        response_parts.append(
                            types.Part.from_function_response(
                                name=tool_name or "unknown",
                                response={"ok": False, "error": err_msg},
                            )
                        )
                        continue

                    if "user_id" in raw_args:
                        err_msg = (
                            "Tool argument 'user_id' is forbidden; user identity is "
                            "derived exclusively from the authenticated JWT."
                        )
                        tools_called.append(
                            AgentToolCallRecord(
                                tool_name=tool_name,
                                arguments=safe_args,
                                succeeded=False,
                                blocked_by_guardrail=True,
                                error_message=err_msg,
                            )
                        )
                        response_parts.append(
                            types.Part.from_function_response(
                                name=tool_name,
                                response={"ok": False, "error": err_msg},
                            )
                        )
                        continue

                    if tool_name == "place_order":
                        block_reason = validate_place_order_guardrail(
                            tool_args=safe_args,
                            user_message=user_message,
                            pending_confirmation=pending_confirmation,
                            preview_called_this_turn=preview_called_this_turn,
                        )
                        if block_reason is not None:
                            tools_called.append(
                                AgentToolCallRecord(
                                    tool_name=tool_name,
                                    arguments=safe_args,
                                    succeeded=False,
                                    blocked_by_guardrail=True,
                                    error_message=block_reason,
                                )
                            )
                            response_parts.append(
                                types.Part.from_function_response(
                                    name=tool_name,
                                    response={
                                        "ok": False,
                                        "blocked_by_guardrail": True,
                                        "error": block_reason,
                                    },
                                )
                            )
                            continue

                    tool_result = await mcp.call_tool(tool_name, safe_args)
                    succeeded = bool(tool_result.get("ok"))
                    err_msg = tool_result.get("error") if not succeeded else None

                    if succeeded:
                        data = tool_result.get("data") or {}
                        if tool_name == "preview_order" and isinstance(data, dict):
                            conf_id = data.get("confirmation_id")
                            if conf_id:
                                pending_confirmation = {
                                    "confirmation_id": conf_id,
                                    "requires_explicit_confirmation": bool(
                                        data.get("requires_explicit_confirmation")
                                    ),
                                    "grand_total": data.get("grand_total"),
                                    "expires_at": data.get("expires_at"),
                                }
                                preview_called_this_turn = True
                        elif tool_name in {
                            "add_to_cart",
                            "place_order",
                        }:
                            pending_confirmation = None

                    tools_called.append(
                        AgentToolCallRecord(
                            tool_name=tool_name,
                            arguments=safe_args,
                            succeeded=succeeded,
                            blocked_by_guardrail=False,
                            error_message=err_msg,
                        )
                    )
                    wrapped = wrap_tool_output_for_model(tool_name, tool_result)
                    response_parts.append(
                        types.Part.from_function_response(
                            name=tool_name,
                            response=wrapped,
                        )
                    )

                contents.append(types.Content(role="user", parts=response_parts))
        except AgentServiceError as exc:
            deferred_error = exc

    if deferred_error is not None:
        raise deferred_error

    if not reply_text:
        reply_text = (
            "I completed checking the available tool steps. Please let me know how you "
            "would like to proceed."
        )

    persisted_tools = [record.model_dump() for record in tools_called]
    updated_session = append_session_turn(
        user_id=user_id,
        session_id=resolved_session_id,
        user_message=user_message,
        assistant_reply=reply_text,
        tools_called=persisted_tools,
        pending_confirmation=pending_confirmation,
        db=db,
    )

    return AgentChatResponse(
        session_id=resolved_session_id,
        user_id=user_id,
        reply=reply_text,
        model=settings.gemini_model,
        tools_called=tools_called,
        requires_confirmation=pending_confirmation is not None,
        pending_confirmation_id=(
            pending_confirmation.get("confirmation_id")
            if pending_confirmation
            else None
        ),
        clarification_requested=_detect_clarification(reply_text, tools_called),
        created_at=updated_session.get("updated_at") or datetime.now(timezone.utc),
    )
