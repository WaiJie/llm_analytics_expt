"""The closing takeaway is grounded in the presented artifacts, not the last query."""
from __future__ import annotations

import json
from types import SimpleNamespace

from backend import agent
from backend.agent import Conversation, run_agent


def _tool_chunk(call_id: str, name: str, arguments: dict):
    call = SimpleNamespace(
        index=0,
        id=call_id,
        function=SimpleNamespace(name=name, arguments=json.dumps(arguments)),
    )
    delta = SimpleNamespace(content=None, reasoning_content=None, tool_calls=[call])
    return SimpleNamespace(choices=[SimpleNamespace(delta=delta)])


def _text_chunk(text: str):
    delta = SimpleNamespace(content=text, reasoning_content=None, tool_calls=None)
    return SimpleNamespace(choices=[SimpleNamespace(delta=delta)])


class ScriptedLLM:
    """Presents the first SQL result, then either summarizes or queries again."""

    def __init__(self, summarize: bool = False, final_text: str = "Tables and Bookcases carry the losses.") -> None:
        self.turn = 0
        self.summarize = summarize
        self.final_text = final_text
        self.finalize_payloads: list[dict] = []
        self.tool_choices: list = []

    def stream(self, messages, tool_choice="auto"):
        self.turn += 1
        self.tool_choices.append(tool_choice)
        if self.turn == 1:
            sql = (
                "SELECT p.sub_category AS sub_category, SUM(oi.profit) AS total_profit "
                "FROM order_items oi JOIN products p ON p.product_id = oi.product_id "
                "GROUP BY p.sub_category HAVING total_profit < 0 ORDER BY total_profit"
            )
            return iter([_tool_chunk("call_1", "execute_sql", {"sql": sql})])
        if self.turn == 2:
            return iter(
                [
                    _tool_chunk(
                        "call_2",
                        "create_table",
                        {
                            "result_id": self._last_result_id(messages),
                            "title": "Unprofitable sub-categories",
                        },
                    )
                ]
            )
        if self.turn == 3:
            if self.summarize:
                return iter([_tool_chunk("call_3", "summarize_results", {})])
            return iter(
                [_tool_chunk("call_3", "execute_sql", {"sql": "SELECT 1 AS exploratory"})]
            )
        return iter([_text_chunk(self.final_text)])

    def finalize_stream(self, question, data="", highlight="", facts=""):
        self.finalize_payloads.append({"data": data, "highlight": highlight, "facts": facts})
        return iter([_text_chunk("Brief takeaway.")])

    @staticmethod
    def _last_result_id(messages) -> str:
        for message in reversed(messages):
            if message.get("role") == "tool":
                payload = json.loads(message["content"])
                if payload.get("result_id"):
                    return str(payload["result_id"])
        raise AssertionError("no result id in the conversation")


def _run(monkeypatch, fake: ScriptedLLM) -> list[dict]:
    monkeypatch.setattr(agent, "llm", fake)
    monkeypatch.setattr(agent, "save_conversation", lambda conversation: None)
    return list(
        run_agent(Conversation(id="takeaway-source"), "Which sub-categories lose money?")
    )


def test_takeaway_uses_presented_results_not_the_latest_query(monkeypatch) -> None:
    fake = ScriptedLLM()
    events = _run(monkeypatch, fake)

    assert not [event for event in events if event["type"] == "error"]
    payload = fake.finalize_payloads[0]
    # The presented table's result is the context handed to the takeaway...
    assert payload["data"].startswith("Components already shown:")
    assert "Unprofitable sub-categories" in payload["data"]
    assert "sub_category, total_profit" in payload["data"]
    # ...while the later query that was never presented is not.
    assert "exploratory" not in payload["data"]
    # Verified facts include the loss-making entries the diagnosis needs.
    assert "negative total_profit" in payload["facts"]
    # The re-run returned identical rows, so no chart is demanded again.
    assert fake.tool_choices[3] == "auto"


def test_grounded_analysis_from_summarize_results_is_kept(monkeypatch) -> None:
    fake = ScriptedLLM(summarize=True)
    events = _run(monkeypatch, fake)

    assert not [event for event in events if event["type"] == "error"]
    # The model re-read its components, so its own analysis stands and the
    # generated takeaway is not needed.
    assert fake.finalize_payloads == []
    message = next(event for event in events if event["type"] == "message")
    assert message["content"] == "Tables and Bookcases carry the losses."


def test_empty_grounded_answer_falls_back_to_generated_takeaway(monkeypatch) -> None:
    fake = ScriptedLLM(summarize=True, final_text="")
    events = _run(monkeypatch, fake)

    assert not [event for event in events if event["type"] == "error"]
    # The model returned no prose: the placeholder must not suppress the
    # generated takeaway.
    assert len(fake.finalize_payloads) == 1
    message = next(event for event in events if event["type"] == "message")
    assert message["content"] == "Brief takeaway."
