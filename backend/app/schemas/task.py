from datetime import date, datetime
from typing import Annotated, Literal

from pydantic import BaseModel, Field, StringConstraints

TaskStatus = Literal["open", "in_progress", "done", "blocked"]
Priority = Literal["low", "medium", "high"]
ReviewState = Literal["suggested", "confirmed", "rejected"]
Title = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=300)]


class TaskOut(BaseModel):
    id: int
    project_id: int
    title: str
    description: str | None
    owner_name: str | None
    owner_user_id: int | None
    due_date: date | None
    due_text: str | None
    priority: str | None
    status: str
    review_state: str
    source: str
    document_id: int | None
    source_quote: str | None
    citation: str | None = None
    created_at: datetime

    model_config = {"from_attributes": True}


class TaskCreate(BaseModel):
    title: Title
    description: str | None = Field(default=None, max_length=5000)
    owner_user_id: int | None = None
    owner_name: str | None = Field(default=None, max_length=120)
    due_date: date | None = None
    priority: Priority | None = None
    status: TaskStatus = "open"


class TaskUpdate(BaseModel):
    title: Title | None = None
    description: str | None = Field(default=None, max_length=5000)
    owner_user_id: int | None = None
    owner_name: str | None = Field(default=None, max_length=120)
    due_date: date | None = None
    priority: Priority | None = None
    status: TaskStatus | None = None
    review_state: ReviewState | None = None


class ReviewRequest(BaseModel):
    ids: list[int] = Field(min_length=1, max_length=200)
    review_state: Literal["confirmed", "rejected"]


class ExtractRequest(BaseModel):
    provider: Literal["auto", "local", "external"] = "auto"
    reference_date: date | None = None


class RunOut(BaseModel):
    id: int
    document_id: int
    kind: str = "tasks"
    status: str
    provider: str | None
    model: str | None
    chunks_processed: int
    chunks_failed: int
    tasks_found: int
    dropped: int
    error: str | None
    started_at: datetime
    finished_at: datetime | None

    model_config = {"from_attributes": True}
