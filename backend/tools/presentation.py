"""Presentation tools. They build Plotly/table/KPI artifacts from stored results."""
from __future__ import annotations

import json
from typing import Any

import pandas as pd
import plotly.graph_objects as go

from ..chart_store import save_chart
from ..database import QueryError, execute_readonly_sql
from ..result_store import get_store
from . import ToolContext

CHART_TYPES = {"bar", "line", "pie", "scatter", "histogram", "choropleth"}
AGGREGATIONS = {"sum", "mean", "count", "min", "max"}

STATE_ABBR = {
    "Alabama": "AL", "Alaska": "AK", "Arizona": "AZ", "Arkansas": "AR",
    "California": "CA", "Colorado": "CO", "Connecticut": "CT", "Delaware": "DE",
    "District of Columbia": "DC", "Florida": "FL", "Georgia": "GA", "Hawaii": "HI",
    "Idaho": "ID", "Illinois": "IL", "Indiana": "IN", "Iowa": "IA",
    "Kansas": "KS", "Kentucky": "KY", "Louisiana": "LA", "Maine": "ME",
    "Maryland": "MD", "Massachusetts": "MA", "Michigan": "MI", "Minnesota": "MN",
    "Mississippi": "MS", "Missouri": "MO", "Montana": "MT", "Nebraska": "NE",
    "Nevada": "NV", "New Hampshire": "NH", "New Jersey": "NJ", "New Mexico": "NM",
    "New York": "NY", "North Carolina": "NC", "North Dakota": "ND", "Ohio": "OH",
    "Oklahoma": "OK", "Oregon": "OR", "Pennsylvania": "PA", "Rhode Island": "RI",
    "South Carolina": "SC", "South Dakota": "SD", "Tennessee": "TN", "Texas": "TX",
    "Utah": "UT", "Vermont": "VT", "Virginia": "VA", "Washington": "WA",
    "West Virginia": "WV", "Wisconsin": "WI", "Wyoming": "WY",
}


def _load(ctx: ToolContext, result_id: str) -> tuple[pd.DataFrame | None, dict | None]:
    try:
        return get_store(ctx.conversation_id).get(result_id), None
    except KeyError as exc:
        return None, {"error": str(exc)}


def _aggregate(frame: pd.DataFrame, x: str, y: str, aggregation: str) -> pd.DataFrame:
    tmp = frame[[x, y]].copy()
    tmp[y] = pd.to_numeric(tmp[y], errors="coerce")
    grouped = tmp.groupby(x, dropna=False)[y].agg(aggregation).reset_index()
    try:
        grouped = grouped.sort_values(x)
    except (TypeError, ValueError):
        pass
    return grouped


def _visible_traces(data: list) -> list[dict]:
    return [
        trace
        for trace in data
        if isinstance(trace, dict) and trace.get("showlegend") is not False
    ]


def _legend_needed(data: list) -> bool:
    """Only multi-series (or multi-slice pie) charts need a legend."""
    visible = _visible_traces(data)
    if len(visible) > 1:
        return True
    if len(visible) == 1 and visible[0].get("type") == "pie":
        labels = visible[0].get("labels")
        return not isinstance(labels, list) or len(labels) > 1
    return False


def _legend_side(data: list[dict]) -> str:
    """Use the right side for pies or crowded legends, otherwise above."""
    if any(trace.get("type") == "pie" for trace in data):
        return "right"
    total_chars = sum(len(str(trace.get("name") or "")) + 4 for trace in data)
    return "right" if len(data) > 4 or total_chars > 72 else "above"


def _longest_legend_label(data: list[dict]) -> int:
    longest = 0
    for trace in data:
        if trace.get("type") == "pie" and isinstance(trace.get("labels"), list):
            names = [str(label) for label in trace["labels"]]
        else:
            names = [str(trace.get("name") or "")]
        for name in names:
            longest = max(longest, len(name))
    return longest


def _pin_chart_title(layout: dict) -> None:
    """Place the title at the top edge so an above-plot legend cannot touch it."""
    title = layout.get("title")
    if isinstance(title, str):
        title = {"text": title}
    elif isinstance(title, dict):
        title = dict(title)
    else:
        return
    title.setdefault("x", 0.5)
    title.setdefault("xanchor", "center")
    title["y"] = 0.98
    title["yref"] = "container"
    title["yanchor"] = "top"
    layout["title"] = title


