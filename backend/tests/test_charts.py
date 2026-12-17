"""Plotly specs are persisted like SQL results and loaded by id."""
from __future__ import annotations

import pandas as pd
import pytest

from backend.chart_store import load_chart, save_chart
from backend.tools import ToolContext
from backend.tools.presentation import (
    build_chart_spec,
    build_grouped_bar_spec,
    build_multi_line_spec,
    create_plotly_chart,
)
from backend.tools.query import execute_sql


def test_grouped_bar_spec_puts_profit_beside_sales_in_mustard() -> None:
    frame = pd.DataFrame(
        {
            "category": ["Furniture", "Technology"],
            "sales": [741999.8, 836154.0],
            "profit": [18451.3, 145455.0],
        }
    )
    spec = build_grouped_bar_spec(frame, "category", ["sales", "profit"], "Sales and profit")
    assert [trace["type"] for trace in spec["data"]] == ["bar", "bar"]
    assert [trace["name"] for trace in spec["data"]] == ["Sales", "Profit"]
    assert spec["data"][0]["marker"]["color"] == "#2a251d"
    assert spec["data"][1]["marker"]["color"] == "#c7912a"
    assert spec["layout"]["barmode"] == "group"
    assert spec["layout"]["showlegend"] is True
    assert spec["layout"]["legend"]["orientation"] == "h"
    assert spec["layout"]["legend"]["y"] > 1
    assert spec["layout"]["legend"]["yanchor"] == "bottom"
    assert spec["layout"]["margin"]["t"] >= 86


def test_chart_spec_round_trip() -> None:
    conversation = "chart-store-test"
    spec = {"data": [{"type": "bar", "x": ["a"], "y": [1]}], "layout": {}}
    chart_id = save_chart(conversation, "Tiny chart", spec, chart_id="fixed-chart")
    assert chart_id == "fixed-chart"

    loaded = load_chart(conversation, chart_id)
    assert loaded["title"] == "Tiny chart"
    assert loaded["spec"]["data"] == spec["data"]

    with pytest.raises(KeyError):
        load_chart(conversation, "does-not-exist")


def test_choropleth_and_multi_line_specs() -> None:
    frame = pd.DataFrame(
        {
            "state": ["California", "New York"],
            "sales": [100.0, 50.0],
            "month": ["2014-01", "2014-02"],
            "profit": [10.0, 5.0],
        }
    )
    choro = build_chart_spec(frame, "choropleth", "state", "sales", "Sales by state")
    assert choro["data"][0]["type"] == "choropleth"
    assert choro["data"][0]["locations"] == ["CA", "NY"]

    multi = build_multi_line_spec(frame, "month", ["sales", "profit"], "Trends")
    assert len(multi["data"]) == 2
    assert multi["layout"]["showlegend"] is True
    assert multi["layout"]["legend"]["orientation"] == "h"
    assert multi["layout"]["legend"]["y"] > 1
    assert multi["layout"]["margin"]["t"] >= 86
    assert choro["layout"]["showlegend"] is False
    assert "legend" not in choro["layout"]


def test_multi_line_secondary_axis_labels_both_sides() -> None:
    frame = pd.DataFrame(
        {
            "month": [f"2014-{month:02d}" for month in range(1, 15)],
            "sales": [float(1000 * month) for month in range(1, 15)],
            "profit": [float(10 * month) for month in range(1, 15)],
        }
    )
    spec = build_multi_line_spec(
        frame,
        "month",
        ["sales", "profit"],
        "Sales and profit by month",
        secondary=["profit"],
        x_title="Month",
    )
    assert spec["data"][0].get("yaxis") is None
    assert spec["data"][1]["yaxis"] == "y2"
    assert spec["layout"]["yaxis2"]["overlaying"] == "y"
    assert spec["layout"]["yaxis2"]["side"] == "right"
    assert spec["layout"]["yaxis"]["title"]["text"] == "Sales"
    assert spec["layout"]["yaxis2"]["title"]["text"] == "Profit"
    assert spec["layout"]["yaxis2"]["zeroline"] is False
    assert spec["layout"]["xaxis"]["title"]["text"] == "Month"
    assert spec["layout"]["xaxis"]["tickangle"] == -45
    assert spec["layout"]["margin"]["r"] >= 60


def test_create_plotly_chart_saves_multi_trace_spec() -> None:
    ctx = ToolContext("plotly-tool-test")
    output = create_plotly_chart(
        {
            "data": [
                {"type": "bar", "x": ["a"], "y": [1]},
                {"type": "scatter", "mode": "lines", "x": ["a"], "y": [2]},
            ],
            "layout": {"title": "Two traces"},
        },
        ctx,
        title="Two traces",
    )
    assert "error" not in output
    saved = load_chart(ctx.conversation_id, output["chart_id"])
    assert len(saved["spec"]["data"]) == 2
    assert "template" not in saved["spec"]["layout"]
    assert saved["spec"]["layout"]["legend"]["orientation"] == "h"
    assert saved["spec"]["layout"]["legend"]["y"] > 1
    assert saved["spec"]["layout"]["margin"]["t"] >= 86

    invalid = create_plotly_chart({"data": "not-a-list", "layout": {}}, ctx)
    assert "error" in invalid


