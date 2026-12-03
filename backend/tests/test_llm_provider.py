import httpx
import pytest

from app.llm.base import LLMError
from app.llm.openai_compat import OpenAICompatibleProvider

MESSAGES = [{"role": "user", "content": "Hi"}]


def reply(content, status=200):
    body = {
        "choices": [{"message": {"content": content}}],
        "usage": {"prompt_tokens": 7, "completion_tokens": 3},
    }
    return httpx.Response(status, json=body)


def capture(monkeypatch, response):
    sent = {}

    def fake_post(url, json=None, headers=None, timeout=None):
        sent.update(url=url, json=json, headers=headers)
        return response

    monkeypatch.setattr(httpx, "post", fake_post)
    return sent


def test_local_model_request_disables_thinking(monkeypatch):
    sent = capture(monkeypatch, reply("<think>hmm</think>Final answer"))
    provider = OpenAICompatibleProvider(
        "ollama", "http://localhost:11434/v1", "qwen3:4b", no_think=True, reasoning_effort="none"
    )
    result = provider.chat(MESSAGES)
    assert sent["json"]["reasoning_effort"] == "none"
    assert sent["json"]["messages"][-1]["content"].endswith("/no_think")
    assert result.text == "Final answer"
    assert result.prompt_tokens == 7


def test_external_provider_sends_key_and_no_reasoning_field(monkeypatch):
    sent = capture(monkeypatch, reply("ok"))
    provider = OpenAICompatibleProvider("ifm", "https://api.ifm.ai/v1", "model", api_key="secret-key")
    provider.chat(MESSAGES)
    assert sent["headers"]["Authorization"] == "Bearer secret-key"
    assert "reasoning_effort" not in sent["json"]


def test_empty_answer_is_an_error(monkeypatch):
    capture(monkeypatch, reply(""))
    provider = OpenAICompatibleProvider("ollama", "http://localhost:11434/v1", "qwen3:4b")
    with pytest.raises(LLMError):
        provider.chat(MESSAGES)


def test_error_messages_never_contain_the_api_key(monkeypatch):
    capture(monkeypatch, httpx.Response(401, json={"error": "bad key secret-key"}))
    provider = OpenAICompatibleProvider("ifm", "https://api.ifm.ai/v1", "model", api_key="secret-key")
    with pytest.raises(LLMError) as info:
        provider.chat(MESSAGES)
    assert "401" in str(info.value)
    assert "secret-key" not in str(info.value)


def test_retries_without_schema_when_server_rejects_it(monkeypatch):
    responses = [httpx.Response(400, json={"error": "unsupported"}), reply("plain text")]
    sent = []

    def fake_post(url, json=None, headers=None, timeout=None):
        sent.append(json)
        return responses.pop(0)

    monkeypatch.setattr(httpx, "post", fake_post)
    provider = OpenAICompatibleProvider("ifm", "https://api.ifm.ai/v1", "model")
    result = provider.chat(MESSAGES, json_schema={"type": "object"})
    assert result.text == "plain text"
    assert "response_format" in sent[0]
    assert "response_format" not in sent[1]
