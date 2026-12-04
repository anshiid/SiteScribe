from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, Field, StringConstraints

RiskCategory = Literal["schedule", "cost", "safety", "quality", "resource", "other"]
RiskSeverity = Literal["low", "medium", "high"]
RiskStatus = Literal["open", "mitigating", "resolved", "accepted"]
ReviewState = Literal["suggested", "confirmed", "rejected"]
Title = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=300)]


class RiskOut(BaseModel):
    id: int
    project_id: int
    title: str
    description: str | None
    category: str
    severity: str
    status: str
    review_state: str
    source: str
    owner_name: str | None
    owner_user_id: int | None
    mitigation: str | None
    document_id: int | None
    source_quote: str | None
    citation: str | None = None
    created_at: datetime

    model_config = {"from_attributes": True}


class RiskCreate(BaseModel):
    title: Title
    description: str | None = Field(default=None, max_length=5000)
    category: RiskCategory = "other"
    severity: RiskSeverity = "medium"
    status: RiskStatus = "open"
    owner_user_id: int | None = None
    owner_name: str | None = Field(default=None, max_length=120)
    mitigation: str | None = Field(default=None, max_length=5000)


class RiskUpdate(BaseModel):
    title: Title | None = None
    description: str | None = Field(default=None, max_length=5000)
    category: RiskCategory | None = None
    severity: RiskSeverity | None = None
    status: RiskStatus | None = None
    owner_user_id: int | None = None
    owner_name: str | None = Field(default=None, max_length=120)
    mitigation: str | None = Field(default=None, max_length=5000)
    review_state: ReviewState | None = None


class RiskExtractRequest(BaseModel):
    provider: Literal["auto", "local", "external"] = "auto"