def test_line_trace_alias_and_short_error() -> None:
    ctx = ToolContext("line-alias")
    output = create_plotly_chart(
        {"data": [{"type": "line", "x": ["a"], "y": [1]}], "layout": {}},
        ctx,
        title="Line alias",
    )
    assert "error" not in output
    trace = load_chart(ctx.conversation_id, output["chart_id"])["spec"]["data"][0]
    assert trace["type"] == "scatter"
    assert trace["mode"] == "lines"

    invalid = create_plotly_chart({"data": [{"type": "banana"}], "layout": {}}, ctx)
    assert "error" in invalid
    assert len(invalid["error"]) < 400


def test_empty_chart_spec_is_rejected_with_example() -> None:
    ctx = ToolContext("empty-chart")
    output = create_plotly_chart({"data": [], "layout": {}}, ctx, result_id="abc")
    assert "error" in output
    assert "no traces" in output["error"]
    assert "result_id" in output["error"]

    nested = create_plotly_chart(
        {
            "data": [
                {"type": "bar", "data": [{"x": ["category"], "y": [10, 20]}]}
            ],
            "layout": {},
        },
        ctx,
    )
    assert "error" not in nested
    trace = load_chart(ctx.conversation_id, nested["chart_id"])["spec"]["data"][0]
    assert trace["x"] == ["category"]
    assert trace["y"] == [10, 20]


def test_preview_arrays_expand_and_deduplicate() -> None:
    ctx = ToolContext("preview-expand")
    stored = execute_sql(
        "SELECT p.category AS category, SUM(oi.sales) AS revenue "
        "FROM order_items oi JOIN products p ON p.product_id = oi.product_id "
        "GROUP BY p.category",
        ctx,
    )
    output = create_plotly_chart(
        {
            "data": [
                {"type": "bar", "x": ["Furniture"], "y": [741999.7953]},
                {"type": "bar", "x": ["Technology"], "y": [836154.033]},
            ],
            "layout": {},
        },
        ctx,
        result_id=stored["result_id"],
        title="Expanded",
    )
    assert "error" not in output
    traces = load_chart(ctx.conversation_id, output["chart_id"])["spec"]["data"]
    assert len(traces) == 1
    assert len(traces[0]["x"]) == stored["row_count"]


def test_create_plotly_chart_fills_data_from_result_id() -> None:
    ctx = ToolContext("plotly-hydrate")
    stored = execute_sql(
        "SELECT p.category AS category, SUM(oi.sales) AS revenue "
        "FROM order_items oi JOIN products p ON p.product_id = oi.product_id "
        "GROUP BY p.category",
        ctx,
    )
    assert "error" not in stored

    output = create_plotly_chart(
        {
            "data": [{"type": "bar", "x": "category", "y": "revenue"}],
            "layout": {"title": "Hydrated"},
        },
        ctx,
        result_id=stored["result_id"],
        title="Hydrated",
    )
    assert "error" not in output
    trace = load_chart(ctx.conversation_id, output["chart_id"])["spec"]["data"][0]
    assert len(trace["x"]) == 3
    assert isinstance(trace["y"][0], (int, float))
    assert all(isinstance(value, str) for value in trace["x"])

    missing = create_plotly_chart({"data": [], "layout": {}}, ctx, result_id="no-such-id")
    assert "error" in missing

    nested = create_plotly_chart(
        {
            "data": [{"type": "scatter", "mode": "lines", "x": "category", "y": "revenue"}],
            "layout": {},
            "result_id": stored["result_id"],
            "title": "Nested result id",
        },
        ctx,
    )
    assert "error" not in nested
    assert nested["artifact"]["title"] == "Nested result id"


def test_chart_defaults_names_title_and_splits_mixed_units() -> None:
    ctx = ToolContext("chart-quality")
    stored = execute_sql(
        "SELECT 'Bookcases' AS sub_category, -3500.0 AS total_profit, 0.21 AS avg_discount "
        "UNION ALL SELECT 'Tables', -17000.0, 0.26",
        ctx,
    )
    mixed = create_plotly_chart(
        {
            "data": [
                {"type": "bar", "x": "sub_category", "y": "total_profit"},
                {"type": "bar", "x": "sub_category", "y": "avg_discount"},
            ],
            "layout": {},
        },
        ctx,
        result_id=stored["result_id"],
    )
    assert "error" in mixed
    assert "TWO charts" in mixed["error"]
    assert "avg_discount" in mixed["error"]

    amounts = create_plotly_chart(
        {
            "data": [{"type": "bar", "x": "sub_category", "y": "total_profit"}],
            "layout": {},
        },
        ctx,
        result_id=stored["result_id"],
    )
    assert "error" not in amounts
    assert amounts["artifact"]["title"] == "Total Profit by Sub Category"
    spec = load_chart(ctx.conversation_id, amounts["chart_id"])["spec"]
    assert [trace["name"] for trace in spec["data"]] == ["Total Profit"]

    rates = create_plotly_chart(
        {
            "data": [{"type": "bar", "x": "sub_category", "y": "avg_discount"}],
            "layout": {},
        },
        ctx,
        result_id=stored["result_id"],
    )
    assert "error" not in rates
    assert rates["artifact"]["title"] == "Avg Discount by Sub Category"

    layout_titled = create_plotly_chart(
        {"data": [{"type": "bar", "x": "sub_category", "y": "total_profit"}], "layout": {"title": "Losses"}},
        ctx,
        result_id=stored["result_id"],
    )
    assert layout_titled["artifact"]["title"] == "Losses"


