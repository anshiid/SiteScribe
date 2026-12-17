from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, StringConstraints


class ChatRequest(BaseModel):
    message: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1500)]
    session_id: int | None = None
    provider: Literal["auto", "local", "external"] = "auto"


class StepOut(BaseModel):
    tool: str
    arguments: dict
    summary: str


class ActionOut(BaseModel):
    id: int
    tool: str
    description: str
    status: str
    arguments: dict
    result: str | None
    created_at: datetime


class ChatResponse(BaseModel):
    session_id: int
    answer: str
    steps: list[StepOut]
    pending_actions: list[ActionOut]
    provider: str | None
    model: str | None
    latency_ms: int
    fallback_used: bool


class SessionOut(BaseModel):
    id: int
    title: str
    created_at: datetime

    model_config = {"from_attributes": True}


class MessageOut(BaseModel):
    id: int
    role: str
    content: str
    created_at: datetime

    model_config = {"from_attributes": True}


class ClearRequest(BaseModel):
    """Send either ids (clear these chats) or clear_all (clear every chat of this project)."""

    ids: list[int] | None = None
    clear_all: bool = False
