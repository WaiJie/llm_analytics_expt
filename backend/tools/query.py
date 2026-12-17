"""Read-only SQL tools backed by the per-conversation result store."""
from __future__ import annotations

import time

from ..config import settings
from ..database import QueryError, execute_readonly_sql, split_sql_statements
from ..internal import references_internal_table
from ..result_store import get_store
from . import ToolContext


def _as_number(value: object) -> float | None:
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, (int, float)):
        return float(value)
    try:
        return float(str(value))
    except (TypeError, ValueError):
        return None


def _humanize(column: str) -> str:
    return column.replace("_", " ").strip()


def result_highlight(rows: list[dict], columns: list[str]) -> str:
    """Describe a result in words only: high/low labels per measure, never values.

    The final answer is generated from this instead of the raw rows so a small
    model cannot restate the data that is already rendered in a chart/table.
    It stays neutral about the question: every measure gets its own label
    summary, and the prompt decides which one is relevant.
    """
    if len(rows) < 2:
        return ""
    label_col = next(
        (column for column in columns if any(isinstance(row.get(column), str) for row in rows)),
        columns[0] if columns else None,
    )
    if not label_col:
        return ""
    parts: list[str] = []
    for column in columns:
        if column == label_col:
            continue
        numbers = [_as_number(row.get(column)) for row in rows]
        if any(number is None for number in numbers):
            continue
        order = sorted(range(len(rows)), key=lambda index: numbers[index], reverse=True)
        labels = [str(rows[index][label_col]) for index in order]
        measure = _humanize(column)
        if len(labels) == 2:
            parts.append(f"By {measure}: {labels[0]} is higher than {labels[1]}.")
        else:
            # Only the top two and the bottom: a full ranking invites the model
            # to enumerate every row, which is exactly the data dump to avoid.
            parts.append(
                f"By {measure}: highest {labels[0]}, second {labels[1]}, "
                f"lowest {labels[-1]}."
            )
        if len(parts) == 2:  # keep the facts short
            break
    return " ".join(parts)


def _label_column(rows: list[dict], columns: list[str]) -> str | None:
    """Pick the most human-readable label column, preferring names over ids."""
    string_columns = [
        column for column in columns if any(isinstance(row.get(column), str) for row in rows)
    ]
    if not string_columns:
        return columns[0] if columns else None
    for column in string_columns:
        if "name" in column.lower() and not column.lower().endswith("_id"):
            return column
    for column in string_columns:
        if not column.lower().endswith("_id"):
            return column
    return string_columns[0]


def result_facts(rows: list[dict], columns: list[str]) -> str:
    """Verified highest/lowest/negative facts per numeric measure.

    Feed these to the final analyst write-up so a small model does not
    misread rankings from the rows, and always notices loss-making entries.
    """
    if len(rows) < 2:
        return ""
    label_col = _label_column(rows, columns)
    if not label_col:
        return ""
    lines: list[str] = []
    for column in columns:
        if column == label_col:
            continue
        values: list[tuple[str, float]] = []
        for row in rows:
            number = _as_number(row.get(column))
            if number is None:
                values = []
                break
            values.append((str(row.get(label_col)), number))
        if not values:
            continue
        ordered = sorted(values, key=lambda item: item[1], reverse=True)
        lines.append(f"highest {column}: {ordered[0][0]} (lowest {ordered[-1][0]})")
        negatives = [name for name, value in values if value < 0]
        lines.append(f"negative {column}: {', '.join(negatives) if negatives else 'none'}")
    return "\n".join(f"- {line}" for line in lines)


def execute_sql(sql: str, ctx: ToolContext) -> dict:
    """Run a read-only SELECT and return a compact preview plus a result_id."""
    if not isinstance(sql, str) or not sql.strip():
        return {"error": "A non-empty SQL string is required."}
    if references_internal_table(sql):
        return {"error": "That table is internal to the app and cannot be queried."}
    try:
        result = execute_readonly_sql(sql)
    except QueryError as exc:
        return {"error": str(exc)}

    if not result.columns:
        return {
            "result_id": None,
            "row_count": 0,
            "columns": [],
            "preview": [],
            "message": "The statement returned no result set.",
        }

    result_id = get_store(ctx.conversation_id).put(result)
    limit = max(1, settings.sql_preview_rows)
    rows = result.rows[:limit]
    complete = len(rows) >= result.row_count
    if complete:
        coverage = (
            f"All {result.row_count} rows are included above; do not query "
            "again for more rows."
        )
    else:
        coverage = (
            f"Showing the first {len(rows)} of {result.row_count} rows. The full "
            "result is stored and every row is rendered by the presentation "
            "tools; do not re-run the query to see the rest."
        )
    return {
        "result_id": result_id,
        "columns": result.columns,
        "row_count": result.row_count,
        "preview": rows,
        "complete": complete,
        "highlight": result_highlight(result.rows, result.columns),
        "elapsed_ms": result.elapsed_ms,
        "message": (
            f"Stored {result.row_count} rows under result_id {result_id}. {coverage} "
            + (
                "This is a data series: call create_plotly_chart first, then create_table with this result_id."
                if result.row_count > 1
                else "This is a single number: call create_kpi with this result_id."
            )
        ),
    }


def execute_sql_script(sql: str, ctx: ToolContext) -> dict:
    """Run several read-only statements in sequence under one time budget."""
    if not isinstance(sql, str) or not sql.strip():
        return {"error": "A non-empty SQL script is required."}
    if references_internal_table(sql):
        return {"error": "That table is internal to the app and cannot be queried."}
    statements = split_sql_statements(sql)
    if not statements:
        return {"error": "No SQL statements found in the script."}

    store = get_store(ctx.conversation_id)
    started = time.perf_counter()
    results: list[dict] = []
    final_id: str | None = None
    final_rows: list[dict] = []
    final_columns: list[str] = []

    for index, statement in enumerate(statements, start=1):
        elapsed_ms = int((time.perf_counter() - started) * 1000)
        remaining = max(100, settings.sql_timeout_ms - elapsed_ms)
        try:
            result = execute_readonly_sql(statement, timeout_ms=remaining)
        except QueryError as exc:
            return {
                "error": f"Statement {index} failed: {exc}",
                "statement": statement[:200],
                "completed": results,
            }
        if not result.columns:
            results.append(
                {
                    "index": index,
                    "statement": statement[:200],
                    "row_count": 0,
                    "columns": [],
                    "preview": [],
                    "result_id": None,
                }
            )
            continue
        result_id = store.put(result)
        final_id = result_id
        final_rows = result.rows
        final_columns = result.columns
        results.append(
            {
                "index": index,
                "statement": statement[:200],
                "result_id": result_id,
                "row_count": result.row_count,
                "columns": result.columns,
                "preview": result.rows[: max(1, settings.sql_preview_rows)],
                "complete": result.row_count <= max(1, settings.sql_preview_rows),
                "elapsed_ms": result.elapsed_ms,
            }
        )

    return {
        "results": results,
        "result_id": final_id,
        "highlight": result_highlight(final_rows, final_columns),
        "message": (
            f"Executed {len(results)} statement(s) in sequence. "
            f"Use result_id {final_id} for charts, tables or statistics."
        ),
    }
