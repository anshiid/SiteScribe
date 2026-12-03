import re
import time

import httpx

from app.llm.base import LLMError, LLMResult

_THINK_BLOCK = re.compile(r"<think>.*?</think>", re.DOTALL | re.IGNORECASE)


class OpenAICompatibleProvider:
    """Talks to any server that implements /chat/completions (Ollama, IFM, and others)."""

    def __init__(
        self,
        name: str,
        base_url: str,
        model: str,
        api_key: str = "",
        timeout: float = 60.0,
        no_think: bool = False,
        reasoning_effort: str | None = None,
    ):
        self.name = name
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.api_key = api_key
        self.timeout = timeout
        self.no_think = no_think
        self.reasoning_effort = reasoning_effort

    def _prepare(self, messages: list[dict]) -> list[dict]:
        prepared = [dict(message) for message in messages]
        if self.no_think and prepared and prepared[-1]["role"] == "user":
            prepared[-1]["content"] += "\n\n/no_think"  # Qwen3 soft switch, as a backup
        return prepared

    def chat(
        self,
        messages: list[dict],
        *,
        temperature: float = 0.2,
        max_tokens: int = 700,
        json_schema: dict | None = None,
    ) -> LLMResult:
        payload = {
            "model": self.model,
            "messages": self._prepare(messages),
            "temperature": temperature,
            "max_tokens": max_tokens,
            "stream": False,
        }
        if self.reasoning_effort:
            payload["reasoning_effort"] = self.reasoning_effort
        if json_schema is not None:
            payload["response_format"] = {
                "type": "json_schema",
                "json_schema": {"name": "result", "schema": json_schema, "strict": True},
            }
        headers = {"Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"

        started = time.perf_counter()
        try:
            response = httpx.post(
                f"{self.base_url}/chat/completions",
                json=payload,
                headers=headers,
                timeout=httpx.Timeout(self.timeout, connect=5.0),
            )
        except httpx.HTTPError as exc:
            raise LLMError(f"{self.name} request failed ({type(exc).__name__})") from exc
        latency_ms = int((time.perf_counter() - started) * 1000)

        if response.status_code in (400, 422) and json_schema is not None:
            # The server may not support structured output: retry as plain text.
            return self.chat(messages, temperature=temperature, max_tokens=max_tokens)
        if response.status_code != 200:
            raise LLMError(f"{self.name} returned HTTP {response.status_code}")
        try:
            data = response.json()
            text = data["choices"][0]["message"]["content"] or ""
        except (ValueError, KeyError, IndexError, TypeError) as exc:
            raise LLMError(f"{self.name} returned an unexpected response") from exc

        text = _THINK_BLOCK.sub("", text).strip()
        if not text:
            raise LLMError(f"{self.name} returned an empty answer")

        usage = data.get("usage") or {}
        return LLMResult(
            text=text,
            provider=self.name,
            model=self.model,
            latency_ms=latency_ms,
            prompt_tokens=usage.get("prompt_tokens"),
            completion_tokens=usage.get("completion_tokens"),
        )
