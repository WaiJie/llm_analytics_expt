"""Conversation history is written to disk and restored on startup."""
from __future__ import annotations

from backend.agent import (
    CONVERSATIONS,
    create_conversation,
    delete_all_conversations,
    delete_conversation,
    get_conversation,
    load_conversations,
    save_conversation,
)
from backend.config import settings


def test_conversation_survives_reload_and_delete_removes_file() -> None:
    conversation = create_conversation("Persistence check")
    conversation.ui_messages.append({"role": "user", "content": "hello"})
    save_conversation(conversation)
    path = settings.conversation_store_dir / f"{conversation.id}.json"
    assert path.exists()

    # Simulate a backend restart: clear memory, then restore from disk.
    CONVERSATIONS.pop(conversation.id)
    load_conversations()
    restored = get_conversation(conversation.id)
    assert restored is not None
    assert restored.title == "Persistence check"
    assert restored.ui_messages[-1]["content"] == "hello"

    assert delete_conversation(conversation.id) is True
    assert not path.exists()


def test_clear_all_removes_every_conversation(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr("backend.agent._CONVERSATION_DIR", tmp_path)
    first = create_conversation("One")
    second = create_conversation("Two")
    assert (tmp_path / f"{first.id}.json").exists()

    removed = delete_all_conversations()

    assert removed >= 2
    assert get_conversation(first.id) is None
    assert get_conversation(second.id) is None
    assert list(tmp_path.glob("*.json")) == []
