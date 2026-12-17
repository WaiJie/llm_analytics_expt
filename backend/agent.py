"""Native tool-calling agent loop with SSE-friendly events."""
from __future__ import annotations

import hashlib
import json
import re
import time
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterator

from .config import settings
from .llm import ANSWER_REMINDER, SYSTEM_PROMPT, llm
from .result_store import get_store
from .tools import ToolContext, analysis, discovery, presentation, query


@dataclass
class Conversation:
    id: str
    messages: list[dict[str, Any]] = field(default_factory=list)
    ui_messages: list[dict[str, Any]] = field(default_factory=list)
    title: str = "New conversation"
    created_at: float = field(default_factory=time.time)
    # "chat" for real conversations, "demo" for read-only guided examples that
    # are materialized from the internal demo table.
    kind: str = "chat"

    def __post_init__(self) -> None:
        self.messages.append({"role": "system", "content": SYSTEM_PROMPT})


CONVERSATIONS: dict[str, Conversation] = {}
_CONVERSATION_DIR = settings.conversation_store_dir
_SAFE_ID = re.compile(r"^[A-Za-z0-9_-]{1,64}$")


def _conversation_path(conversation_id: str) -> Path:
    if not _SAFE_ID.fullmatch(conversation_id):
        raise ValueError("Invalid conversation id.")
    return _CONVERSATION_DIR / f"{conversation_id}.json"


def save_conversation(conversation: Conversation) -> None:
    """Persist a conversation so chat history survives a backend restart."""
    payload: dict[str, Any] = {
        "id": conversation.id,
        "title": conversation.title,
        "created_at": conversation.created_at,
        "messages": conversation.messages,
        "ui_messages": conversation.ui_messages,
        "kind": conversation.kind,
    }
    try:
        _CONVERSATION_DIR.mkdir(parents=True, exist_ok=True)
        _conversation_path(conversation.id).write_text(
            json.dumps(payload, ensure_ascii=False, default=str), encoding="utf-8"
        )
    except OSError:
        # Read-only or ephemeral file system (e.g. Vercel): keep it in memory.
        pass


def load_conversations() -> None:
    """Restore conversations saved by earlier backend runs."""
    try:
        _CONVERSATION_DIR.mkdir(parents=True, exist_ok=True)
    except OSError:
        return
    for path in sorted(_CONVERSATION_DIR.glob("*.json")):
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        conversation_id = str(payload.get("id") or path.stem)
        if not _SAFE_ID.fullmatch(conversation_id):
            continue
        conversation = Conversation(
            id=conversation_id,
            title=str(payload.get("title", "New conversation")),
            created_at=float(payload.get("created_at", time.time())),
            kind=str(payload.get("kind") or "chat"),
        )
        conversation.messages = payload.get("messages") or [
            {"role": "system", "content": SYSTEM_PROMPT}
        ]
        conversation.ui_messages = payload.get("ui_messages") or []
        CONVERSATIONS[conversation.id] = conversation


load_conversations()


def create_conversation(title: str = "New conversation") -> Conversation:
    conversation = Conversation(id=uuid.uuid4().hex[:12], title=title)
    CONVERSATIONS[conversation.id] = conversation
    save_conversation(conversation)
    return conversation


def get_conversation(conversation_id: str) -> Conversation | None:
    return CONVERSATIONS.get(conversation_id)


def list_conversations() -> list[dict[str, Any]]:
    return [
        {
            "id": c.id,
            "title": c.title,
            "created_at": c.created_at,
            "message_count": len(c.ui_messages),
            "kind": c.kind,
        }
        for c in sorted(CONVERSATIONS.values(), key=lambda c: c.created_at, reverse=True)
    ]


def delete_conversation(conversation_id: str) -> bool:
    if CONVERSATIONS.pop(conversation_id, None) is None:
        return False
    path = _conversation_path(conversation_id)
    if path.exists():
        path.unlink()
    return True


def delete_all_conversations() -> int:
    """Remove every stored conversation, in memory and on disk."""
    deleted = len(CONVERSATIONS)
    CONVERSATIONS.clear()
    try:
        for path in _CONVERSATION_DIR.glob("*.json"):
            path.unlink()
    except OSError:
        pass
    return deleted


