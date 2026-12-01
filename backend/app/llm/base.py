from dataclasses import dataclass


class LLMError(Exception):
    """A model call failed in a way that is safe to show to the user."""


@dataclass
class LLMResult:
    text: str
    provider: str
    model: str
    latency_ms: int
    prompt_tokens: int | None = None
    completion_tokens: int | None = None
    fallback_used: bool = False
