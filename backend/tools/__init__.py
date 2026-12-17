"""Tool implementations exposed to the LLM through native function calling."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class ToolContext:
    conversation_id: str
    # Artifacts (charts, tables, KPIs) already shown in this answer, oldest first.
    presented: list[dict[str, Any]] = field(default_factory=list)