_MARKDOWN_TABLE_ROW = re.compile(r"^\s*\|.*\|\s*$")
_ID_PHRASE = re.compile(
    r"\b(?:result|chart|conversation|table)\s*id\b\s*[:=]?\s*`?[0-9a-fA-F_-]+`?",
    re.IGNORECASE,
)
# Internal ids are hex and effectively always contain a letter; requiring one
# avoids stripping legitimate long numbers from prose.
_HEX_ID = re.compile(r"\b(?=[0-9a-f]*[a-f])[0-9a-f]{8,}\b", re.IGNORECASE)


_RESULTS_SHOWN_PLACEHOLDER = "The results are shown above."
_SENTENCE_END = re.compile(r"[.!?…:;)\"'”’]\s*$")


def _looks_incomplete(text: str) -> bool:
    """True when the prose stops mid-sentence (e.g. after a table was stripped)."""
    stripped = text.strip()
    return bool(stripped) and not _SENTENCE_END.search(stripped)


def sanitize_final_answer(text: str, structured_data_shown: bool) -> str:
    """Strip data dumps and internal IDs that a small model leaks into prose.

    Charts, tables and KPIs are rendered as artifacts, so any markdown table or
    hex identifier in the text is a duplicate or an internal detail.
    """
    lines = [line for line in text.strip().splitlines() if not _MARKDOWN_TABLE_ROW.match(line)]
    cleaned = "\n".join(lines)
    cleaned = _ID_PHRASE.sub("", cleaned)
    cleaned = _HEX_ID.sub("", cleaned)
    cleaned = re.sub(r"[ \t]{2,}", " ", cleaned)
    cleaned = re.sub(r"\n{3,}", "\n\n", cleaned).strip()
    if structured_data_shown and not cleaned:
        return _RESULTS_SHOWN_PLACEHOLDER
    return cleaned


def _fallback_takeaway(highlight: str, facts: str = "") -> str:
    """Last-resort sentence when the model returns nothing, using labels only."""
    negative = re.search(r"negative ([^:\n]+): ([^\n]+)", facts)
    if negative and negative[2].strip().lower() != "none":
        measure = negative[1].replace("_", " ").strip()
        return f"{negative[2].strip()} record a negative {measure}."
    match = re.search(r"highest (.+?), second (.+?), lowest (.+?)\.", highlight)
    if match:
        return f"{match[1]} and {match[2]} lead, while {match[3]} trails."
    match = re.search(r"(.+?) is higher than (.+?)\.", highlight)
    if match:
        return f"{match[1]} is ahead of {match[2]}."
    return _RESULTS_SHOWN_PLACEHOLDER


_MAX_CONTEXT_ROWS = 40
_MAX_CELL_CHARS = 60


def _format_data(columns: list[str], rows: list[dict]) -> str:
    """Compact CSV-ish data context for the analyst prompt, capped for the LLM.

    Internal id columns are omitted so the final prose cannot leak them; the
    table/chart already shows every column to the reader.
    """
    visible = [column for column in columns if not str(column).lower().endswith("_id")]
    if not visible:
        visible = list(columns)
    lines = [", ".join(str(column) for column in visible)]
    for row in rows[:_MAX_CONTEXT_ROWS]:
        lines.append(
            ", ".join(str(row.get(column, ""))[:_MAX_CELL_CHARS] for column in visible)
        )
    if len(rows) > _MAX_CONTEXT_ROWS:
        lines.append(f"… {len(rows) - _MAX_CONTEXT_ROWS} more rows omitted")
    return "\n".join(lines)


TOOL_JSON_RETRY_REMINDER = (
    "Your previous tool call was rejected because its JSON arguments were malformed. "
    "Reply with one valid tool call using strict JSON only: no unescaped double quotes "
    "inside string values, no raw newlines inside strings, no trailing commas. In SQL "
    "use single quotes for text values (e.g. WHERE state = 'California') and plain "
    "unquoted identifiers (state, total_sales) — never wrap identifiers in double quotes."
)
LLM_RETRY_REMINDER = (
    "The previous request failed. Reply with one valid tool call using strict JSON "
    "arguments, or a short plain-text answer if no tool is needed."
)


