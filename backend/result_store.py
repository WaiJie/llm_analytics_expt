"""Bounded per-conversation store for full query results.

The LLM only sees a short preview plus a result id. Charts, tables and
statistics are built here from the complete dataframe. Results are also
persisted as JSON under RESULT_STORE_DIR so a result id remains usable after
the backend restarts.
"""
from __future__ import annotations

import json
import re
import time
import uuid
from collections import OrderedDict
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import pandas as pd

from .config import settings
from .database import QueryResult

_ID_RE = re.compile(r"^[A-Za-z0-9_-]{1,64}$")


def _safe_id(identifier: str) -> str:
    return re.sub(r"[^A-Za-z0-9_-]", "_", identifier)[:64] or "unknown"


@dataclass
class ResultStore:
    max_size: int
    conversation_id: str
    directory: Path = field(default_factory=lambda: settings.result_store_dir)
    items: OrderedDict[str, pd.DataFrame] = field(default_factory=OrderedDict)

    def __post_init__(self) -> None:
        self.conversation_id = _safe_id(self.conversation_id)
        self.directory = self.directory / self.conversation_id
        try:
            self.directory.mkdir(parents=True, exist_ok=True)
        except OSError:
            # Read-only file system: the in-memory store still works per request.
            pass

    def _path(self, result_id: str) -> Path:
        if not _ID_RE.fullmatch(result_id):
            raise KeyError("Invalid result id.")
        return self.directory / f"{result_id}.json"

    def put(self, result: QueryResult) -> str:
        result_id = uuid.uuid4().hex[:10]
        frame = pd.DataFrame(result.rows, columns=result.columns)
        payload: dict[str, Any] = {
            "result_id": result_id,
            "conversation_id": self.conversation_id,
            "created_at": time.time(),
            "columns": result.columns,
            "rows": result.rows,
            "truncated": result.truncated,
        }
        try:
            self._path(result_id).write_text(
                json.dumps(payload, ensure_ascii=False, default=str), encoding="utf-8"
            )
        except OSError:
            # Ephemeral or read-only file system: keep the result in memory.
            pass
        self.items[result_id] = frame
        self._evict()
        return result_id

    def get(self, result_id: str) -> pd.DataFrame:
        if result_id not in self.items:
            path = self._path(result_id)
            if not path.exists():
                raise KeyError(
                    f"No stored result with id '{result_id}'. Run execute_sql first."
                )
            payload = json.loads(path.read_text(encoding="utf-8"))
            self.items[result_id] = pd.DataFrame(
                payload.get("rows", []), columns=payload.get("columns", [])
            )
            self._evict()
        self.items.move_to_end(result_id)
        return self.items[result_id]

    def metadata(self, result_id: str) -> dict[str, Any]:
        path = self._path(result_id)
        if not path.exists():
            return {}
        return json.loads(path.read_text(encoding="utf-8"))

    def location(self, result_id: str) -> Path:
        return self._path(result_id)

    def _evict(self) -> None:
        while len(self.items) > self.max_size:
            self.items.popitem(last=False)


_STORES: dict[str, ResultStore] = {}


def get_store(conversation_id: str) -> ResultStore:
    if conversation_id not in _STORES:
        _STORES[conversation_id] = ResultStore(
            max_size=settings.result_store_size,
            conversation_id=conversation_id,
        )
    return _STORES[conversation_id]
