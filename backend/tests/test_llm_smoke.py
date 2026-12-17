"""Optional live smoke test for native tool calling.

Run with: RUN_LLM_TESTS=1 python -m pytest backend/tests/test_llm_smoke.py
Requires the local llama.cpp server to be running on LLM_BASE_URL.
"""
from __future__ import annotations

import os

import pytest

from backend.agent import create_conversation, run_agent
from backend.llm import TOOLS

pytestmark = pytest.mark.skipif(
    os.getenv("RUN_LLM_TESTS") != "1", reason="set RUN_LLM_TESTS=1 to run live LLM tests"
)


def test_tool_calling_loop_produces_final_answer() -> None:
    events = list(run_agent(create_conversation(), "How many orders are in the database?"))
    kinds = [event["type"] for event in events]
    assert "conversation" in kinds
    assert any(kind in {"step", "token"} for kind in kinds)
    assert "message" in kinds
    assert "done" in kinds
    final = next(event for event in events if event["type"] == "message")
    assert final["content"]
    assert len(TOOLS) == 7
