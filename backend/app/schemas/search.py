from typing import Annotated, Literal

from pydantic import BaseModel, Field, StringConstraints


class SearchRequest(BaseModel):
    query: Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=500)]
    top_k: int = Field(default=5, ge=1, le=20)
    doc_type: Literal["document", "meeting_notes"] | None = None


class SearchHitOut(BaseModel):
    chunk_id: int
    document_id: int
    filename: str
    doc_type: str
    page_number: int | None
    citation: str
    text: str
    score: float
    vector_rank: int | None
    keyword_rank: int | None
    vector_score: float | None