def _is_retryable_llm_error(exc: Exception) -> bool:
    status = getattr(exc, "status_code", None)
    if status in {400, 401, 403, 404, 422}:
        return False
    if _is_malformed_tool_json(exc):
        return True
    return status is None or status == 429 or (isinstance(status, int) and status >= 500)


def _is_malformed_tool_json(exc: Exception) -> bool:
    text = str(exc).lower()
    return "parse tool call arguments" in text or "parse_error.101" in text


def _rate_limit_retry_after(exc: Exception) -> float | None:
    """Seconds until a 429 resets, or None when this is not a rate limit.

    Free tiers often cap input tokens per minute, which a multi-step agent turn
    cannot fit into one window. Waiting is worse than showing the partial work,
    so the caller uses this only to explain the situation.
    """
    status = getattr(exc, "status_code", None)
    if status != 429 and "ratelimit" not in type(exc).__name__.lower():
        return None
    headers = getattr(getattr(exc, "response", None), "headers", None)
    raw = None
    if headers is not None:
        try:
            raw = headers.get("retry-after")
        except Exception:  # noqa: BLE001 - header objects vary by client
            raw = None
    if raw is not None:
        try:
            return max(0.0, float(raw))
        except (TypeError, ValueError):
            pass
    match = re.search(r"try again in ([\d.]+)\s*s", str(exc), re.IGNORECASE)
    return float(match.group(1)) if match else 0.0


def _display_summary(name: str, result: Any, artifact: Any = None) -> str:
    """Short human-facing line for the tool trace.

    The model still receives the complete tool result in the conversation; this
    only shapes what the UI shows, so messages written for the model (result
    ids, follow-up instructions) never leak into the trace.
    """
    if not isinstance(result, dict):
        return "Done"
    error = result.get("error")
    if error:
        return str(error)
    if "duplicate skipped" in str(result.get("message") or "").lower():
        return "Duplicate skipped"

    if isinstance(artifact, dict):
        kind = str(artifact.get("type") or "result")
        kind = "KPI" if kind.lower() == "kpi" else kind.capitalize()
        title = artifact.get("title") or artifact.get("label")
        return f"{kind}: {title}" if title else f"{kind} created"

    if name == "get_tables":
        tables = result.get("tables")
        return f"Found {len(tables)} tables" if isinstance(tables, list) else "Tables listed"
    if name == "get_schema":
        table = result.get("table")
        columns = result.get("columns")
        if table and isinstance(columns, list):
            return f"{table} · {len(columns)} columns"
        return "Schema inspected"
    if name in {"execute_sql", "execute_sql_script"}:
        rows = result.get("row_count")
        if rows is None and isinstance(result.get("results"), list):
            rows = sum(int(item.get("row_count") or 0) for item in result["results"])
        if isinstance(rows, int):
            return f"{rows} row{'' if rows == 1 else 's'}"
        return "Query finished"
    if name == "calculate_statistics":
        stats = result.get("numeric_statistics")
        if isinstance(stats, dict) and stats:
            return f"Statistics for {len(stats)} column{'' if len(stats) == 1 else 's'}"
        return "Statistics computed"
    if name == "summarize_results":
        components = result.get("components")
        if isinstance(components, list):
            return f"{len(components)} component{'' if len(components) == 1 else 's'} summarized"
        return "Results summarized"
    return "Done"


def _tool_impl(name: str, args: dict, ctx: ToolContext) -> dict:
    """Dispatch a tool chosen by the LLM. Unknown names return an error result."""
    if name == "get_tables":
        return discovery.get_tables()
    if name == "get_schema":
        return discovery.get_schema(str(args.get("table_name", "")))
    if name == "execute_sql":
        return query.execute_sql(str(args.get("sql", "")), ctx)
    if name == "execute_sql_script":
        return query.execute_sql_script(str(args.get("sql", "")), ctx)
    if name == "calculate_statistics":
        return analysis.calculate_statistics(
            str(args.get("result_id", "")),
            ctx,
            columns=args.get("columns"),
        )
    if name == "summarize_results":
        return analysis.summarize_results(ctx, result_id=args.get("result_id") or None)
    if name == "create_plotly_chart":
        return presentation.create_plotly_chart(
            args.get("spec"),
            ctx,
            result_id=args.get("result_id"),
            title=str(args.get("title", "Custom chart")),
        )
    if name == "create_table":
        return presentation.create_table(
            result_id=args.get("result_id"),
            ctx=ctx,
            sql=args.get("sql"),
            title=str(args.get("title", "Results")),
            max_rows=int(args.get("max_rows", 100) or 100),
        )
    if name == "create_kpi":
        return presentation.create_kpi(
            str(args.get("result_id", "")),
            str(args.get("value_column", "")),
            ctx,
            label=str(args.get("label", "Metric")),
            aggregation=str(args.get("aggregation", "sum")),
            format=str(args.get("format", "number")),
        )
    return {"error": f"Unknown tool '{name}'. Use one of the provided tools."}


