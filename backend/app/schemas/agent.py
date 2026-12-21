"""Pydantic schemas for the Gemini conversational AI agent API."""

from datetime import datetime
from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator


class AgentChatRequest(BaseModel):
    """Authenticated user message sent to the conversational ordering agent."""

    model_config = ConfigDict(extra="forbid")

    message: str = Field(..., min_length=1, max_length=2000)
    session_id: Optional[str] = Field(default=None, min_length=1, max_length=64)

    @field_validator("message")
    @classmethod
    def clean_message(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Message cannot be blank.")
        return cleaned


class AgentToolCallRecord(BaseModel):
    """Trace entry describing a single MCP tool call made during a turn."""

    tool_name: str
    arguments: Dict[str, Any] = Field(default_factory=dict)
    succeeded: bool
    blocked_by_guardrail: bool = False
    error_message: Optional[str] = None


class AgentMessageEntry(BaseModel):
    """Single message turn stored in a user-scoped conversation session."""

    role: Literal["user", "assistant"]
    content: str
    tools_called: List[AgentToolCallRecord] = Field(default_factory=list)
    created_at: datetime


class AgentChatResponse(BaseModel):
    """Response returned from a conversational turn with the Gemini agent."""

    session_id: str
    user_id: str
    reply: str
    model: str
    tools_called: List[AgentToolCallRecord] = Field(default_factory=list)
    requires_confirmation: bool = False
    pending_confirmation_id: Optional[str] = None
    clarification_requested: bool = False
    created_at: datetime


class AgentSessionSummary(BaseModel):
    """Summary metadata for one of the authenticated user's sessions."""

    session_id: str
    user_id: str
    message_count: int
    pending_confirmation_id: Optional[str] = None
    created_at: datetime
    updated_at: datetime


class AgentSessionListResponse(BaseModel):
    """List of conversation sessions owned by the authenticated user."""

    items: List[AgentSessionSummary]
    total: int


class AgentSessionDetailResponse(AgentSessionSummary):
    """Full user-scoped conversation history for a session."""

    messages: List[AgentMessageEntry]