def test_extreme_same_unit_scales_use_secondary_axis() -> None:
    ctx = ToolContext("chart-scales")
    stored = execute_sql(
        "SELECT 'A' AS category, 5000000.0 AS total_sales, 2500.0 AS total_profit "
        "UNION ALL SELECT 'B', 4000000.0, 1800.0",
        ctx,
    )
    output = create_plotly_chart(
        {
            "data": [
                {"type": "bar", "x": "category", "y": "total_sales"},
                {"type": "bar", "x": "category", "y": "total_profit"},
            ],
            "layout": {},
        },
        ctx,
        result_id=stored["result_id"],
    )
    assert "error" not in output
    spec = load_chart(ctx.conversation_id, output["chart_id"])["spec"]
    assert spec["data"][1]["yaxis"] == "y2"
    assert spec["layout"]["yaxis2"]["overlaying"] == "y"
    assert spec["layout"]["showlegend"] is True
    assert spec["layout"]["legend"]["orientation"] == "h"
    assert spec["layout"]["legend"]["xanchor"] == "center"
    assert spec["layout"]["legend"]["y"] > 1
    assert spec["layout"]["margin"]["t"] >= 86


def test_single_series_chart_drops_legend_even_if_requested() -> None:
    ctx = ToolContext("chart-no-legend")
    stored = execute_sql(
        "SELECT 'Bookcases' AS sub_category, -3500.0 AS total_profit "
        "UNION ALL SELECT 'Tables', -17000.0",
        ctx,
    )
    output = create_plotly_chart(
        {
            "data": [{"type": "bar", "x": "sub_category", "y": "total_profit"}],
            "layout": {
                "title": "Profit by sub-category",
                "showlegend": True,
                "legend": {"orientation": "h", "y": -0.3},
                "xaxis": {"tickangle": -45},
            },
        },
        ctx,
        result_id=stored["result_id"],
    )
    assert "error" not in output
    layout = load_chart(ctx.conversation_id, output["chart_id"])["spec"]["layout"]
    assert layout["showlegend"] is False
    assert "legend" not in layout


def test_pie_legend_sits_on_the_right_side() -> None:
    ctx = ToolContext("chart-pie-legend")
    stored = execute_sql(
        "SELECT 'Consumer' AS segment, 100.0 AS sales "
        "UNION ALL SELECT 'Corporate', 80.0 "
        "UNION ALL SELECT 'Home Office', 40.0",
        ctx,
    )
    output = create_plotly_chart(
        {
            "data": [{"type": "pie", "labels": "segment", "values": "sales"}],
            "layout": {"title": "Sales by segment"},
        },
        ctx,
        result_id=stored["result_id"],
    )
    assert "error" not in output
    layout = load_chart(ctx.conversation_id, output["chart_id"])["spec"]["layout"]
    assert layout["showlegend"] is True
    assert layout["legend"]["orientation"] == "v"
    assert layout["legend"]["x"] >= 1
    assert layout["legend"]["xanchor"] == "left"
    assert layout["margin"]["r"] >= 110


def test_rotated_tick_labels_keep_multi_series_legend_above_plot() -> None:
    ctx = ToolContext("chart-rotated-labels")
    stored = execute_sql(
        "SELECT 'Product A' AS product, 100.0 AS sales, 20.0 AS profit "
        "UNION ALL SELECT 'Product B', 90.0, 15.0",
        ctx,
    )
    output = create_plotly_chart(
        {
            "data": [
                {"type": "bar", "x": "product", "y": "sales"},
                {"type": "bar", "x": "product", "y": "profit"},
            ],
            "layout": {"title": "Sales and profit", "xaxis": {"tickangle": -45}},
        },
        ctx,
        result_id=stored["result_id"],
    )
    assert "error" not in output
    layout = load_chart(ctx.conversation_id, output["chart_id"])["spec"]["layout"]
    assert layout["showlegend"] is True
    assert layout["legend"]["orientation"] == "h"
    assert layout["legend"]["y"] > 1
    assert layout["margin"]["t"] >= 86
    assert layout["margin"].get("b", 50) <= 50
