"""Unit tests for the read-only guard and tool implementations."""
from __future__ import annotations

import pytest

from backend.database import QueryError, execute_readonly_sql, initialize_database
from backend.tools import ToolContext, analysis, discovery, presentation, query


@pytest.fixture(autouse=True, scope="module")
def database() -> None:
    initialize_database()


@pytest.mark.parametrize(
    "sql",
    [
        "DELETE FROM orders",
        "SELECT 1; DROP TABLE orders",
        "PRAGMA table_info(orders)",
        "ATTACH DATABASE 'x.db' AS x",
        "UPDATE customers SET name = 'x'",
    ],
)
def test_write_and_multi_statement_queries_are_rejected(sql: str) -> None:
    with pytest.raises(QueryError):
        execute_readonly_sql(sql)


@pytest.mark.parametrize(
    "sql",
    [
        # Reasoning leaked into the sql argument, as small models do.
        "SELECT strftime('%Y-%m', order_date) AS month FROM orders "
        "ORDER BY order_date? Actually group by month. Need proper grouping: "
        "SELECT strftime('%Y-%m', order_date) FROM orders",
        "SELECT 1 AS one ? wait, this needs a WHERE clause",
    ],
)
def test_leaked_reasoning_inside_sql_is_rejected(sql: str) -> None:
    with pytest.raises(QueryError, match="ONE finished SQL statement"):
        execute_readonly_sql(sql)


def test_leaked_reasoning_is_reported_by_the_execute_sql_tool() -> None:
    ctx = ToolContext("test-conversation")
    result = query.execute_sql("SELECT 1 AS one? Actually this is wrong.", ctx)
    assert "ONE finished SQL statement" in result["error"]


def test_question_marks_in_strings_and_comments_are_allowed() -> None:
    assert execute_readonly_sql("SELECT 'why?' AS q").rows[0]["q"] == "why?"
    assert execute_readonly_sql("SELECT 1 AS one /* is this ok? */").rows[0]["one"] == 1
    assert execute_readonly_sql("SELECT 1 AS one -- is this ok?").rows[0]["one"] == 1


def test_question_mark_placeholder_is_allowed_with_bound_parameters() -> None:
    assert execute_readonly_sql("SELECT ? AS value", [7]).rows[0]["value"] == 7


def test_sql_results_are_not_row_capped() -> None:
    result = execute_readonly_sql("SELECT * FROM orders")
    expected = execute_readonly_sql("SELECT COUNT(*) AS n FROM orders").rows[0]["n"]
    assert result.row_count == expected
    assert result.truncated is False


def test_discovery_tools() -> None:
    tables = discovery.get_tables()
    assert "orders" in [t["name"] for t in tables["tables"]]
    schema = discovery.get_schema("orders")
    assert schema["table"] == "orders"
    assert any(c["column_name"] == "order_date" for c in schema["columns"])
    assert discovery.get_schema("not_a_table")["error"]

    # Profiles come from the data itself, so the model can see what a column
    # can contain (e.g. discount is a positive rate) without hardcoded rules.
    items = discovery.get_schema("order_items")
    discount = next(p for p in items["profiles"] if p["column"] == "discount")
    assert discount["min"] >= 0
    assert discount["values"] == sorted(discount["values"])
    sales = next(p for p in items["profiles"] if p["column"] == "sales")
    assert sales["max"] > sales["min"] > 0
    assert "values" not in sales


def test_summarize_results_reads_the_presented_components() -> None:
    ctx = ToolContext("test-conversation")
    sql = (
        "SELECT p.category AS category, SUM(oi.profit) AS total_profit "
        "FROM order_items oi JOIN products p ON p.product_id = oi.product_id "
        "GROUP BY p.category"
    )
    executed = query.execute_sql(sql, ctx)
    assert executed.get("error") is None
    ctx.presented.append(
        {
            "result_id": executed["result_id"],
            "type": "table",
            "title": "Profit by category",
            "sql": sql,
        }
    )

    summary = analysis.summarize_results(ctx)
    component = summary["components"][0]
    assert component["title"] == "Profit by category"
    assert component["columns"] == executed["columns"]
    assert component["row_count"] == executed["row_count"]
    assert component["sql"] == sql
    assert component["facts"]

    # Nothing presented yet: the model is told to present something first.
    assert analysis.summarize_results(ToolContext("empty"))["error"]