def _apply_legend(data: list, layout: dict) -> None:
    """Place needed legends above or beside the plot, never below rotated labels."""
    if not _legend_needed(data):
        # Single-color/single-series charts have nothing to disambiguate.
        layout["showlegend"] = False
        layout.pop("legend", None)
        return

    visible = _visible_traces(data)
    side = _legend_side(visible)
    existing_legend = layout.get("legend")
    legend = dict(existing_legend) if isinstance(existing_legend, dict) else {}
    existing_font = legend.get("font")
    font = dict(existing_font) if isinstance(existing_font, dict) else {}
    font.setdefault("size", 11)
    legend.update(
        {
            "bgcolor": "rgba(0,0,0,0)",
            "borderwidth": 0,
            "font": font,
        }
    )
    layout["showlegend"] = True
    existing_margin = layout.get("margin")
    margin = dict(existing_margin) if isinstance(existing_margin, dict) else {}

    if side == "right":
        longest = _longest_legend_label(visible)
        required_right = max(110, min(210, 54 + longest * 6))
        legend.update(
            {
                "orientation": "v",
                "x": 1.02,
                "xanchor": "left",
                "y": 0.5,
                "yanchor": "middle",
            }
        )
        current_right = margin.get("r")
        numeric_right = (
            float(current_right)
            if isinstance(current_right, (int, float))
            else 0.0
        )
        margin["r"] = max(numeric_right, float(required_right))
        if float(margin["r"]).is_integer():
            margin["r"] = int(margin["r"])
    else:
        legend.update(
            {
                "orientation": "h",
                "x": 0.5,
                "xanchor": "center",
                "y": 1.02,
                "yanchor": "bottom",
            }
        )
        current_top = margin.get("t")
        numeric_top = (
            float(current_top) if isinstance(current_top, (int, float)) else 0.0
        )
        margin["t"] = max(numeric_top, 86.0)
        if float(margin["t"]).is_integer():
            margin["t"] = int(margin["t"])
        _pin_chart_title(layout)
    layout["legend"] = legend
    layout["margin"] = margin


BRAND_PRIMARY = "#2a251d"
BRAND_SECONDARY = "#c7912a"
BRAND_COLORWAY = [
    BRAND_PRIMARY,
    BRAND_SECONDARY,
    "#a2523b",
    "#5b6b73",
    "#7e7a45",
    "#b49b74",
]
BRAND_SEQUENTIAL = [
    [0.0, "#f5f0e4"],
    [0.25, "#e9d6a6"],
    [0.5, "#d9b866"],
    [0.75, "#bc8a2c"],
    [1.0, "#6f4c12"],
]


def _finalize_spec(
    figure: go.Figure,
    title: str,
    extra_layout: dict | None = None,
) -> dict:
    layout = {
        "title": title,
        "template": "plotly_white",
        "height": 340,
        "margin": {"l": 50, "r": 20, "t": 50, "b": 50},
        "autosize": True,
        "showlegend": False,
        "colorway": BRAND_COLORWAY,
    }
    layout.update(extra_layout or {})
    figure.update_layout(**layout)
    spec = json.loads(figure.to_json())
    spec.get("layout", {}).pop("template", None)
    spec["layout"]["autosize"] = True
    _apply_legend(spec.get("data", []), spec["layout"])
    spec["layout"].setdefault("paper_bgcolor", "rgba(0,0,0,0)")
    spec["layout"].setdefault("plot_bgcolor", "rgba(0,0,0,0)")
    return spec


