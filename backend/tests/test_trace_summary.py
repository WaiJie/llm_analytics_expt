"""The tool trace shows a human summary; the model still gets the full result."""
from __future__ import annotations

from backend.agent import _display_summary


def test_sql_step_summarizes_rows_not_model_instructions() -> None:
    summary = _display_summary(
        "execute_sql",
        {
            "result_id": "abc123",
            "row_count": 24,
            "message": (
                "Stored 24 rows under result_id abc123. This is a data series: "
                "call create_plotly_chart first, then create_table with this result_id."
            ),
        },
    )
    assert summary == "24 rows"
    assert "result_id" not in summary
    assert "create_plotly_chart" not in summary


def test_sql_script_counts_all_rows() -> None:
    summary = _display_summary(
        "execute_sql_script",
        {"results": [{"row_count": 3}, {"row_count": 4}], "message": "Executed 2 statements"},
    )
    assert summary == "7 rows"


def test_errors_are_shown_verbatim() -> None:
    error = 'SQLite error: near "?": syntax error'
    assert _display_summary("execute_sql", {"error": error}) == error


def test_discovery_results_stay_visible() -> None:
    assert (
        _display_summary("get_tables", {"tables": [{"name": "orders"}, {"name": "customers"}]})
        == "Found 2 tables"
    )
    assert (
        _display_summary("get_schema", {"table": "orders", "columns": ["a", "b", "c"]})
        == "orders · 3 columns"
    )


def test_artifact_title_is_used_for_presentation_tools() -> None:
    assert (
        _display_summary("create_plotly_chart", {}, {"type": "chart", "title": "Sales by category"})
        == "Chart: Sales by category"
    )
    assert _display_summary("create_kpi", {}, {"type": "kpi", "label": "Total sales"}) == (
        "KPI: Total sales"
    )


def test_duplicate_artifacts_are_reported() -> None:
    assert (
        _display_summary(
            "create_table",
            {"message": "This table is already displayed; duplicate skipped."},
            {"type": "table", "title": "Sales"},
        )
        == "Duplicate skipped"
    )