def run_agent(conversation: Conversation, user_text: str) -> Iterator[dict[str, Any]]:
    """Yield one event dict per SSE frame for a single user turn."""
    conversation.messages.append({"role": "user", "content": user_text})
    conversation.ui_messages.append({"role": "user", "content": user_text})
    if len(conversation.ui_messages) == 1:
        conversation.title = user_text[:60] + ("…" if len(user_text) > 60 else "")
    save_conversation(conversation)
    yield {"type": "conversation", "conversation_id": conversation.id}

    steps: list[dict[str, Any]] = []
    artifacts: list[dict[str, Any]] = []
    reasoning_parts: list[str] = []
    last_highlight = ""
    last_result_id: str | None = None
    # Everything actually rendered for the reader (chart/table/KPI) with the
    # SQL result behind it, so the closing takeaway describes what is on screen
    # instead of a later exploratory query.
    presented: list[dict[str, Any]] = []
    final_text = ""
    forced_attempts = 0
    pending_forced_tool: str | None = None
    presented_by_result: dict[str, set[str]] = {}
    artifact_signatures: set[str] = set()
    chart_counts_by_result: dict[str, int] = {}
    chart_kinds_by_result: dict[str, set[str]] = {}
    # The SQL text behind each stored result, so a summary can link what was
    # queried to what was shown.
    sql_by_result: dict[str, str] = {}
    result_signatures: dict[str, str] = {}
    # Exact SQL already run in this turn, so an identical re-run returns the
    # stored result instead of executing again and restarting the loop.
    executed_sql: dict[str, dict[str, Any]] = {}
    # True once the model re-read its own components through summarize_results;
    # from then on its own analysis is trusted over the generated takeaway.
    grounded = False
    ctx = ToolContext(conversation_id=conversation.id, presented=presented)

    def _sql_key(sql: str) -> str:
        """Whitespace-insensitive key for an exact SQL statement."""
        return " ".join(str(sql).split()).rstrip(";").strip()

    def _series_columns() -> list[str] | None:
        """Columns of the latest stored result when it is a multi-row series."""
        if not last_result_id:
            return None
        try:
            frame = get_store(ctx.conversation_id).get(last_result_id)
        except Exception:  # noqa: BLE001 - missing result means nothing to present
            return None
        if len(frame) <= 1:
            return None
        return [str(column) for column in frame.columns]

    def _mixed_measures() -> tuple[list[str], list[str]] | None:
        columns = _series_columns()
        if not columns:
            return None
        return presentation.mixed_measure_columns(columns)

    def _result_signature(result_id: str) -> str:
        """Content signature of a stored result.

        Re-running the same query yields a new result id; keying presentation
        bookkeeping by content stops the loop from demanding the same chart
        again for identical rows.
        """
        cached = result_signatures.get(result_id)
        if cached:
            return cached
        try:
            frame = get_store(ctx.conversation_id).get(result_id)
        except Exception:  # noqa: BLE001 - unknown result: fall back to the id
            signature = result_id
        else:
            digest = hashlib.sha1()
            digest.update(json.dumps([str(column) for column in frame.columns]).encode())
            digest.update(frame.to_csv(index=False).encode())
            signature = digest.hexdigest()
        result_signatures[result_id] = signature
        return signature

    def _missing_series_parts() -> list[str]:
        """Chart/table pieces still missing for the latest multi-row result."""
        if any(step["tool"] == "calculate_statistics" for step in steps):
            return []
        if any(artifact.get("type") == "kpi" for artifact in artifacts):
            return []
        if not _series_columns():
            return []
        key = _result_signature(last_result_id or "")
        shown = presented_by_result.get(key, set())
        missing = [kind for kind in ("chart", "table") if kind not in shown]
        # A result with both amounts and percentages needs two focused charts,
        # not one mixed chart. Keep asking until the second chart exists.
        if (
            "chart" not in missing
            and _mixed_measures()
            and chart_counts_by_result.get(key, 0) < 2
        ):
            missing.append("chart")
        return [kind for kind in ("chart", "table") if kind in missing]

    def _artifact_signature(artifact: dict[str, Any]) -> str:
        """Content signature used to suppress duplicate tables/charts in a turn."""
        kind = artifact.get("type")
        if kind == "table":
            core: Any = {
                "type": "table",
                "columns": artifact.get("columns"),
                "rows": artifact.get("rows"),
            }
        elif kind == "chart":
            spec = artifact.get("spec") or {}
            layout = {
                key: value
                for key, value in (spec.get("layout") or {}).items()
                if key != "title"
            }
            core = {"type": "chart", "data": spec.get("data"), "layout": layout}
        else:
            core = artifact
        return json.dumps(core, sort_keys=True, default=str)

    def _presentation_reminder(missing: list[str]) -> str:
        columns = ", ".join(_series_columns() or [])
        mixed = _mixed_measures()
        key = _result_signature(last_result_id or "")
        chart_count = chart_counts_by_result.get(key, 0)
        if "chart" in missing and mixed and chart_count >= 1:
            amounts, rates = mixed
            kinds = chart_kinds_by_result.get(key, set())
            if kinds == {"amount"}:
                target = rates
                shown_label = "amount"
            elif kinds == {"rate"}:
                target = amounts
                shown_label = "percentage"
            else:
                target = rates
                shown_label = "one kind of"
            return (
                f"The result has both amounts ({', '.join(amounts)}) and "
                f"percentages ({', '.join(rates)}). A chart already shows the "
                f"{shown_label} measures, but this needs a SECOND chart. Call "
                f"create_plotly_chart with result_id {last_result_id} for these "
                f"remaining columns: {', '.join(target)}. Use a separate title, "
                "do not combine amounts and percentages in one chart, and do not "
                "recreate the first chart. Do not answer in text yet."
            )
        if missing == ["chart", "table"]:
            return (
                f"The query result (result_id {last_result_id}; columns: "
                f"{columns}) is not presented yet. Call create_plotly_chart FIRST "
                f"with result_id {last_result_id} using the exact column names, "
                f"then call create_table with the same result_id. Do not answer "
                "in text yet."
            )
        if missing == ["chart"]:
            return (
                "The table is displayed, but the chart is still missing. Call "
                f"create_plotly_chart with result_id {last_result_id} using the "
                f"exact column names ({columns}). Do not answer in text yet."
            )
        return (
            "The chart is displayed, but the table is still missing. Call "
            f"create_table with result_id {last_result_id}. Do not answer in "
            "text yet."
        )

    def brief_answer() -> Iterator[dict[str, Any]]:
        """Stream an analyst interpretation; data is context, never echoed."""
        # Ground the takeaway in what the reader was actually shown: every
        # presented chart/table/KPI plus the SQL result behind it. Later
        # exploratory queries that were never presented must not leak in.
        store = get_store(ctx.conversation_id)
        blocks: list[str] = []
        facts_parts: list[str] = []
        seen_results: set[str] = set()

        def add_result(result_id: str) -> None:
            if not result_id or result_id in seen_results:
                return
            try:
                frame = store.get(result_id)
            except Exception:  # noqa: BLE001 - a missing result is simply skipped
                return
            seen_results.add(result_id)
            rows = frame.to_dict("records")
            blocks.append(_format_data(frame.columns.tolist(), rows))
            facts = query.result_facts(rows, frame.columns.tolist())
            if facts:
                facts_parts.append(facts)

        for entry in presented:
            add_result(str(entry.get("result_id") or ""))
        if not seen_results:
            add_result(last_result_id or "")

        shown = "\n".join(
            f"{entry['type']} '{entry['title']}'"
            + (f" (SQL: {entry['sql']})" if entry.get("sql") else "")
            for entry in presented
            if entry.get("title")
        )
        data = "\n\n".join(
            ([f"Components already shown:\n{shown}"] if shown else []) + blocks
        )
        facts = "\n".join(facts_parts)
        summary_highlight = (
            str(presented[-1].get("highlight") or "") if presented else ""
        ) or last_highlight
        parts: list[str] = []
        # First try with the data; if the model burns its budget on reasoning,
        # retry with the much shorter label-only prompt.
        for payload in (
            {"data": data, "highlight": summary_highlight, "facts": facts},
            {"data": "", "highlight": summary_highlight, "facts": facts},
        ):
            try:
                for chunk in llm.finalize_stream(user_text, **payload):
                    choice = chunk.choices[0] if chunk.choices else None
                    delta = choice.delta if choice is not None else None
                    if delta and delta.content:
                        parts.append(delta.content)
                        yield {"type": "token", "text": delta.content}
            except Exception:  # noqa: BLE001 - keep whatever was streamed
                pass
            if parts:
                break
        return sanitize_final_answer(
            "".join(parts).strip() or _fallback_takeaway(summary_highlight, facts),
            structured_data_shown=True,
        )

    for _ in range(settings.max_tool_steps):
        # Remind the model at the moment it writes the answer that the data is
        # already rendered. This is much more effective with a small local LLM
        # than a rule buried at the start of a long system prompt. Only force
        # presentation of the latest result once the model has started
        # presenting it (or tries to finish), so exploratory SQL runs are free.
        messages: list[dict[str, Any]] = list(conversation.messages)
        tool_choice: Any = "auto"
        missing = _missing_series_parts()
        shown = (
            presented_by_result.get(_result_signature(last_result_id), set())
            if last_result_id
            else set()
        )
        has_partial = bool(shown & {"chart", "table"}) and bool(missing)
        if pending_forced_tool:
            forced_tool = pending_forced_tool
            pending_forced_tool = None
            tool_choice = {"type": "function", "function": {"name": forced_tool}}
            messages.append(
                {
                    "role": "system",
                    "content": _presentation_reminder(missing or ["chart", "table"]),
                }
            )
            forced_attempts += 1
        elif has_partial and forced_attempts < 4:
            forced_tool = "create_plotly_chart" if "chart" in missing else "create_table"
            tool_choice = {"type": "function", "function": {"name": forced_tool}}
            messages.append(
                {"role": "system", "content": _presentation_reminder(missing)}
            )
            forced_attempts += 1
        elif (
            not missing
            and any(
                artifact.get("type") in {"chart", "table", "kpi"}
                for artifact in artifacts
            )
        ):
            messages.append({"role": "system", "content": ANSWER_REMINDER})

        # A small model occasionally emits a malformed JSON tool call (e.g. an
        # unescaped double quote in SQL). llama.cpp rejects the whole request
        # with a 500 before returning anything, so retry the same turn with a
        # short corrective reminder instead of failing the chat.
        content_parts: list[str] = []
        reasoning_buf: list[str] = []
        tool_calls: dict[int, dict[str, str]] = {}
        for attempt in range(3):
            content_parts = []
            reasoning_buf = []
            tool_calls = {}
            try:
                stream = llm.stream(messages, tool_choice=tool_choice)
                for chunk in stream:
                    choice = chunk.choices[0] if chunk.choices else None
                    if choice is None:
                        continue
                    delta = choice.delta

                    if delta.content:
                        content_parts.append(delta.content)

                    chunk_reasoning = getattr(delta, "reasoning_content", None)
                    if chunk_reasoning:
                        reasoning_buf.append(chunk_reasoning)
                        yield {"type": "reasoning", "text": chunk_reasoning}

                    for call_delta in getattr(delta, "tool_calls", None) or []:
                        slot = tool_calls.setdefault(
                            call_delta.index, {"id": "", "name": "", "arguments": ""}
                        )
                        if call_delta.id:
                            slot["id"] = call_delta.id
                        function = getattr(call_delta, "function", None)
                        if function is not None:
                            if function.name:
                                slot["name"] += function.name
                            if function.arguments:
                                slot["arguments"] += function.arguments
                break
            except Exception as exc:  # noqa: BLE001 - provider failure becomes a UI error
                retry_after = _rate_limit_retry_after(exc)
                if retry_after is not None:
                    wait = (
                        f" Try again in about {max(1, round(retry_after))}s."
                        if retry_after
                        else ""
                    )
                    partial = {
                        "role": "assistant",
                        "content": (
                            "I hit the live model's free-tier rate limit before "
                            "finishing. The steps above are what I found so far; "
                            "guided examples in Recent show the complete walkthrough."
                        ),
                        "reasoning": "\n\n".join(reasoning_parts),
                        "artifacts": artifacts,
                        "steps": steps,
                    }
                    conversation.ui_messages.append(partial)
                    save_conversation(conversation)
                    yield {"type": "message", **partial}
                    yield {
                        "type": "error",
                        "message": "Free-tier rate limit reached." + wait,
                    }
                    return
                if attempt < 2 and _is_retryable_llm_error(exc):
                    messages.append(
                        {
                            "role": "system",
                            "content": (
                                TOOL_JSON_RETRY_REMINDER
                                if _is_malformed_tool_json(exc)
                                else LLM_RETRY_REMINDER
                            ),
                        }
                    )
                    time.sleep(0.15 * (attempt + 1))
                    continue
                if _is_malformed_tool_json(exc):
                    message = (
                        "The model produced a malformed tool call. "
                        "Please send the question again."
                    )
                else:
                    message = f"LLM request failed: {type(exc).__name__}: {exc}"
                yield {"type": "error", "message": message}
                return

        if reasoning_buf:
            reasoning_parts.append("".join(reasoning_buf))

        calls = [tool_calls[key] for key in sorted(tool_calls)]
        assistant_message: dict[str, Any] = {
            "role": "assistant",
            "content": "".join(content_parts) or None,
        }
        if calls:
            assistant_message["tool_calls"] = [
                {
                    "id": call["id"],
                    "type": "function",
                    "function": {
                        "name": call["name"],
                        "arguments": call["arguments"] or "{}",
                    },
                }
                for call in calls
            ]
        conversation.messages.append(assistant_message)

        if not calls:
            missing = _missing_series_parts()
            if missing and forced_attempts < 4:
                pending_forced_tool = (
                    "create_plotly_chart" if "chart" in missing else "create_table"
                )
                continue
            if any(a.get("type") in {"chart", "table"} for a in artifacts):
                own_text = sanitize_final_answer(
                    "".join(content_parts).strip(), structured_data_shown=True
                )
                if (
                    grounded
                    and own_text
                    and own_text != _RESULTS_SHOWN_PLACEHOLDER
                    and not _looks_incomplete(own_text)
                ):
                    # The model re-read its own components with
                    # summarize_results, so keep its analysis.
                    final_text = own_text
                else:
                    # The chart/table already shows the data. Generate the prose
                    # from word-only facts so the model cannot restate the rows.
                    final_text = yield from brief_answer()
                # Keep history clean: store the final takeaway, not the raw dump.
                conversation.messages[-1]["content"] = final_text
            else:
                final_text = sanitize_final_answer(
                    "".join(content_parts).strip(), structured_data_shown=False
                ) or "I couldn't produce an answer."
            break

        for call in calls:
            name = call["name"]
            step_id = call["id"] or uuid.uuid4().hex[:8]
            try:
                args = json.loads(call["arguments"] or "{}")
                if not isinstance(args, dict):
                    raise ValueError("Tool arguments must be a JSON object.")
            except (json.JSONDecodeError, ValueError) as exc:
                args = {}
                result: dict[str, Any] = {"error": f"Invalid tool arguments: {exc}"}
            else:
                yield {"type": "step_start", "id": step_id, "tool": name, "args": args}
                started = time.perf_counter()
                sql_text = str(args.get("sql") or "") if name in {
                    "execute_sql",
                    "execute_sql_script",
                } else ""
                replay = executed_sql.get(_sql_key(sql_text)) if sql_text else None
                if replay is not None:
                    result = dict(replay)
                    result["message"] = (
                        f"You already ran this exact query; result_id "
                        f"{replay.get('result_id')} holds the same rows. Do not run "
                        "it again: present it with the chart/table tools."
                    )
                else:
                    try:
                        result = _tool_impl(name, args, ctx)
                    except Exception as exc:  # noqa: BLE001 - errors are fed back to the model
                        result = {"error": f"{type(exc).__name__}: {exc}"}
                    if sql_text and isinstance(result, dict) and not result.get("error"):
                        executed_sql[_sql_key(sql_text)] = dict(result)
                duration_ms = round((time.perf_counter() - started) * 1000, 1)
                result["_duration_ms"] = duration_ms

            if isinstance(result, dict) and result.get("highlight"):
                last_highlight = str(result["highlight"])
            result_id = (
                str(result["result_id"])
                if isinstance(result, dict) and result.get("result_id")
                else None
            )
            if result_id:
                last_result_id = result_id
                if name in {"execute_sql", "execute_sql_script"} and args.get("sql"):
                    sql_by_result[result_id] = str(args["sql"])
            artifact = result.pop("artifact", None) if isinstance(result, dict) else None
            if artifact:
                artifact_type = str(artifact.get("type", "result"))
                signature = _artifact_signature(artifact)
                result_key = _result_signature(result_id) if result_id else ""
                if signature in artifact_signatures:
                    result["message"] = (
                        f"This {artifact_type} is already displayed; duplicate skipped."
                    )
                    if result_id:
                        presented_by_result.setdefault(result_key, set()).add(artifact_type)
                else:
                    artifact_signatures.add(signature)
                    artifacts.append(artifact)
                    chart_type = ""
                    if artifact_type == "chart" and isinstance(artifact.get("spec"), dict):
                        traces = artifact["spec"].get("data")
                        if isinstance(traces, list):
                            chart_type = " + ".join(
                                sorted(
                                    {
                                        str(trace.get("type"))
                                        for trace in traces
                                        if isinstance(trace, dict) and trace.get("type")
                                    }
                                )
                            )
                    presented.append(
                        {
                            "result_id": result_id or "",
                            "type": artifact_type,
                            "title": str(
                                artifact.get("title") or artifact.get("label") or ""
                            ),
                            "chart_type": chart_type,
                            "sql": sql_by_result.get(result_id or "", ""),
                            "highlight": last_highlight,
                        }
                    )
                    if result_id:
                        presented_by_result.setdefault(result_key, set()).add(artifact_type)
                        if artifact_type == "chart":
                            chart_counts_by_result[result_key] = (
                                chart_counts_by_result.get(result_key, 0) + 1
                            )
                            kinds = result.get("measure_kinds")
                            if isinstance(kinds, list):
                                chart_kinds_by_result.setdefault(result_key, set()).update(
                                    str(kind) for kind in kinds
                                )
            duration_ms = result.pop("_duration_ms", 0) if isinstance(result, dict) else 0
            status = "error" if isinstance(result, dict) and "error" in result else "ok"
            if name == "summarize_results" and status == "ok":
                grounded = True
            # The UI gets a distilled, human-readable line; the model already
            # received the full result above as the tool message content.
            summary = _display_summary(name, result, artifact)
            step = {
                "id": step_id,
                "tool": name,
                "args": args,
                "status": status,
                "summary": str(summary),
                "duration_ms": duration_ms,
            }
            steps.append(step)
            yield {"type": "step", **step}
            conversation.messages.append(
                {
                    "role": "tool",
                    "tool_call_id": call["id"],
                    "content": json.dumps(result, ensure_ascii=False, default=str),
                }
            )
    else:
        # Ran out of steps. If something was already rendered, still give the
        # brief takeaway instead of an error-only answer.
        if any(a.get("type") in {"chart", "table"} for a in artifacts):
            final_text = yield from brief_answer()
        else:
            final_text = (
                "I reached the tool-call limit before finishing. "
                "Please try a narrower question."
            )

    assistant_ui = {
        "role": "assistant",
        "content": final_text,
        "reasoning": "\n\n".join(reasoning_parts),
        "artifacts": artifacts,
        "steps": steps,
    }
    conversation.ui_messages.append(assistant_ui)
    save_conversation(conversation)
    yield {"type": "message", **assistant_ui}
    yield {"type": "done", "conversation_id": conversation.id}