def build_chart_spec(
    frame: pd.DataFrame,
    chart_type: str,
    x: str,
    y: str | None,
    title: str,
    aggregation: str = "sum",
) -> dict:
    """Create a compact Plotly JSON spec (also used by the dashboard)."""
    chart_type = chart_type if chart_type in CHART_TYPES else "bar"
    aggregation = aggregation if aggregation in AGGREGATIONS else "sum"

    if chart_type == "choropleth":
        if x not in frame or not y or y not in frame:
            raise ValueError(f"Columns '{x}' and '{y}' must exist in the result.")
        names = frame[x].astype(str).tolist()
        trace = go.Choropleth(
            locations=[STATE_ABBR.get(name, name) for name in names],
            z=pd.to_numeric(frame[y], errors="coerce").tolist(),
            text=names,
            locationmode="USA-states",
            colorscale=BRAND_SEQUENTIAL,
            marker_line_color="rgba(29,26,21,0.22)",
            marker_line_width=0.7,
            colorbar={"title": y},
        )
        return _finalize_spec(
            go.Figure(data=[trace]),
            title,
            extra_layout={
                "geo": {
                    "scope": "usa",
                    "bgcolor": "rgba(0,0,0,0)",
                    "showframe": False,
                    "showcoastlines": False,
                    "showland": True,
                    "landcolor": "#efe9dc",
                    "lakecolor": "rgba(0,0,0,0)",
                    "oceancolor": "rgba(0,0,0,0)",
                },
                "margin": {"l": 10, "r": 10, "t": 30, "b": 10},
            },
        )

    if chart_type == "histogram":
        values = pd.to_numeric(frame[x], errors="coerce").dropna() if x in frame else pd.Series(dtype=float)
        trace = go.Histogram(x=values, nbinsx=30, marker_color=BRAND_PRIMARY)
    elif chart_type == "scatter":
        xs = pd.to_numeric(frame[x], errors="coerce") if x in frame else pd.Series(dtype=float)
        ys = pd.to_numeric(frame[y], errors="coerce") if y and y in frame else pd.Series(dtype=float)
        trace = go.Scatter(x=xs, y=ys, mode="markers", marker={"color": BRAND_PRIMARY, "size": 7})
    else:
        if x not in frame or not y or y not in frame:
            raise ValueError(f"Columns '{x}' and '{y}' must exist in the result.")
        grouped = _aggregate(frame, x, y, aggregation)
        labels = grouped[x].astype(str).tolist()
        values = grouped[y].tolist()
        if chart_type == "line":
            trace = go.Scatter(x=labels, y=values, mode="lines+markers", line={"color": BRAND_PRIMARY})
        elif chart_type == "pie":
            trace = go.Pie(labels=labels, values=values, hole=0.35)
        else:
            trace = go.Bar(x=labels, y=values, marker_color=BRAND_PRIMARY)

    return _finalize_spec(go.Figure(data=[trace]), title)


def build_grouped_bar_spec(
    frame: pd.DataFrame,
    x: str,
    columns: list[str],
    title: str,
    colors: list[str] | None = None,
) -> dict:
    """Plot several numeric columns side by side as grouped bars."""
    if x not in frame:
        raise ValueError(f"Column '{x}' must exist in the result.")
    palette = colors or [BRAND_PRIMARY, BRAND_SECONDARY]
    traces = []
    for index, column in enumerate(columns):
        if column not in frame:
            raise ValueError(f"Column '{column}' must exist in the result.")
        traces.append(
            go.Bar(
                x=frame[x].astype(str).tolist(),
                y=pd.to_numeric(frame[column], errors="coerce").tolist(),
                name=column.replace("_", " ").title(),
                marker_color=palette[index % len(palette)],
            )
        )
    return _finalize_spec(
        go.Figure(data=traces),
        title,
        extra_layout={"barmode": "group"},
    )


def build_multi_line_spec(
    frame: pd.DataFrame,
    x: str,
    columns: list[str],
    title: str,
    secondary: list[str] | None = None,
    x_title: str | None = None,
) -> dict:
    """Plot several numeric columns as lines sharing the same x axis.

    Columns named in ``secondary`` go on a right-hand y-axis so a small series
    (e.g. profit next to sales) stays readable.
    """
    if x not in frame:
        raise ValueError(f"Column '{x}' must exist in the result.")
    secondary_columns = [column for column in (secondary or []) if column in columns]
    traces = []
    for column in columns:
        if column not in frame:
            raise ValueError(f"Column '{column}' must exist in the result.")
        trace_options: dict = {
            "x": frame[x].astype(str).tolist(),
            "y": pd.to_numeric(frame[column], errors="coerce").tolist(),
            "mode": "lines+markers",
            "name": column.replace("_", " ").title(),
        }
        if column in secondary_columns:
            trace_options["yaxis"] = "y2"
        traces.append(go.Scatter(**trace_options))

    extra_layout: dict = {
        "margin": (
            {"l": 60, "r": 60, "t": 30, "b": 60}
            if secondary_columns
            else {"l": 50, "r": 20, "t": 30, "b": 40}
        )
    }
    xaxis: dict = {}
    if x_title:
        xaxis["title"] = {"text": x_title}
    if len(frame) > 12:
        # Long month/date labels overlap when left horizontal.
        xaxis["tickangle"] = -45
    if xaxis:
        extra_layout["xaxis"] = xaxis
    if secondary_columns:
        extra_layout["yaxis"] = {
            "title": {"text": columns[0].replace("_", " ").title()},
            "zeroline": False,
        }
        extra_layout["yaxis2"] = {
            "overlaying": "y",
            "side": "right",
            "showgrid": False,
            # Without this the right axis draws a stray horizontal zero line
            # across the plot.
            "zeroline": False,
            "title": {"text": secondary_columns[0].replace("_", " ").title()},
        }
    return _finalize_spec(go.Figure(data=traces), title, extra_layout=extra_layout)


