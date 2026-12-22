"""Authenticated REST API routes for the Gemini conversational AI agent."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request, Response, status
from fastapi.responses import StreamingResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pymongo.database import Database

from app.agent.orchestrator import run_agent_chat, run_agent_chat_stream
from app.api.dependencies import get_current_user, get_db
from app.schemas.agent import (
    AgentChatRequest,
    AgentChatResponse,
    AgentSessionDetailResponse,
    AgentSessionListResponse,
)
from app.services.agent_session_service import (
    delete_user_session,
    get_user_session,
    list_user_sessions,
)

router = APIRouter(prefix="/api/agent", tags=["agent"])
_bearer_scheme = HTTPBearer(auto_error=True)


@router.post("/chat", response_model=AgentChatResponse)
async def chat_with_agent(
    payload: AgentChatRequest,
    request: Request,
    current_user: dict = Depends(get_current_user),
    credentials: HTTPAuthorizationCredentials = Depends(_bearer_scheme),
    db: Database = Depends(get_db),
):
    """Send a natural-language ordering message to the Gemini AI agent."""
    return await run_agent_chat(
        user_id=current_user["id"],
        bearer_token=credentials.credentials,
        user_message=payload.message,
        session_id=payload.session_id,
        db=db,
        fastapi_app=request.app,
    )


@router.post("/chat/stream")
async def stream_chat_with_agent(
    payload: AgentChatRequest,
    request: Request,
    current_user: dict = Depends(get_current_user),
    credentials: HTTPAuthorizationCredentials = Depends(_bearer_scheme),
    db: Database = Depends(get_db),
):
    """Stream AI assistant progress, MCP tool execution traces, and text deltas over SSE."""
    return StreamingResponse(
        run_agent_chat_stream(
            user_id=current_user["id"],
            bearer_token=credentials.credentials,
            user_message=payload.message,
            session_id=payload.session_id,
            db=db,
            fastapi_app=request.app,
        ),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@router.get("/sessions", response_model=AgentSessionListResponse)
def list_agent_sessions(
    current_user: dict = Depends(get_current_user),
    db: Database = Depends(get_db),
):
    """List conversation sessions belonging to the authenticated user."""
    return list_user_sessions(user_id=current_user["id"], db=db)


@router.get("/sessions/{session_id}", response_model=AgentSessionDetailResponse)
def get_agent_session_detail(
    session_id: str,
    current_user: dict = Depends(get_current_user),
    db: Database = Depends(get_db),
):
    """Retrieve one user-owned conversation session with message history."""
    return get_user_session(
        user_id=current_user["id"],
        session_id=session_id,
        db=db,
    )


@router.delete("/sessions/{session_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_agent_session(
    session_id: str,
    current_user: dict = Depends(get_current_user),
    db: Database = Depends(get_db),
):
    """Delete one conversation session owned by the authenticated user."""
    delete_user_session(
        user_id=current_user["id"],
        session_id=session_id,
        db=db,
    )
    return Response(status_code=status.HTTP_204_NO_CONTENT)