def test_query_analysis_and_presentation_chain() -> None:
    ctx = ToolContext("test-conversation")
    result = query.execute_sql(
        "SELECT p.category AS category, SUM(oi.sales) AS revenue "
        "FROM order_items oi JOIN products p ON p.product_id = oi.product_id "
        "GROUP BY p.category",
        ctx,
    )
    assert result.get("error") is None
    result_id = result["result_id"]

    stats = analysis.calculate_statistics(result_id, ctx)
    assert "revenue" in stats["numeric_statistics"]
    true_sum = execute_readonly_sql(
        "SELECT SUM(oi.sales) AS v FROM order_items oi "
        "JOIN products p ON p.product_id = oi.product_id"
    ).rows[0]["v"]
    assert stats["numeric_statistics"]["revenue"]["sum"] == pytest.approx(true_sum, rel=1e-6)

    chart = presentation.create_plotly_chart(
        {
            "data": [{"type": "bar", "x": "category", "y": "revenue"}],
            "layout": {"title": "Revenue by category"},
        },
        ctx,
        result_id=result_id,
        title="Revenue by category",
    )
    assert chart["artifact"]["type"] == "chart"
    chart_id = chart["artifact"]["chart_id"]
    from backend.chart_store import load_chart

    saved = load_chart(ctx.conversation_id, chart_id)
    assert saved["spec"]["data"]
    assert saved["title"] == "Revenue by category"

    table = presentation.create_table(result_id, ctx=ctx, title="Categories")
    assert len(table["artifact"]["rows"]) == 3

    kpi = presentation.create_kpi(result_id, "revenue", ctx, label="Revenue")
    assert kpi["artifact"]["value"] > 0

    bad_kpi = presentation.create_kpi(result_id, "sales", ctx, label="Bad")
    assert "error" in bad_kpi
    assert "categor" in bad_kpi["error"] and "revenue" in bad_kpi["error"]

    big = query.execute_sql("SELECT row_id, sales FROM order_items", ctx)
    big_table = presentation.create_table(big["result_id"], ctx=ctx, title="Line items")
    assert len(big_table["artifact"]["rows"]) == 100

    bad = query.execute_sql("DELETE FROM orders", ctx)
    assert "error" in bad


def test_highlight_uses_labels_and_ranks_only() -> None:
    ctx = ToolContext("highlight-test")
    result = query.execute_sql(
        "SELECT p.category AS category, SUM(oi.sales) AS revenue "
        "FROM order_items oi JOIN products p ON p.product_id = oi.product_id "
        "GROUP BY p.category",
        ctx,
    )
    highlight = result["highlight"]
    assert highlight == (
        "By revenue: highest Technology, second Furniture, lowest Office Supplies."
    )
    # No numeric values may leak into the facts used for the final answer.
    assert not any(char.isdigit() for char in highlight)

    single = query.execute_sql("SELECT SUM(sales) AS total FROM order_items", ctx)
    assert single["highlight"] == ""


def test_small_results_include_every_row_and_large_ones_are_capped() -> None:
    ctx = ToolContext("coverage-test")
    small = query.execute_sql(
        "SELECT p.sub_category AS sub_category, AVG(oi.discount) AS avg_discount "
        "FROM order_items oi JOIN products p ON p.product_id = oi.product_id "
        "WHERE oi.profit < 0 GROUP BY p.sub_category",
        ctx,
    )
    # Every row reaches the model so it has no reason to re-run the query.
    assert small["row_count"] == 12
    assert len(small["preview"]) == 12
    assert small["complete"] is True
    assert "All 12 rows are included" in small["message"]

    big = query.execute_sql("SELECT row_id, sales FROM order_items", ctx)
    assert big["row_count"] > 50
    assert len(big["preview"]) == 50
    assert big["complete"] is False
    assert "first 50 of" in big["message"]
    assert "do not re-run" in big["message"]


def test_summarize_results_reads_a_stored_result_before_presentation() -> None:
    ctx = ToolContext("summary-before-present")
    executed = query.execute_sql(
        "SELECT p.category AS category, SUM(oi.profit) AS total_profit "
        "FROM order_items oi JOIN products p ON p.product_id = oi.product_id "
        "GROUP BY p.category",
        ctx,
    )
    summary = analysis.summarize_results(ctx, result_id=executed["result_id"])
    assert "error" not in summary
    component = summary["components"][0]
    assert component["row_count"] == executed["row_count"]
    assert component["facts"]

    missing = analysis.summarize_results(ctx, result_id="does-not-exist")
    assert "No stored result" in missing["error"]


def test_execute_sql_script_runs_statements_in_sequence() -> None:
    ctx = ToolContext("script-test")
    output = query.execute_sql_script(
        "SELECT COUNT(*) AS n FROM customers; SELECT COUNT(*) AS n FROM orders;",
        ctx,
    )
    assert "error" not in output
    assert len(output["results"]) == 2
    assert all(item["row_count"] == 1 for item in output["results"])
    assert output["result_id"]

    quoted = query.execute_sql_script("SELECT 'a;b' AS label;", ctx)
    assert quoted["results"][0]["preview"][0]["label"] == "a;b"

    rejected = query.execute_sql_script("SELECT 1; DELETE FROM orders", ctx)
    assert "error" in rejected


def test_create_table_from_sql_and_disk_persistence() -> None:
    from backend.result_store import _STORES, get_store

    conversation = "persistence-test"
    table = presentation.create_table(
        sql="SELECT 1 AS n, 'alpha' AS label",
        ctx=ToolContext(conversation),
        title="Tiny table",
    )
    assert "error" not in table
    result_id = table["result_id"]
    assert table["artifact"]["rows"] == [[1, "alpha"]]

    store = get_store(conversation)
    path = store.location(result_id)
    assert path.exists()

    # Drop the in-memory store and load the result id back from disk.
    _STORES.pop(conversation)
    reloaded = get_store(conversation).get(result_id)
    assert list(reloaded["n"]) == [1]