_DATA_KEYS = ("x", "y", "z", "customdata", "text", "labels", "values", "parents", "ids")


def _normalize_trace_type(trace: dict) -> dict:
    """Map Plotly.js shorthand trace types to Python trace types."""
    normalized = dict(trace)
    kind = normalized.get("type")
    if kind == "line":
        normalized["type"] = "scatter"
        normalized.setdefault("mode", "lines")
    elif kind == "area":
        normalized["type"] = "scatter"
        normalized.setdefault("mode", "lines")
        normalized.setdefault("fill", "tozeroy")
    elif kind == "column":
        normalized["type"] = "bar"
    return normalized


def _match_column(sample: Any, frame: pd.DataFrame) -> str | None:
    """Find which column contains a value copied from the result preview."""
    target = str(sample)
    for column in frame.columns:
        values = [str(value) for value in frame[column].dropna().head(20).tolist()]
        if target in values:
            return column
    return None


def _hydrate_trace(trace: dict, frame: pd.DataFrame) -> dict:
    """Replace column references in a trace with values from a stored result."""
    hydrated = dict(trace)
    aggregation = hydrated.pop("aggregation", None)
    x_column = hydrated.pop("x_column", None)
    y_column = hydrated.pop("y_column", None)
    if x_column:
        hydrated["x"] = x_column
    if y_column:
        hydrated["y"] = y_column

    # A small model often copies the 5-row preview into literal arrays. When a
    # value matches a stored column, replace the truncated array with all rows.
    for key in ("x", "y", "labels", "values"):
        value = hydrated.get(key)
        if isinstance(value, list) and value:
            column = _match_column(value[0], frame)
            if column:
                hydrated[key] = [_plain(item) for item in frame[column].tolist()]

    references: dict[str, str] = {}
    for key in _DATA_KEYS:
        value = hydrated.get(key)
        if isinstance(value, str) and value in frame.columns:
            references[key] = value
            hydrated[key] = [_plain(item) for item in frame[value].tolist()]

    if aggregation and "x" in references and "y" in references:
        if aggregation not in AGGREGATIONS:
            raise ValueError(f"Unknown aggregation '{aggregation}'.")
        x_col, y_col = references["x"], references["y"]
        tmp = frame[[x_col, y_col]].copy()
        tmp[y_col] = pd.to_numeric(tmp[y_col], errors="coerce")
        grouped = tmp.groupby(x_col, dropna=False)[y_col].agg(aggregation).reset_index()
        try:
            grouped = grouped.sort_values(x_col)
        except (TypeError, ValueError):
            pass
        hydrated["x"] = [_plain(v) for v in grouped[x_col].tolist()]
        hydrated["y"] = [_plain(v) for v in grouped[y_col].tolist()]
    return hydrated


def measure_kind(name: str) -> str | None:
    """Classify a measure as a percentage-like rate or a plain amount."""
    lower = name.lower()
    if any(
        marker in lower
        for marker in ("margin", "rate", "percent", "pct", "discount", "ratio", "share")
    ):
        return "rate"
    if any(
        marker in lower
        for marker in (
            "sales",
            "profit",
            "revenue",
            "cost",
            "amount",
            "price",
            "value",
            "quantity",
            "qty",
            "count",
            "total",
        )
    ):
        return "amount"
    return None


