"""Provider errors during tool-call generation are retried with a reminder."""
from __future__ import annotations

from types import SimpleNamespace

from backend import agent
from backend.agent import Conversation, run_agent


def _chunk(text: str):
    delta = SimpleNamespace(content=text, reasoning_content=None, tool_calls=None)
    return SimpleNamespace(choices=[SimpleNamespace(delta=delta)])


def test_malformed_tool_call_json_is_retried(monkeypatch) -> None:
    class FlakyLLM:
        def __init__(self) -> None:
            self.calls: list[list[dict]] = []

        def stream(self, messages, tool_choice="auto"):
            self.calls.append([dict(message) for message in messages])
            if len(self.calls) == 1:
                exc = RuntimeError(
                    "Error code: 500 - Failed to parse tool call arguments as JSON: "
                    "parse_error.101 invalid string"
                )
                exc.status_code = 500  # type: ignore[attr-defined]
                raise exc
            return iter([_chunk("Sales are strongest in Technology.")])

    fake = FlakyLLM()
    monkeypatch.setattr(agent, "llm", fake)
    monkeypatch.setattr(agent, "save_conversation", lambda conversation: None)
    monkeypatch.setattr(agent.time, "sleep", lambda seconds: None)

    conversation = Conversation(id="retry-test")
    events = list(run_agent(conversation, "Which category leads?"))

    assert not [event for event in events if event["type"] == "error"]
    assert len(fake.calls) == 2
    assert "malformed" in fake.calls[1][-1]["content"].lower()
    message = next(event for event in events if event["type"] == "message")
    assert message["content"] == "Sales are strongest in Technology."


def test_malformed_tool_call_gives_friendly_error_after_retries(monkeypatch) -> None:
    class BrokenLLM:
        def __init__(self) -> None:
            self.calls = 0

        def stream(self, messages, tool_choice="auto"):
            self.calls += 1
            exc = RuntimeError(
                "Error code: 500 - Failed to parse tool call arguments as JSON: "
                "parse_error.101 invalid string"
            )
            exc.status_code = 500  # type: ignore[attr-defined]
            raise exc

    fake = BrokenLLM()
    monkeypatch.setattr(agent, "llm", fake)
    monkeypatch.setattr(agent, "save_conversation", lambda conversation: None)
    monkeypatch.setattr(agent.time, "sleep", lambda seconds: None)

    events = list(run_agent(Conversation(id="retry-test"), "Which state leads?"))
    error = next(event for event in events if event["type"] == "error")
    assert fake.calls == 3
    assert error["message"] == (
        "The model produced a malformed tool call. Please send the question again."
    )


def test_rate_limit_keeps_partial_answer_and_skips_quick_retries(monkeypatch) -> None:
    class LimitedLLM:
        def __init__(self) -> None:
            self.calls = 0

        def stream(self, messages, tool_choice="auto"):
            self.calls += 1
            exc = RuntimeError(
                "Error code: 429 - Rate limit reached, try again in 27.2s"
            )
            exc.status_code = 429  # type: ignore[attr-defined]
            exc.response = SimpleNamespace(headers={"retry-after": "27"})
            raise exc

    fake = LimitedLLM()
    monkeypatch.setattr(agent, "llm", fake)
    monkeypatch.setattr(agent, "save_conversation", lambda conversation: None)
    monkeypatch.setattr(agent.time, "sleep", lambda seconds: None)

    conversation = Conversation(id="rate-limit-test")
    events = list(run_agent(conversation, "Which category leads?"))

    assert fake.calls == 1  # no pointless sub-second retries against a 429
    message = next(event for event in events if event["type"] == "message")
    assert "rate limit" in message["content"].lower()
    error = next(event for event in events if event["type"] == "error")
    assert "27" in error["message"]
    assert conversation.ui_messages[-1]["content"] == message["content"]
