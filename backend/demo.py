"""Guided demo scenarios: stored in SQLite, materialized as read-only chats.

The demo content lives in the internal ``_demo_scenarios`` table (hidden from
the data viewer and the agent). On app load it is copied into the normal JSON
conversation store so the sidebar can list it like any other conversation.
Real conversations are never written to SQLite.
"""
from __future__ import annotations

import json
import re
import sqlite3
import time
from typing import Any

from . import agent
from .config import settings
from .internal import DEMO_TABLE

DEMO_ID_PREFIX = "demo-"
_SAFE_SLUG = re.compile(r"^[a-z0-9][a-z0-9-]{0,40}$")
_SAFE_ID = re.compile(r"^[A-Za-z0-9_-]{1,64}$")

_CREATE_TABLE = f"""
CREATE TABLE IF NOT EXISTS {DEMO_TABLE} (
    slug TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    category TEXT NOT NULL DEFAULT '',
    question TEXT NOT NULL,
    summary TEXT NOT NULL DEFAULT '',
    conversation_json TEXT NOT NULL,
    model TEXT,
    created_at TEXT NOT NULL
)
"""


def demo_conversation_id(slug: str) -> str:
    """Deterministic, filesystem-safe conversation id for one scenario."""
    slug = str(slug or "").strip().lower()
    if not _SAFE_SLUG.fullmatch(slug):
        raise ValueError(f"Invalid demo slug: {slug!r}")
    conversation_id = f"{DEMO_ID_PREFIX}{slug}"
    if not _SAFE_ID.fullmatch(conversation_id):
        raise ValueError(f"Demo conversation id is too long: {conversation_id!r}")
    return conversation_id


def is_demo_conversation_id(conversation_id: str | None) -> bool:
    return bool(conversation_id) and str(conversation_id).startswith(DEMO_ID_PREFIX)


def _read_connection() -> sqlite3.Connection:
    uri = settings.db_path.resolve().as_uri() + "?mode=ro"
    conn = sqlite3.connect(uri, uri=True, timeout=5)
    conn.row_factory = sqlite3.Row
    return conn


def list_demo_scenarios() -> list[dict[str, Any]]:
    """All stored scenarios, oldest first. Missing table means no scenarios."""
    conn = _read_connection()
    try:
        rows = conn.execute(
            f"SELECT * FROM {DEMO_TABLE} ORDER BY created_at ASC, slug ASC"
        ).fetchall()
    except sqlite3.OperationalError:
        return []
    finally:
        conn.close()
    return [dict(row) for row in rows]


def get_demo_scenario(slug: str) -> dict[str, Any] | None:
    conn = _read_connection()
    try:
        row = conn.execute(
            f"SELECT * FROM {DEMO_TABLE} WHERE slug = ?", (str(slug),)
        ).fetchone()
    except sqlite3.OperationalError:
        return None
    finally:
        conn.close()
    return dict(row) if row else None


def demo_scenario_summaries() -> list[dict[str, Any]]:
    return [
        {
            "slug": row["slug"],
            "title": row["title"],
            "category": row["category"],
            "question": row["question"],
            "summary": row["summary"],
        }
        for row in list_demo_scenarios()
    ]


def save_demo_scenario(
    *,
    slug: str,
    title: str,
    category: str,
    question: str,
    summary: str,
    conversation: dict[str, Any],
    model: str | None = None,
) -> None:
    """Insert or replace one scenario. Only the precompute tool calls this."""
    demo_conversation_id(slug)  # validate slug/id length
    payload = json.dumps(conversation, ensure_ascii=False, default=str)
    created_at = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    conn = sqlite3.connect(settings.db_path)
    try:
        conn.execute(_CREATE_TABLE)
        conn.execute(
            f"""
            INSERT INTO {DEMO_TABLE}
                (slug, title, category, question, summary, conversation_json, model, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(slug) DO UPDATE SET
                title = excluded.title,
                category = excluded.category,
                question = excluded.question,
                summary = excluded.summary,
                conversation_json = excluded.conversation_json,
                model = excluded.model,
                created_at = excluded.created_at
            """,
            (
                str(slug),
                str(title),
                str(category),
                str(question),
                str(summary),
                payload,
                model,
                created_at,
            ),
        )
        conn.commit()
    finally:
        conn.close()


def sync_demo_conversations() -> int:
    """Copy every stored scenario into the JSON conversation store.

    Called once per page load. Deleting a demo chat removes its JSON file, but
    the next load recreates it from SQLite. Existing files are overwritten so a
    demo conversation always matches the stored scenario.
    """
    synced = 0
    for row in list_demo_scenarios():
        try:
            payload = json.loads(row.get("conversation_json") or "{}")
        except (TypeError, json.JSONDecodeError):
            continue
        ui_messages = payload.get("ui_messages")
        if not isinstance(ui_messages, list) or not ui_messages:
            continue
        try:
            conversation_id = demo_conversation_id(row["slug"])
        except ValueError:
            continue
        conversation = agent.Conversation(
            id=conversation_id,
            title=str(row.get("title") or payload.get("title") or "Guided example"),
            created_at=float(payload.get("created_at") or time.time()),
            kind="demo",
        )
        conversation.ui_messages = ui_messages
        agent.CONVERSATIONS[conversation.id] = conversation
        agent.save_conversation(conversation)
        synced += 1
    return synced