def mixed_measure_columns(columns: list[str]) -> tuple[list[str], list[str]] | None:
    """Return (amount columns, rate columns) when a result needs two charts."""
    unique: list[str] = []
    for column in columns:
        if column and column not in unique:
            unique.append(column)
    rates = [column for column in unique if measure_kind(column) == "rate"]
    amounts = [column for column in unique if measure_kind(column) == "amount"]
    if not rates or not amounts:
        return None
    return amounts, rates


def _mixed_unit_error(columns: list[str]) -> str | None:
    """Reject one chart that mixes currency and percentage measures."""
    mixed = mixed_measure_columns(columns)
    if mixed is None:
        return None
    amounts, rates = mixed
    rate_text = ", ".join(rates)
    amount_text = ", ".join(amounts)
    return (
        f"This chart mixes units: amounts ({amount_text}) and percentages "
        f"({rate_text}). Do not put them on one chart. You may create up to TWO "
        f"charts: one for the amount measures ({amount_text}) and a second for "
        f"the percentage measures ({rate_text}). Give each chart its own title "
        "and use the same result_id. Do not put percentages on a currency axis."
    )


def _humanize_column(name: str) -> str:
    return name.replace("_", " ").strip().title()


def _numeric_extent(values: Any) -> float | None:
    if not isinstance(values, list):
        return None
    numbers = [
        abs(float(value))
        for value in values
        if isinstance(value, (int, float)) and not isinstance(value, bool)
    ]
    if not numbers:
        return None
    return max(numbers)


def _apply_secondary_axis(data: list, layout: dict) -> None:
    """Put wildly different scales on a secondary y-axis instead of flattening."""
    if "yaxis2" in layout:
        return
    if any(isinstance(trace, dict) and trace.get("yaxis") for trace in data):
        return
    extents: list[float] = []
    for trace in data:
        if not isinstance(trace, dict) or trace.get("type") not in {"bar", "scatter"}:
            return
        extent = _numeric_extent(trace.get("y"))
        if extent is None:
            return
        extents.append(extent)
    if len(extents) < 2 or extents[0] <= 0:
        return
    primary = extents[0]
    secondary = [
        index
        for index in range(1, len(extents))
        if extents[index] > 0 and max(primary / extents[index], extents[index] / primary) >= 1000
    ]
    if not secondary:
        return
    for index in secondary:
        data[index]["yaxis"] = "y2"
    layout["showlegend"] = True
    layout["yaxis2"] = {
        "overlaying": "y",
        "side": "right",
        "showgrid": False,
        "zeroline": False,
        "title": {"text": data[secondary[0]].get("name", "Secondary")},
    }


