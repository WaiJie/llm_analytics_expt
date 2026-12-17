"""An identical SQL re-run replays the stored result instead of looping."""
from __future__ import annotations

import json
from types import SimpleNamespace

from backend import agent
from backend.agent import Conversation, run_agent

SQL = (
    "SELECT p.sub_category AS sub_category, AVG(oi.discount) AS avg_discount "
    "FROM order_items oi JOIN products p ON p.product_id = oi.product_id "
    "WHERE oi.profit < 0 GROUP BY p.sub_category ORDER BY p.sub_category"
)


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


class ReplayLLM:
    """Runs the same SQL twice, then presents and summarizes the result."""

    def __init__(self) -> None:
        self.turn = 0

    def stream(self, messages, tool_choice="auto"):
        self.turn += 1
        if self.turn == 1:
            return iter([_tool_chunk("c1", "execute_sql", {"sql": SQL})])
        if self.turn == 2:
            return iter([_tool_chunk("c2", "execute_sql", {"sql": SQL})])
        result_id = self._last_result_id(messages)
        if self.turn == 3:
            return iter(
                [
                    _tool_chunk(
                        "c3",
                        "create_table",
                        {"result_id": result_id, "title": "Negative-profit discounts"},
                    )
                ]
            )
        if self.turn == 4:
            return iter(
                [
                    _tool_chunk(
                        "c4",
                        "create_plotly_chart",
                        {
                            "result_id": result_id,
                            "spec": {
                                "data": [
                                    {
                                        "type": "bar",
                                        "x": "sub_category",
                                        "y": "avg_discount",
                                    }
                                ],
                                "layout": {"title": "Average discount"},
                            },
                            "title": "Average discount",
                        },
                    )
                ]
            )
        if self.turn == 5:
            return iter([_tool_chunk("c5", "summarize_results", {})])
        return iter([_text_chunk("Appliances and Binders carry the steepest discounts.")])

    def finalize_stream(self, *args, **kwargs):
        raise AssertionError("the grounded analysis should be kept")

    @staticmethod
    def _last_result_id(messages) -> str:
        for message in reversed(messages):
            if message.get("role") == "tool":
                payload = json.loads(message["content"])
                if payload.get("result_id"):
                    return str(payload["result_id"])
        raise AssertionError("no result id in the conversation")


def test_repeated_sql_is_replayed_not_executed_again(monkeypatch) -> None:
    calls = {"count": 0}
    original = agent.query.execute_sql

    def counting_execute_sql(sql, ctx):
        calls["count"] += 1
        return original(sql, ctx)

    fake = ReplayLLM()
    monkeypatch.setattr(agent, "llm", fake)
    monkeypatch.setattr(agent, "save_conversation", lambda conversation: None)
    monkeypatch.setattr(agent.query, "execute_sql", counting_execute_sql)

    conversation = Conversation(id="sql-replay")
    events = list(run_agent(conversation, "Which sub-categories lose money?"))

    assert not [event for event in events if event["type"] == "error"]
    # Executed once; the second identical call replayed the stored result.
    assert calls["count"] == 1
    tool_messages = [
        json.loads(message["content"])
        for message in conversation.messages
        if message.get("role") == "tool"
    ]
    replays = [
        payload
        for payload in tool_messages
        if "already ran this exact query" in str(payload.get("message", ""))
    ]
    assert len(replays) == 1
    # The replayed result still carries every row, so nothing looks missing.
    assert len(replays[0]["preview"]) == replays[0]["row_count"]
    assert replays[0]["complete"] is True

    message = next(event for event in events if event["type"] == "message")
    assert message["content"] == (
        "Appliances and Binders carry the steepest discounts."
    )
