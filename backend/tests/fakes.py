from app.llm.base import LLMError, LLMResult


class FakeProvider:
    """A scripted stand-in for an AI model. Set .reply or .error before the call."""

    def __init__(self, name, reply="", error=None):
        self.name = name
        self.model = f"{name}-model"
        self.reply = reply
        self.error = error
        self.calls = []

    def chat(self, messages, **kwargs):
        self.calls.append(messages)
        if self.error:
            raise LLMError(self.error)
        return LLMResult(text=self.reply, provider=self.name, model=self.model, latency_ms=5)
