import time

from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.models import LLMUsageLog, Workspace
from app.llm.base import LLMError, LLMResult
from app.llm.openai_compat import OpenAICompatibleProvider


class ExternalAIDisabled(Exception):
    """External AI was requested but is not allowed for this workspace."""


class AllProvidersFailed(Exception):
    def __init__(self, attempts: list[str]):
        super().__init__("; ".join(attempts))
        self.attempts = attempts


def _is_thinking_model(name: str) -> bool:
    lowered = name.lower()
    return "qwen3" in lowered and "instruct" not in lowered


def build_ollama() -> OpenAICompatibleProvider:
    thinking = _is_thinking_model(settings.ollama_model)
    return OpenAICompatibleProvider(
        "ollama",
        settings.ollama_base_url,
        settings.ollama_model,
        timeout=settings.ollama_timeout_seconds,
        no_think=thinking,
        reasoning_effort=(settings.ollama_reasoning_effort or None) if thinking else None,
    )


def build_ifm() -> OpenAICompatibleProvider:
    return OpenAICompatibleProvider(
        "ifm",
        settings.ifm_base_url,
        settings.ifm_model,
        api_key=settings.ifm_api_key,
        timeout=settings.ifm_timeout_seconds,
    )


def external_available(workspace: Workspace) -> bool:
    return bool(settings.ifm_api_key) and workspace.allow_external_llm


def build_chain(workspace: Workspace, task_weight: str, prefer: str) -> list:
    """Which providers to try, in order."""
    if prefer == "local":
        return [build_ollama()]
    if prefer == "external":
        if not external_available(workspace):
            raise ExternalAIDisabled()
        return [build_ifm()]  # explicit request: no silent fallback
    if settings.llm_provider == "ollama" or not external_available(workspace):
        return [build_ollama()]
    if settings.llm_provider == "ifm":
        return [build_ifm(), build_ollama()]
    # hybrid: only heavy tasks use the external model
    return [build_ifm(), build_ollama()] if task_weight == "heavy" else [build_ollama()]


def _log(
    db: Session,
    workspace_id: int,
    user_id: int | None,
    task: str,
    provider,
    *,
    attempt: int,
    success: bool,
    latency_ms: int,
    result: LLMResult | None = None,
    error: str | None = None,
) -> None:
    db.add(
        LLMUsageLog(
            workspace_id=workspace_id,
            user_id=user_id,
            task=task,
            provider=provider.name,
            model=provider.model,
            success=success,
            attempt=attempt,
            latency_ms=latency_ms,
            prompt_tokens=result.prompt_tokens if result else None,
            completion_tokens=result.completion_tokens if result else None,
            error=error,
        )
    )
    db.commit()


def run_chat(
    db: Session,
    *,
    workspace: Workspace,
    user_id: int | None,
    task: str,
    task_weight: str,
    messages: list[dict],
    prefer: str = "auto",
    **options,
) -> LLMResult:
    chain = build_chain(workspace, task_weight, prefer)
    attempts: list[str] = []
    for index, provider in enumerate(chain):
        started = time.perf_counter()
        try:
            result = provider.chat(messages, **options)
        except LLMError as exc:
            elapsed = int((time.perf_counter() - started) * 1000)
            _log(db, workspace.id, user_id, task, provider, attempt=index, success=False,
                 latency_ms=elapsed, error=str(exc)[:300])
            attempts.append(str(exc))
            continue
        _log(db, workspace.id, user_id, task, provider, attempt=index, success=True,
             latency_ms=result.latency_ms, result=result)
        result.fallback_used = index > 0
        return result
    raise AllProvidersFailed(attempts)
