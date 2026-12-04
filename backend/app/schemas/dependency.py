from datetime import datetime
from typing import Literal

from pydantic import BaseModel


class DependencyOut(BaseModel):
    id: int
    project_id: int
    task_id: int
    task_title: str
    depends_on_task_id: int
    depends_on_title: str
    review_state: str
    source: str
    document_id: int | None
    source_quote: str | None
    citation: str | None = None
    created_at: datetime


class DependencyCreate(BaseModel):
    task_id: int
    depends_on_task_id: int


class DependencyExtractRequest(BaseModel):
    provider: Literal["auto", "local", "external"] = "auto"
