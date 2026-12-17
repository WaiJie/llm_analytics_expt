"""Tests for the guided demo table, its hiding rules and conversation sync."""
from __future__ import annotations

import json

import pytest

from backend import agent, demo
from backend.database import QueryError, fetch_table_page, list_database_tables
from backend.internal import DEMO_TABLE
from backend.tools import ToolContext, discovery, query


def test_internal_table_is_hidden_from_the_data_viewer() -> None:
    names = [table["name"] for table in list_database_tables()]
    assert DEMO_TABLE not in names
    assert all(not name.startswith("_") for name in names)
    with pytest.raises(QueryError, match="Unknown table"):
        fetch_table_page(DEMO_TABLE)


def test_agent_cannot_discover_or_query_internal_tables() -> None:
    tables = discovery.get_tables()
    assert DEMO_TABLE not in [table["name"] for table in tables["tables"]]
    assert discovery.get_schema(DEMO_TABLE)["error"]

    ctx = ToolContext("test-conversation")
    assert query.execute_sql(f"SELECT * FROM {DEMO_TABLE}", ctx)["error"]
    assert query.execute_sql_script(f"SELECT * FROM {DEMO_TABLE}", ctx)["error"]


def test_demo_conversation_id_is_stable_and_safe() -> None:
    assert demo.demo_conversation_id("category-profit") == "demo-category-profit"
    assert demo.is_demo_conversation_id("demo-category-profit")
    assert not demo.is_demo_conversation_id("2c57361f8c5e")
    with pytest.raises(ValueError):
        demo.demo_conversation_id("Bad Slug!")


def test_sync_materializes_read_only_conversations(tmp_path, monkeypatch) -> None:
    payload = {
        "title": "Sample question",
        "created_at": 123.0,
        "ui_messages": [
            {"role": "user", "content": "Sample question"},
            {"role": "assistant", "content": "Answer", "artifacts": [], "steps": []},
        ],
    }
    row = {
        "slug": "sample",
        "title": "Sample",
        "conversation_json": json.dumps(payload),
    }
    monkeypatch.setattr(demo, "list_demo_scenarios", lambda: [row])
    monkeypatch.setattr(agent, "_CONVERSATION_DIR", tmp_path)
    conversations: dict[str, agent.Conversation] = {
        "real-chat": agent.Conversation(id="real-chat", title="Real chat")
    }
    monkeypatch.setattr(agent, "CONVERSATIONS", conversations)

    assert demo.sync_demo_conversations() == 1

    conversation_id = "demo-sample"
    assert conversation_id in conversations
    assert conversations[conversation_id].kind == "demo"
    # Syncing demos never removes a real conversation.
    assert "real-chat" in conversations

    stored = json.loads((tmp_path / f"{conversation_id}.json").read_text(encoding="utf-8"))
    assert stored["kind"] == "demo"
    assert stored["ui_messages"] == payload["ui_messages"]
