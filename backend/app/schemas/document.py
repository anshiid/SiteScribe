from datetime import datetime

from pydantic import BaseModel


class DocumentOut(BaseModel):
    id: int
    project_id: int
    uploaded_by: int
    filename: str
    file_type: str
    doc_type: str
    size_bytes: int
    status: str
    error: str | None
    page_count: int | None
    chunk_count: int
    created_at: datetime
    processed_at: datetime | None

    model_config = {"from_attributes": True}


class ChunkOut(BaseModel):
    id: int
    chunk_index: int
    page_number: int | None
    text: str

    model_config = {"from_attributes": True}
