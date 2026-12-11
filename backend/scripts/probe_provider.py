import json
import sys
import time

import httpx

from app.core.config import settings


def _target(name: str):
    if name == "ifm":
        if not settings.ifm_api_key:
            sys.exit("IFM_API_KEY is empty. Add it to the .env file in the project root first.")
        return settings.ifm_base_url, settings.ifm_model, {"Authorization": f"Bearer {settings.ifm_api_key}"}
    return settings.ollama_base_url, settings.ollama_model, {}


def _post(base, headers, payload):
    name = payload["model"].lower()
    if "qwen3" in name and "instruct" not in name:
        # Same treatment as the app for the thinking variant of Qwen3.
        messages = [dict(m) for m in payload["messages"]]
        messages[-1]["content"] += "\n\n/no_think"
        payload = {
            **payload,
            "messages": messages,
            "max_tokens": max(payload.get("max_tokens", 0), 600),
            "reasoning_effort": "none",
        }
    started = time.perf_counter()
    response = httpx.post(
        f"{base.rstrip('/')}/chat/completions", json=payload, headers=headers, timeout=180
    )
    return response, time.perf_counter() - started


def _message(response):
    return response.json()["choices"][0]["message"]


def check_plain(base, model, headers):
    payload = {"model": model, "max_tokens": 80,
               "messages": [{"role": "user", "content": "Reply with the single word: pong"}]}
    response, seconds = _post(base, headers, payload)
    if response.status_code != 200:
        return False, f"HTTP {response.status_code}: {response.text[:150]}"
    return True, f"{seconds:.1f}s, reply={str(_message(response).get('content'))[:60]!r}"


def check_json_schema(base, model, headers):
    schema = {"type": "object", "properties": {"city": {"type": "string"}, "days": {"type": "integer"}},
              "required": ["city", "days"], "additionalProperties": False}
    payload = {"model": model, "max_tokens": 200,
               "messages": [{"role": "user", "content": "Return JSON for a 3 day trip to Dubai."}],
               "response_format": {"type": "json_schema", "json_schema": {"name": "trip", "schema": schema, "strict": True}}}
    response, seconds = _post(base, headers, payload)
    if response.status_code != 200:
        return False, f"HTTP {response.status_code}: {response.text[:150]}"
    content = _message(response).get("content") or ""
    try:
        parsed = json.loads(content)
    except ValueError:
        return False, f"not valid JSON: {content[:80]!r}"
    return True, f"{seconds:.1f}s, parsed={parsed}"


def check_tools(base, model, headers):
    tools = [{"type": "function", "function": {
        "name": "get_weather", "description": "Get the weather for a city",
        "parameters": {"type": "object", "properties": {"city": {"type": "string"}}, "required": ["city"]}}}]
    payload = {"model": model, "max_tokens": 200, "tools": tools,
               "messages": [{"role": "user", "content": "What is the weather in Dubai? Use the tool."}]}
    response, seconds = _post(base, headers, payload)
    if response.status_code != 200:
        return False, f"HTTP {response.status_code}: {response.text[:150]}"
    calls = _message(response).get("tool_calls")
    if not calls:
        return False, "no tool call returned"
    return True, f"{seconds:.1f}s, call={calls[0]['function']['name']}"


def check_streaming(base, model, headers):
    payload = {"model": model, "max_tokens": 60, "stream": True,
               "messages": [{"role": "user", "content": "Count from 1 to 5."}]}
    started = time.perf_counter()
    first = None
    with httpx.stream("POST", f"{base.rstrip('/')}/chat/completions", json=payload,
                      headers=headers, timeout=180) as response:
        if response.status_code != 200:
            response.read()
            return False, f"HTTP {response.status_code}: {response.text[:150]}"
        for line in response.iter_lines():
            if line.startswith("data:") and first is None:
                first = time.perf_counter() - started
    return first is not None, f"first chunk after {first:.1f}s" if first else "no stream data"


def check_reasoning(base, model, headers):
    payload = {"model": model, "max_tokens": 300,
               "messages": [{"role": "user", "content": "What is 17 * 23? Answer briefly."}]}
    response, seconds = _post(base, headers, payload)
    if response.status_code != 200:
        return False, f"HTTP {response.status_code}: {response.text[:150]}"
    message = _message(response)
    has_field = any(key in message for key in ("reasoning", "reasoning_content"))
    has_tag = "<think>" in (message.get("content") or "")
    return True, f"{seconds:.1f}s, reasoning_field={has_field}, think_tags_in_text={has_tag}"


CHECKS = [
    ("plain chat", check_plain),
    ("json schema output", check_json_schema),
    ("tool calling", check_tools),
    ("streaming", check_streaming),
    ("reasoning output", check_reasoning),
]


def main() -> None:
    name = sys.argv[1] if len(sys.argv) > 1 else "ollama"
    base, model, headers = _target(name)
    print(f"Provider: {name}  Model: {model}  URL: {base}\n")
    for label, check in CHECKS:
        try:
            ok, detail = check(base, model, headers)
        except Exception as exc:  # noqa: BLE001 - report, never crash the whole probe
            ok, detail = False, f"{type(exc).__name__}"
        print(f"{'PASS' if ok else 'FAIL'}  {label:<20} {detail}")


if __name__ == "__main__":
    main()