def create_plotly_chart(
    spec: dict | None,
    ctx: ToolContext,
    result_id: str | None = None,
    title: str = "Custom chart",
) -> dict:
    """Save a Plotly JSON spec as a chart file, optionally filling data from a result."""
    if not isinstance(spec, dict):
        return {"error": "A Plotly spec object is required."}
    # Some small models nest these inside 'spec'; accept either placement.
    if not result_id and isinstance(spec.get("result_id"), str):
        result_id = spec["result_id"]
    if title == "Custom chart" and isinstance(spec.get("title"), str):
        title = spec["title"]
    if len(json.dumps(spec, default=str)) > 50000:
        return {"error": "The Plotly spec is too large. Keep it under 50000 characters."}

    data = spec.get("data")
    layout = spec.get("layout")
    if not isinstance(data, list) or not isinstance(layout, dict):
        return {
            "error": (
                "The spec needs a 'data' array of traces and a 'layout' object. "
                "Example: {\"data\": [{\"type\": \"bar\", \"x\": \"category\", "
                "\"y\": \"total_sales\"}], \"layout\": {\"title\": \"Sales by category\"}} "
                "with result_id passed as a top-level tool argument."
            )
        }
    if not data:
        return {
            "error": (
                "The chart has no traces. Put at least one trace in 'data' using "
                "column names, e.g. {\"data\": [{\"type\": \"bar\", \"x\": "
                "\"category\", \"y\": \"total_sales\"}], \"layout\": {}} with "
                "result_id as a top-level argument."
            )
        }

    # Models sometimes wrap traces in a "trace" key; flatten those first.
    expanded: list = []
    for item in data:
        if isinstance(item, dict) and isinstance(item.get("trace"), list):
            expanded.extend(sub for sub in item["trace"] if isinstance(sub, dict))
        elif isinstance(item, dict) and isinstance(item.get("data"), list):
            # A model may nest a trace's data array inside the trace object.
            inner = [sub for sub in item["data"] if isinstance(sub, dict)]
            if inner:
                base = {key: value for key, value in item.items() if key != "data"}
                for sub in inner:
                    expanded.append({**base, **sub})
            else:
                expanded.append(item)
        else:
            expanded.append(item)
    if not any(isinstance(trace, dict) for trace in expanded):
        return {
            "error": (
                "Every trace must be an object with a Plotly type and data keys, "
                "e.g. {\"type\": \"bar\", \"x\": \"category\", \"y\": \"total_sales\"}."
            )
        }
    data = [_normalize_trace_type(t) if isinstance(t, dict) else t for t in expanded]

    # Remember which columns each trace referenced (hydration replaces the
    # column names with arrays) so charts get meaningful trace names/titles.
    sources: list[tuple[str | None, str | None]] = []
    for trace in data:
        x_source = y_source = None
        if isinstance(trace, dict):
            x_value = trace.get("x_column") if isinstance(trace.get("x_column"), str) else trace.get("x")
            y_value = trace.get("y_column") if isinstance(trace.get("y_column"), str) else trace.get("y")
            if isinstance(x_value, str):
                x_source = x_value
            if isinstance(y_value, str):
                y_source = y_value
        sources.append((x_source, y_source))

    measure_columns = [y_source for _, y_source in sources if y_source]
    measure_columns.extend(
        str(trace.get("name"))
        for trace in data
        if isinstance(trace, dict) and trace.get("name")
    )
    mixed_error = _mixed_unit_error(measure_columns)
    if mixed_error:
        return {"error": mixed_error}
    measure_kinds = sorted(
        {
            kind
            for column in measure_columns
            for kind in [measure_kind(column)]
            if kind
        }
    )

    frame = None
    if result_id:
        try:
            frame = get_store(ctx.conversation_id).get(result_id)
        except KeyError as exc:
            return {"error": str(exc)}
    if frame is not None:
        try:
            data = [
                _hydrate_trace(trace, frame) if isinstance(trace, dict) else trace
                for trace in data
            ]
        except ValueError as exc:
            return {"error": str(exc)}
    elif any(
        isinstance(trace, dict) and isinstance(trace.get(key), str)
        for trace in data
        for key in _DATA_KEYS
    ):
        return {
            "error": (
                "Column names in trace data need a result_id from execute_sql. "
                "Pass result_id as a tool argument, not inside spec."
            )
        }

    # Hydration can turn several one-row preview traces into the same full
    # series; keep only distinct traces.
    seen: set[str] = set()
    deduped: list = []
    deduped_sources: list[tuple[str | None, str | None]] = []
    for index, trace in enumerate(data):
        key = json.dumps(
            {name: trace.get(name) for name in ("type", "x", "y", "mode", "name")},
            default=str,
        ) if isinstance(trace, dict) else json.dumps(trace, default=str)
        if key not in seen:
            seen.add(key)
            deduped.append(trace)
            deduped_sources.append(sources[index] if index < len(sources) else (None, None))
    data = deduped

    for index, trace in enumerate(data):
        if isinstance(trace, dict):
            x_source, y_source = deduped_sources[index]
            if y_source and not trace.get("name"):
                trace["name"] = _humanize_column(y_source)
            elif len(data) > 1 and not trace.get("name"):
                trace["name"] = f"Series {index + 1}"

    clean_layout = dict(layout)
    clean_layout.pop("template", None)
    clean_layout.setdefault("colorway", BRAND_COLORWAY)
    if title == "Custom chart":
        raw_title = clean_layout.get("title")
        extracted = (
            raw_title
            if isinstance(raw_title, str)
            else raw_title.get("text")
            if isinstance(raw_title, dict)
            else None
        )
        if isinstance(extracted, str) and extracted.strip() and extracted != "Custom chart":
            title = extracted
        else:
            first_x, first_y = deduped_sources[0] if deduped_sources else (None, None)
            if first_x and first_y:
                title = f"{_humanize_column(first_y)} by {_humanize_column(first_x)}"
            elif first_y:
                title = _humanize_column(first_y)
            else:
                title = "Chart"
            clean_layout["title"] = {"text": title}
    if len(data) > 1:
        clean_layout.setdefault("showlegend", True)
    _apply_secondary_axis(data, clean_layout)
    try:
        figure = go.Figure(data=data, layout=clean_layout)
        figure.update_layout(template="plotly_white")
        normalized = json.loads(figure.to_json())
    except Exception as exc:  # noqa: BLE001 - invalid specs become tool errors
        lines = [line.strip() for line in str(exc).splitlines() if line.strip()]
        detail = (lines[0] if lines else type(exc).__name__)[:300]
        return {
            "error": (
                f"Invalid Plotly spec: {detail}. Use supported trace types "
                "(bar, scatter, pie, histogram). For a line chart use "
                "'scatter' with mode='lines'."
            )
        }

    normalized.setdefault("layout", {}).pop("template", None)
    _apply_legend(data, normalized["layout"])
    normalized["layout"].setdefault("paper_bgcolor", "rgba(0,0,0,0)")
    normalized["layout"].setdefault("plot_bgcolor", "rgba(0,0,0,0)")
    chart_id = save_chart(ctx.conversation_id, title, normalized)
    return {
        "status": "ok",
        "chart_id": chart_id,
        "result_id": result_id if frame is not None else None,
        "measure_kinds": measure_kinds,
        "message": (
            f"Created a custom Plotly chart titled '{title}' with {len(data)} trace(s)."
            + (f" Data was filled from result_id {result_id}." if frame is not None else "")
        ),
        "artifact": {
            "type": "chart",
            "title": title,
            "chart_id": chart_id,
            "spec": normalized,
        },
    }


