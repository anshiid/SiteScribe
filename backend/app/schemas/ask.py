from typing import Annotated, Literal

from pydantic import BaseModel, Field, StringConstraints


class AskRequest(BaseModel):
    question: Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=1000)]
    top_k: int = Field(default=5, ge=1, le=8)
    doc_type: Literal["document", "meeting_notes"] | None = None
    provider: Literal["auto", "local", "external"] = "auto"


class CitationOut(BaseModel):
    marker: int
    document_id: int
    filename: str
    page_number: int | None
    citation: str
    text: str


class AskResponse(BaseModel):
    answer: str
    found: bool
    grounded: bool
    citations: list[CitationOut]
    retrieved: int
    provider: str | None
    model: str | None
    latency_ms: int | None
    fallback_used: bool
