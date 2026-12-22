"""Gemini AI conversational orchestrator invoking Twiggy Genie MCP tools."""

from __future__ import annotations

import asyncio
from datetime import datetime, timezone
import json
import random
from typing import Any, AsyncIterator, Awaitable, Callable, Dict, List, Optional

from google import genai
from google.genai import errors as genai_errors
from google.genai import types
from pymongo.database import Database

from app.agent.guardrails import (
    build_system_instruction,
    extract_budget_cap_from_text,
    is_explicit_order_confirmation,
    resolve_effective_budget,
    validate_add_to_cart_budget_guardrail,
    validate_place_order_guardrail,
    validate_preview_budget_guardrail,
    wrap_tool_output_for_model,
)
from app.agent.mcp_client import MCPToolClient
from app.config import Settings, get_settings
from app.database import get_database
from app.schemas.agent import AgentChatResponse, AgentToolCallRecord
from app.services.agent_session_service import (
    append_session_turn,
    get_or_create_session,
)
from app.services.exceptions import NotFoundError, ServiceError
from app.services.memory_service import get_user_memory, learn_from_user_message
from app.services.profile_service import get_user_profile

_CLARIFICATION_CUES = (
    "which ",
    "what kind",
    "what type",
    "what dish",
    "what cuisine",
    "what would you like",
    "in the mood",
    "would you like",
    "do you prefer",
    "any preference",
    "tell me what",
    "share your",
    "could you clarify",
    "please clarify",
    "please specify",
    "let me know",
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


def _extract_text_from_response(response: Any, *, strip: bool = True) -> str:
    """Extract assistant text from a Gemini GenerateContentResponse or streamed chunk."""
    text = getattr(response, "text", None)
    if isinstance(text, str) and (text.strip() if strip else text):
        return text.strip() if strip else text

    chunks: List[str] = []
    for candidate in getattr(response, "candidates", []) or []:
        content = getattr(candidate, "content", None)
        for part in getattr(content, "parts", []) or []:
            part_text = getattr(part, "text", None)
            if isinstance(part_text, str) and (part_text.strip() if strip else part_text):
                chunks.append(part_text.strip() if strip else part_text)
    joined = ("\n" if strip else "").join(chunks)
    return joined.strip() if strip else joined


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


def _detect_clarification(
    reply: str,
    tools_called: List[AgentToolCallRecord],
    *,
    requires_confirmation: bool = False,
) -> bool:
    """Identify whether the assistant asked a clarifying question instead of placing/modifying an order."""
    if requires_confirmation:
        return False
    mutating_succeeded = any(
        t.tool_name in {"add_to_cart", "preview_order", "place_order", "cancel_order"}
        and t.succeeded
        for t in tools_called
    )
    if mutating_succeeded:
        return False
    lowered = reply.lower()
    if "?" in reply:
        return True
    return any(cue in lowered for cue in _CLARIFICATION_CUES)


async def _execute_agent_turn(
    *,
    user_id: str,
    bearer_token: str,
    user_message: str,
    session_id: Optional[str] = None,
    db: Optional[Database] = None,
    gemini_client: Optional[Any] = None,
    fastapi_app: Optional[Any] = None,
    stream_tokens: bool = False,
    emit: Optional[Callable[[str, Dict[str, Any]], Awaitable[None]]] = None,
) -> AgentChatResponse:
    """Execute one authenticated multi-turn Gemini + MCP conversation turn with optional event emission."""
    settings = get_settings()
    if gemini_client is None:
        gemini_client = create_gemini_client(settings)

    async def _notify(event_name: str, payload: Dict[str, Any]) -> None:
        if emit is not None:
            await emit(event_name, payload)

    session = get_or_create_session(user_id=user_id, session_id=session_id, db=db)
    resolved_session_id = session["session_id"]

    try:
        profile = get_user_profile(user_id=user_id, actor_user_id=user_id, db=db)
    except NotFoundError:
        profile = None

    learn_from_user_message(user_id=user_id, user_message=user_message, db=db)
    memory = get_user_memory(user_id=user_id, actor_user_id=user_id, db=db)

    turn_budget_cap = extract_budget_cap_from_text(user_message)
    effective_budget, persisted_chat_cap = resolve_effective_budget(
        profile_budget=profile.get("budget") if profile else None,
        session_budget_cap=session.get("budget_cap"),
        turn_budget_cap=turn_budget_cap,
    )

    pending_confirmation: Optional[Dict[str, Any]] = session.get("pending_confirmation")
    system_instruction = build_system_instruction(
        profile,
        pending_confirmation,
        memory=memory,
        effective_budget=effective_budget,
    )
    contents = _build_gemini_contents(session.get("messages") or [], user_message)

    tools_called: List[AgentToolCallRecord] = []
    preview_called_this_turn = False
    reply_text = ""
    deferred_error: Optional[AgentServiceError] = None

    await _notify("status", {"phase": "connecting_mcp", "session_id": resolved_session_id})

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

            for iteration in range(settings.agent_max_tool_iterations):
                await _notify("status", {"phase": "thinking", "iteration": iteration + 1})
                function_calls: List[Any] = []
                streamed_text_chunks: List[str] = []
                fc_contents: List[Any] = []

                try:
                    max_attempts = 4
                    for attempt in range(max_attempts):
                        try:
                            use_native_stream = (
                                stream_tokens
                                and hasattr(gemini_client.aio.models, "generate_content_stream")
                            )
                            if use_native_stream:
                                streamed_text_chunks = []
                                function_calls = []
                                fc_contents = []
                                async for chunk in await gemini_client.aio.models.generate_content_stream(
                                    model=settings.gemini_model,
                                    contents=contents,
                                    config=generate_config,
                                ):
                                    chunk_calls = _extract_function_calls(chunk)
                                    if chunk_calls:
                                        function_calls.extend(chunk_calls)
                                        chunk_cands = getattr(chunk, "candidates", None) or []
                                        if chunk_cands and getattr(chunk_cands[0], "content", None) is not None:
                                            fc_contents.append(chunk_cands[0].content)
                                    else:
                                        chunk_text = _extract_text_from_response(chunk, strip=False)
                                        if chunk_text:
                                            streamed_text_chunks.append(chunk_text)
                                            await _notify("delta", {"text": chunk_text})
                            else:
                                response = await gemini_client.aio.models.generate_content(
                                    model=settings.gemini_model,
                                    contents=contents,
                                    config=generate_config,
                                )
                                function_calls = _extract_function_calls(response)
                                if not function_calls:
                                    reply_text = _extract_text_from_response(response)
                                    if stream_tokens and reply_text:
                                        for idx in range(0, len(reply_text), 24):
                                            await _notify("delta", {"text": reply_text[idx : idx + 24]})
                                else:
                                    cands = getattr(response, "candidates", []) or []
                                    if cands and getattr(cands[0], "content", None) is not None:
                                        fc_contents = [cands[0].content]
                            break
                        except genai_errors.APIError as exc:
                            code = getattr(exc, "code", None)
                            if code in {500, 502, 503, 504} and attempt < max_attempts - 1:
                                delay = min(8.0, (1.5 * (2**attempt)) + random.uniform(0.1, 0.5))
                                await asyncio.sleep(delay)
                                continue
                            raise
                except genai_errors.APIError as exc:
                    code = getattr(exc, "code", None)
                    if code == 429:
                        raise AgentServiceError(
                            "Gemini AI rate limit exceeded. Please retry shortly.",
                            status_code=429,
                        ) from exc
                    raise AgentServiceError(
                        f"Gemini AI provider returned transient HTTP {code or 503} while generating a response.",
                        status_code=503,
                    ) from exc
                except Exception as exc:
                    raise AgentServiceError(
                        "Gemini AI service is currently unavailable.",
                        status_code=503,
                    ) from exc

                if not function_calls:
                    if streamed_text_chunks:
                        reply_text = "".join(streamed_text_chunks).strip()
                    break

                if fc_contents:
                    contents.extend(fc_contents)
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

                    await _notify(
                        "tool_start",
                        {"tool_name": tool_name or "unknown", "arguments": safe_args},
                    )

                    if tool_name not in allowed_tool_names:
                        err_msg = f"Unsupported tool '{tool_name}' is not available."
                        record = AgentToolCallRecord(
                            tool_name=tool_name or "unknown",
                            arguments=safe_args,
                            succeeded=False,
                            blocked_by_guardrail=True,
                            error_message=err_msg,
                        )
                        tools_called.append(record)
                        await _notify("tool_result", record.model_dump())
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
                        record = AgentToolCallRecord(
                            tool_name=tool_name,
                            arguments=safe_args,
                            succeeded=False,
                            blocked_by_guardrail=True,
                            error_message=err_msg,
                        )
                        tools_called.append(record)
                        await _notify("tool_result", record.model_dump())
                        response_parts.append(
                            types.Part.from_function_response(
                                name=tool_name,
                                response={"ok": False, "error": err_msg},
                            )
                        )
                        continue

                    if tool_name == "add_to_cart":
                        guard_db = db if db is not None else get_database()
                        budget_block = validate_add_to_cart_budget_guardrail(
                            user_id=user_id,
                            dish_id=safe_args.get("dish_id"),
                            quantity=safe_args.get("quantity", 1),
                            effective_budget=effective_budget,
                            replace_quantity=bool(safe_args.get("replace_quantity", False)),
                            replace_cart=bool(safe_args.get("replace_cart", False)),
                            db=guard_db,
                        )
                        if budget_block is not None:
                            record = AgentToolCallRecord(
                                tool_name=tool_name,
                                arguments=safe_args,
                                succeeded=False,
                                blocked_by_guardrail=True,
                                error_message=budget_block,
                            )
                            tools_called.append(record)
                            await _notify("tool_result", record.model_dump())
                            response_parts.append(
                                types.Part.from_function_response(
                                    name=tool_name,
                                    response={
                                        "ok": False,
                                        "blocked_by_guardrail": True,
                                        "error": budget_block,
                                    },
                                )
                            )
                            continue

                    if tool_name == "place_order":
                        block_reason = validate_place_order_guardrail(
                            tool_args=safe_args,
                            user_message=user_message,
                            pending_confirmation=pending_confirmation,
                            preview_called_this_turn=preview_called_this_turn,
                            effective_budget=effective_budget,
                        )
                        if block_reason is not None:
                            record = AgentToolCallRecord(
                                tool_name=tool_name,
                                arguments=safe_args,
                                succeeded=False,
                                blocked_by_guardrail=True,
                                error_message=block_reason,
                            )
                            tools_called.append(record)
                            await _notify("tool_result", record.model_dump())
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

                    if (
                        tool_name == "preview_order"
                        and pending_confirmation
                        and pending_confirmation.get("confirmation_id")
                        and not preview_called_this_turn
                        and not any(
                            t.succeeded and t.tool_name == "add_to_cart"
                            for t in tools_called
                        )
                        and is_explicit_order_confirmation(user_message)
                    ):
                        reused_preview = {
                            "ok": True,
                            "data": {
                                "confirmation_id": pending_confirmation["confirmation_id"],
                                "grand_total": pending_confirmation.get("grand_total"),
                                "requires_explicit_confirmation": bool(
                                    pending_confirmation.get("requires_explicit_confirmation")
                                ),
                                "expires_at": pending_confirmation.get("expires_at"),
                                "note": (
                                    "Existing preview confirmation_id is already active. "
                                    "Proceed directly to place_order with this confirmation_id."
                                ),
                            },
                        }
                        record = AgentToolCallRecord(
                            tool_name=tool_name,
                            arguments=safe_args,
                            succeeded=True,
                            blocked_by_guardrail=False,
                        )
                        tools_called.append(record)
                        await _notify("tool_result", record.model_dump())
                        response_parts.append(
                            types.Part.from_function_response(
                                name=tool_name,
                                response=wrap_tool_output_for_model(tool_name, reused_preview),
                            )
                        )
                        continue

                    tool_result = await mcp.call_tool(tool_name, safe_args)
                    succeeded = bool(tool_result.get("ok"))
                    err_msg = tool_result.get("error") if not succeeded else None
                    blocked_by_guardrail = False

                    if succeeded:
                        data = tool_result.get("data") or {}
                        if tool_name == "preview_order" and isinstance(data, dict):
                            preview_budget_err = validate_preview_budget_guardrail(
                                data, effective_budget
                            )
                            if preview_budget_err is not None:
                                succeeded = False
                                blocked_by_guardrail = True
                                err_msg = preview_budget_err
                                pending_confirmation = None
                                tool_result = {
                                    "ok": False,
                                    "blocked_by_guardrail": True,
                                    "error": preview_budget_err,
                                }
                            else:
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

                    record = AgentToolCallRecord(
                        tool_name=tool_name,
                        arguments=safe_args,
                        succeeded=succeeded,
                        blocked_by_guardrail=blocked_by_guardrail,
                        error_message=err_msg,
                    )
                    tools_called.append(record)
                    await _notify("tool_result", record.model_dump())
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
        if stream_tokens:
            await _notify("delta", {"text": reply_text})

    persisted_tools = [record.model_dump() for record in tools_called]
    updated_session = append_session_turn(
        user_id=user_id,
        session_id=resolved_session_id,
        user_message=user_message,
        assistant_reply=reply_text,
        tools_called=persisted_tools,
        pending_confirmation=pending_confirmation,
        budget_cap=persisted_chat_cap,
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
        clarification_requested=_detect_clarification(
            reply_text,
            tools_called,
            requires_confirmation=pending_confirmation is not None,
        ),
        created_at=updated_session.get("updated_at") or datetime.now(timezone.utc),
    )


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
    return await _execute_agent_turn(
        user_id=user_id,
        bearer_token=bearer_token,
        user_message=user_message,
        session_id=session_id,
        db=db,
        gemini_client=gemini_client,
        fastapi_app=fastapi_app,
        stream_tokens=False,
        emit=None,
    )


async def run_agent_chat_stream(
    *,
    user_id: str,
    bearer_token: str,
    user_message: str,
    session_id: Optional[str] = None,
    db: Optional[Database] = None,
    gemini_client: Optional[Any] = None,
    fastapi_app: Optional[Any] = None,
) -> AsyncIterator[str]:
    """Stream SSE events (status, tool_start, tool_result, delta, done, error) for one turn."""
    queue: asyncio.Queue[Optional[str]] = asyncio.Queue()

    def _sse(event_name: str, data: Dict[str, Any]) -> str:
        return f"event: {event_name}\ndata: {json.dumps(data, default=str)}\n\n"

    async def _emit(event_name: str, data: Dict[str, Any]) -> None:
        await queue.put(_sse(event_name, data))

    async def _driver() -> None:
        try:
            final_response = await _execute_agent_turn(
                user_id=user_id,
                bearer_token=bearer_token,
                user_message=user_message,
                session_id=session_id,
                db=db,
                gemini_client=gemini_client,
                fastapi_app=fastapi_app,
                stream_tokens=True,
                emit=_emit,
            )
            await queue.put(_sse("done", final_response.model_dump(mode="json")))
        except ServiceError as exc:
            await queue.put(
                _sse(
                    "error",
                    {"detail": exc.message, "status_code": exc.status_code},
                )
            )
        except Exception:
            await queue.put(
                _sse(
                    "error",
                    {
                        "detail": "AI assistant encountered an unexpected error.",
                        "status_code": 503,
                    },
                )
            )
        finally:
            await queue.put(None)

    task = asyncio.create_task(_driver())
    try:
        while True:
            item = await queue.get()
            if item is None:
                break
            yield item
    finally:
        if not task.done():
            task.cancel()