def create_table(
    result_id: str | None = None,
    *,
    ctx: ToolContext,
    sql: str | None = None,
    title: str = "Results",
    max_rows: int = 100,
) -> dict:
    """Render rows as a real HTML table in chat, from a result_id or a query."""
    if sql and isinstance(sql, str) and sql.strip():
        try:
            result = execute_readonly_sql(sql)
        except QueryError as exc:
            return {"error": str(exc)}
        if not result.columns:
            return {"error": "The query returned no columns to display."}
        result_id = get_store(ctx.conversation_id).put(result)
        frame = pd.DataFrame(result.rows, columns=result.columns)
    elif result_id:
        frame, error = _load(ctx, str(result_id))
        if error:
            return error
        assert frame is not None
    else:
        return {"error": "Provide either result_id or sql to create a table."}

    limit = max(1, min(int(max_rows or 100), 1000))
    head = frame.head(limit)
    rows = head.astype(object).where(pd.notna(head), None)
    artifact = {
        "type": "table",
        "title": title,
        "columns": [str(c) for c in frame.columns],
        "rows": [[_plain(v) for v in row] for row in rows.itertuples(index=False, name=None)],
        "total_rows": int(len(frame)),
    }
    return {
        "status": "ok",
        "result_id": result_id,
        "message": (
            f"Rendered {min(limit, len(frame))} of {len(frame)} rows as a table "
            f"in the chat (result_id {result_id}). Do not repeat these rows in text."
        ),
        "artifact": artifact,
    }


def create_kpi(
    result_id: str,
    value_column: str,
    ctx: ToolContext,
    label: str = "Metric",
    aggregation: str = "sum",
    format: str = "number",
) -> dict:
    """Display one key metric computed from a stored query result."""
    frame, error = _load(ctx, result_id)
    if error:
        return error
    assert frame is not None
    if value_column not in frame.columns:
        available = ", ".join(str(column) for column in frame.columns)
        return {
            "error": (
                f"Column '{value_column}' is not in the stored result. "
                f"Use one of these EXACT column names: {available}."
            )
        }
    values = pd.to_numeric(frame[value_column], errors="coerce").dropna()
    if values.empty:
        return {"error": f"Column '{value_column}' has no numeric values."}
    aggregation = aggregation if aggregation in AGGREGATIONS else "sum"
    value = float(getattr(values, aggregation)())
    artifact = {
        "type": "kpi",
        "label": label or value_column,
        "value": round(value, 4),
        "format": format if format in {"number", "currency", "percent", "decimal"} else "number",
    }
    return {
        "status": "ok",
        "message": f"Created KPI '{label}' with value {round(value, 2)}.",
        "artifact": artifact,
    }


def _plain(value: Any) -> Any:
    if value is None:
        return None
    if hasattr(value, "item"):
        value = value.item()
    if isinstance(value, bytes):
        return value.decode("utf-8", errors="replace")
    return value
