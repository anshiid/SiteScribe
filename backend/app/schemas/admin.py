from pydantic import BaseModel


class WorkspaceOut(BaseModel):
    id: int
    name: str
    allow_external_llm: bool
    external_llm_configured: bool
    llm_mode: str


class WorkspaceUpdate(BaseModel):
    allow_external_llm: bool


class UsageRow(BaseModel):
    provider: str
    model: str
    calls: int
    successes: int
    avg_latency_ms: float | None
    prompt_tokens: int
    completion_tokens: int
