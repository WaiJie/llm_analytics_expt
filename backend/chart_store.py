"""Chart spec store with in-memory cache and best-effort disk persistence.

The LLM only sees a compact chart id, while the browser can render a chart
either from the inline spec attached to an artifact (works on serverless hosts)
or by fetching the saved JSON spec. Specs are cached in memory and written to
disk when the runtime directory is writable; on read-only/serverless file
systems the memory cache keeps the lookup working.
"""
from __future__ import annotations

import json
import re
import time
import uuid
from pathlib import Path
from typing import Any

from .config import settings

_ID_RE = re.compile(r"^[A-Za-z0-9_-]{1,64}$")
_CHARTS: dict[tuple[str, str], dict[str, Any]] = {}


def _safe_id(identifier: str) -> str:
    return re.sub(r"[^A-Za-z0-9_-]", "_", identifier)[:64] or "unknown"


def _path(conversation_id: str, chart_id: str) -> Path:
    return settings.chart_store_dir / _safe_id(conversation_id) / f"{chart_id}.json"


def save_chart(
    conversation_id: str,
    title: str,
    spec: dict[str, Any],
    chart_id: str | None = None,
) -> str:
    """Store a chart spec in memory (and on disk when possible) and return its id."""
    chart_id = chart_id or uuid.uuid4().hex[:10]
    if not _ID_RE.fullmatch(chart_id):
        raise ValueError("Invalid chart id.")
    safe_conversation = _safe_id(conversation_id)
    payload = {
        "chart_id": chart_id,
        "conversation_id": safe_conversation,
        "title": title,
        "created_at": time.time(),
        "spec": spec,
    }
    _CHARTS[(safe_conversation, chart_id)] = payload
    try:
        path = _path(conversation_id, chart_id)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(
            json.dumps(payload, ensure_ascii=False, default=str), encoding="utf-8"
        )
    except OSError:
        # Ephemeral or read-only file system: the in-memory copy still works.
        pass
    return chart_id


def load_chart(conversation_id: str, chart_id: str) -> dict[str, Any]:
    """Read a saved chart spec, raising KeyError when it does not exist."""
    if not _ID_RE.fullmatch(chart_id):
        raise KeyError("Invalid chart id.")
    key = (_safe_id(conversation_id), chart_id)
    cached = _CHARTS.get(key)
    if cached is not None:
        return cached
    path = _path(conversation_id, chart_id)
    if not path.exists():
        raise KeyError(f"No chart with id '{chart_id}'.")
    payload = json.loads(path.read_text(encoding="utf-8"))
    _CHARTS[key] = payload
    return payload
