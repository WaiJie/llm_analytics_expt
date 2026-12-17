"""Precompute the guided demo conversations with the configured model.

Usage:
    python -m backend.precompute_demo --only category-profit --force
    python -m backend.precompute_demo

Each scenario runs through the real agent loop, so the stored walkthrough is
exactly what the product produces: SQL, tool steps, chart/table/KPI artifacts
and the final interpretation. The temporary conversation is deleted afterwards;
only the curated payload is written to the internal demo table.
"""
from __future__ import annotations

import argparse
import re
import shutil
import sys
import time
from typing import Any

from . import agent
from .config import settings
from .database import QueryError, execute_readonly_sql
from .demo import demo_conversation_id, get_demo_scenario, save_demo_scenario
from .demo_scenarios import SCENARIOS


def _cleanup(conversation_id: str) -> None:
    agent.delete_conversation(conversation_id)
    # Result and chart stores are keyed by the same safe conversation id.
    shutil.rmtree(settings.result_store_dir / conversation_id, ignore_errors=True)
    shutil.rmtree(settings.chart_store_dir / conversation_id, ignore_errors=True)


def _last_assistant(ui_messages: list[dict[str, Any]]) -> dict[str, Any] | None:
    for message in reversed(ui_messages or []):
        if isinstance(message, dict) and message.get("role") == "assistant":
            return message
    return None


def _ensure_table_artifact(assistant: dict[str, Any], sql_steps: list[dict[str, Any]]) -> bool:
    """Add a results table from the last successful SQL when the model skipped it."""
    artifacts = assistant.setdefault("artifacts", [])
    if any(artifact.get("type") == "table" for artifact in artifacts):
        return False
    sql = next(
        (
            (step.get("args") or {}).get("sql")
            for step in reversed(sql_steps)
            if step.get("status") == "ok" and (step.get("args") or {}).get("sql")
        ),
        None,
    )
    if not sql:
        return False
    try:
        result = execute_readonly_sql(sql)
    except QueryError:
        return False
    if not result.columns or not result.rows:
        return False
    columns = list(result.columns)
    rows = [[row.get(column) for column in columns] for row in result.rows[:100]]
    artifacts.append(
        {
            "type": "table",
            "title": "Query results",
            "columns": columns,
            "rows": rows,
            "total_rows": result.row_count,
        }
    )
    return True


def _looks_like_data_dump(answer: str) -> bool:
    """True when the 'interpretation' is basically raw values, not prose."""
    words = re.findall(r"[A-Za-z]{2,}", answer or "")
    return len(words) < 8


def precompute(scenario: dict[str, str], *, force: bool = False) -> dict[str, Any] | None:
    """Run one scenario and store it. Returns None when it already exists."""
    slug = scenario["slug"]
    if not force and get_demo_scenario(slug) is not None:
        return None

    conversation = agent.create_conversation(title=scenario["title"])
    final: dict[str, Any] | None = None
    error: str | None = None
    started = time.perf_counter()
    try:
        for event in agent.run_agent(conversation, scenario["question"]):
            kind = event.get("type")
            if kind == "step":
                print(
                    f"    step {event.get('tool')} [{event.get('status')}] "
                    f"{event.get('duration_ms', 0)} ms",
                    flush=True,
                )
            elif kind == "message":
                final = event
            elif kind == "error":
                error = str(event.get("message") or "unknown error")

        if error:
            raise RuntimeError(error)
        if final is None:
            raise RuntimeError("the agent produced no final message")

        assistant = _last_assistant(conversation.ui_messages)
        if assistant is None:
            raise RuntimeError("no assistant message was stored")

        steps = assistant.get("steps") or []
        sql_steps = [
            step
            for step in steps
            if step.get("tool") in {"execute_sql", "execute_sql_script"}
            and (step.get("args") or {}).get("sql")
        ]
        if not sql_steps:
            raise RuntimeError("no SQL was executed")
        if _ensure_table_artifact(assistant, sql_steps):
            print("    added a results table from the last SQL", flush=True)
        artifacts = assistant.get("artifacts") or []
        if not artifacts:
            raise RuntimeError("no chart, table or KPI was presented")
        if _looks_like_data_dump(str(assistant.get("content") or "")):
            raise RuntimeError("interpretation looks like a data dump")
        if any(
            artifact.get("type") == "chart" and not artifact.get("spec")
            for artifact in artifacts
        ):
            raise RuntimeError("a chart artifact is missing its inline spec")
        if scenario.get("expect") == "chart" and not any(
            artifact.get("type") == "chart" for artifact in artifacts
        ):
            raise RuntimeError("expected a chart artifact")
        if not any(artifact.get("type") == "table" for artifact in artifacts):
            print("    warning: no table artifact", flush=True)

        payload = {
            "title": conversation.title,
            "created_at": conversation.created_at,
            "ui_messages": conversation.ui_messages,
        }
        save_demo_scenario(
            slug=slug,
            title=scenario["title"],
            category=scenario["category"],
            question=scenario["question"],
            summary=scenario["summary"],
            conversation=payload,
            model=settings.llm_model,
        )
        return {
            "slug": slug,
            "conversation_id": demo_conversation_id(slug),
            "artifacts": len(artifacts),
            "steps": len(steps),
            "elapsed_s": round(time.perf_counter() - started, 1),
            "answer": str(assistant.get("content") or "")[:200],
        }
    finally:
        _cleanup(conversation.id)


def main() -> int:
    # The model occasionally emits non-breaking hyphens; never let a console
    # encoding kill a long precompute run.
    try:
        sys.stdout.reconfigure(errors="replace")
    except AttributeError:  # pragma: no cover - very old Python
        pass
    parser = argparse.ArgumentParser(description="Precompute guided demo conversations.")
    parser.add_argument("--only", default="", help="Comma-separated scenario slugs.")
    parser.add_argument("--force", action="store_true", help="Regenerate stored scenarios.")
    parser.add_argument("--delay", type=float, default=1.0, help="Seconds between scenarios.")
    args = parser.parse_args()

    wanted = {part.strip() for part in args.only.split(",") if part.strip()}
    known = {scenario["slug"] for scenario in SCENARIOS}
    unknown = wanted - known
    if unknown:
        print(f"Unknown scenario(s): {', '.join(sorted(unknown))}")
        return 2

    scenarios = [s for s in SCENARIOS if not wanted or s["slug"] in wanted]
    failures: list[tuple[str, str]] = []
    for index, scenario in enumerate(scenarios, start=1):
        if index > 1 and args.delay > 0:
            time.sleep(args.delay)
        print(
            f"[{index}/{len(scenarios)}] {scenario['slug']}: {scenario['question']}",
            flush=True,
        )
        try:
            stats = precompute(scenario, force=args.force)
        except Exception as exc:  # noqa: BLE001 - one bad scenario must not stop the run
            failures.append((scenario["slug"], f"{type(exc).__name__}: {exc}"))
            print(f"    FAILED: {type(exc).__name__}: {exc}", flush=True)
            continue
        if stats is None:
            print("    skipped (already stored, use --force)")
        else:
            print(
                f"    saved {stats['conversation_id']} "
                f"({stats['steps']} steps, {stats['artifacts']} artifacts, "
                f"{stats['elapsed_s']}s)",
                flush=True,
            )
            print(f"    answer: {stats['answer']}", flush=True)

    if failures:
        print("\nFailures:")
        for slug, message in failures:
            print(f"  {slug}: {message}")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
