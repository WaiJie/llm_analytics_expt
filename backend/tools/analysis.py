"""Descriptive statistics and result summarization tools."""
from __future__ import annotations

import pandas as pd

from ..result_store import get_store
from . import ToolContext
from .query import result_facts

_NUMERIC_STATS = ["count", "mean", "std", "min", "25%", "50%", "75%", "max"]


def calculate_statistics(
    result_id: str,
    ctx: ToolContext,
    columns: list[str] | None = None,
) -> dict:
    """Summarise numeric columns and the most common categorical values."""
    try:
        frame = get_store(ctx.conversation_id).get(result_id)
    except KeyError as exc:
        return {"error": str(exc)}

    if frame.empty:
        return {"error": "The stored result has no rows to analyse."}

    numeric = frame.select_dtypes(include="number")
    if columns:
        numeric = numeric[[c for c in columns if c in numeric.columns]]
    if numeric.empty:
        return {
            "error": "No numeric columns found. Use a query that SELECTs numeric values."
        }

    described = numeric.describe().to_dict()
    # DataFrame.describe() does not include a sum row, so compute it explicitly.
    sums = numeric.sum(numeric_only=True).to_dict()
    statistics: dict[str, dict] = {}
    for column in numeric.columns:
        values = described.get(column, {})
        stats = {
            key: (round(float(values[key]), 4) if pd.notna(values.get(key)) else None)
            for key in _NUMERIC_STATS
            if key in values
        }
        total = sums.get(column)
        stats["sum"] = round(float(total), 4) if pd.notna(total) else None
        statistics[str(column)] = stats

    top_categories: dict[str, list[dict]] = {}
    for column in list(frame.select_dtypes(include=["object", "string"]).columns)[:3]:
        counts = frame[column].value_counts().head(5)
        top_categories[str(column)] = [
            {"value": str(key), "count": int(value)} for key, value in counts.items()
        ]

    return {
        "result_id": result_id,
        "row_count": int(len(frame)),
        "numeric_statistics": statistics,
        "top_categories": top_categories,
        "message": (
            f"Computed statistics for {len(statistics)} numeric column(s). "
            "Present them with create_table."
        ),
    }


def summarize_results(ctx: ToolContext, result_id: str | None = None) -> dict:
    """Summarise the tables, charts and KPIs already shown, with verified facts.

    Reads the artifacts presented in this answer and the SQL results behind
    them, so the model can write its analysis from real figures instead of
    from memory of the tool loop.
    """
    entries = [
        entry
        for entry in ctx.presented
        if not result_id or entry.get("result_id") == result_id
    ]
    store = get_store(ctx.conversation_id)
    components: list[dict] = []
    seen_results: set[str] = set()
    for entry in entries:
        component: dict = {
            "type": entry.get("type", "result"),
            "title": entry.get("title") or "",
        }
        if entry.get("chart_type"):
            component["chart_type"] = entry["chart_type"]
        if entry.get("sql"):
            component["sql"] = entry["sql"]
        stored_id = str(entry.get("result_id") or "")
        if stored_id and stored_id not in seen_results:
            seen_results.add(stored_id)
            try:
                frame = store.get(stored_id)
            except KeyError:
                component["rows"] = "The stored rows are no longer available."
            else:
                columns = [str(column) for column in frame.columns]
                rows = frame.to_dict("records")
                component["columns"] = columns
                component["row_count"] = int(len(frame))
                facts = result_facts(rows, columns)
                if facts:
                    component["facts"] = facts.splitlines()
        components.append(component)

    # The model may ask about a stored result before presenting it; read it
    # straight from the store instead of failing the call.
    if not components and result_id:
        try:
            frame = store.get(result_id)
        except KeyError:
            return {
                "error": (
                    f"No stored result with id {result_id}. Run execute_sql first."
                )
            }
        columns = [str(column) for column in frame.columns]
        rows = frame.to_dict("records")
        component = {
            "type": "result",
            "title": "",
            "result_id": result_id,
            "columns": columns,
            "row_count": int(len(frame)),
        }
        facts = result_facts(rows, columns)
        if facts:
            component["facts"] = facts.splitlines()
        components.append(component)

    if not components:
        return {"error": "Nothing has been shown yet. Create a chart, table or KPI first."}

    return {
        "components": components,
        "message": (
            "Write your analysis from these components only: name at most the two "
            "most extreme entries and the overall pattern. Do not repeat every row "
            "and do not list the numbers, in digits or in words. Keep it short and "
            "plain, like a note to a manager: no statistics jargon."
        ),
    }
