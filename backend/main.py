"""FastAPI application: dashboard data, conversations and SSE chat."""
from __future__ import annotations

import hashlib
import json
import re
from contextlib import asynccontextmanager
from typing import Any

import pandas as pd
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from .agent import (
    CONVERSATIONS,
    create_conversation,
    delete_all_conversations,
    delete_conversation,
    get_conversation,
    list_conversations,
    run_agent,
)
from .chart_store import load_chart, save_chart
from .database import (
    QueryError,
    execute_readonly_sql,
    fetch_table_page,
    initialize_database,
    list_database_tables,
)
from .demo import demo_scenario_summaries, sync_demo_conversations
from .result_store import get_store
from .tools.presentation import (
    build_chart_spec,
    build_grouped_bar_spec,
    build_multi_line_spec,
)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    initialize_database()
    yield


app = FastAPI(title="Superstore API", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173", "*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


class ChatRequest(BaseModel):
    message: str
    conversation_id: str | None = None


class ConversationRequest(BaseModel):
    title: str = "New conversation"


@app.get("/api/health")
def health() -> dict[str, Any]:
    return {"status": "ok", "conversations": len(CONVERSATIONS)}


@app.get("/health")
def health_alias() -> dict[str, Any]:
    return health()


_MONTH_NAMES = (
    "January", "February", "March", "April", "May", "June",
    "July", "August", "September", "October", "November", "December",
)

_FILTER_OPTIONS: dict[str, Any] | None = None

# Every dashboard query starts from the same joined rows so a filter can touch
# orders (year, month, region), customers (segment) or products (category).
_ORDER_BASE = (
    " FROM order_items oi"
    " JOIN orders o ON o.order_id = oi.order_id"
    " JOIN products p ON p.product_id = oi.product_id"
    " JOIN customers c ON c.customer_id = o.customer_id"
)


def _filter_options() -> dict[str, Any]:
    """Distinct values available for the report filters (the database is static)."""
    global _FILTER_OPTIONS
    if _FILTER_OPTIONS is not None:
        return _FILTER_OPTIONS
    _FILTER_OPTIONS = {
        "years": [
            row["year"]
            for row in execute_readonly_sql(
                "SELECT DISTINCT substr(order_date, 1, 4) AS year FROM orders ORDER BY year"
            ).rows
        ],
        "months": [
            {"value": f"{month:02d}", "label": _MONTH_NAMES[month - 1]}
            for month in range(1, 13)
        ],
        "regions": [
            row["region"]
            for row in execute_readonly_sql(
                "SELECT DISTINCT region FROM orders ORDER BY region"
            ).rows
        ],
        "segments": [
            row["segment"]
            for row in execute_readonly_sql(
                "SELECT DISTINCT segment FROM customers ORDER BY segment"
            ).rows
        ],
        "categories": [
            row["category"]
            for row in execute_readonly_sql(
                "SELECT DISTINCT category FROM products ORDER BY category"
            ).rows
        ],
    }
    return _FILTER_OPTIONS


def _normalize_filters(
    year: str | None,
    month: str | None,
    region: str | None,
    segment: str | None,
    category: str | None,
) -> dict[str, str]:
    """Keep only valid, non-empty filters so they can be bound as SQL params."""
    options = _filter_options()
    allowed = {
        "year": {str(value) for value in options["years"]},
        "month": {str(item["value"]) for item in options["months"]},
        "region": {str(value) for value in options["regions"]},
        "segment": {str(value) for value in options["segments"]},
        "category": {str(value) for value in options["categories"]},
    }
    raw = {
        "year": year,
        "month": month,
        "region": region,
        "segment": segment,
        "category": category,
    }
    filters: dict[str, str] = {}
    for key, value in raw.items():
        if value is None or not str(value).strip():
            continue
        cleaned = str(value).strip()
        if cleaned not in allowed[key]:
            raise HTTPException(status_code=400, detail=f"Unknown {key} filter: {cleaned}")
        filters[key] = cleaned
    return filters


def _filter_clause(filters: dict[str, str]) -> tuple[str, list[Any]]:
    """WHERE clause plus bound params for the active report filters."""
    clauses: list[str] = []
    params: list[Any] = []
    if "year" in filters:
        clauses.append("substr(o.order_date, 1, 4) = ?")
        params.append(filters["year"])
    if "month" in filters:
        clauses.append("substr(o.order_date, 6, 2) = ?")
        params.append(filters["month"])
    if "region" in filters:
        clauses.append("o.region = ?")
        params.append(filters["region"])
    if "segment" in filters:
        clauses.append("c.segment = ?")
        params.append(filters["segment"])
    if "category" in filters:
        clauses.append("p.category = ?")
        params.append(filters["category"])
    where = f" WHERE {' AND '.join(clauses)}" if clauses else ""
    return where, params


def _filter_key(filters: dict[str, str]) -> str:
    if not filters:
        return ""
    raw = "-".join(f"{key}-{value}" for key, value in sorted(filters.items()))
    return re.sub(r"[^a-z0-9]+", "-", raw.lower()).strip("-")


def _save_dashboard_chart(title: str, spec: dict, filters: dict[str, str]) -> dict:
    slug = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")
    filter_key = _filter_key(filters)
    if filter_key:
        # Chart ids are capped at 64 chars by the store, so a long filter key
        # cannot be appended verbatim: keep the slug short and tag it with a
        # stable digest of the full filter key.
        digest = hashlib.sha1(filter_key.encode()).hexdigest()[:10]
        chart_id = f"dashboard-{slug[:36]}-{digest}"
    else:
        chart_id = f"dashboard-{slug}"
    save_chart("dashboard", title, spec, chart_id)
    # Include the spec inline so the dashboard is stateless on serverless hosts.
    return {"title": title, "chart_id": chart_id, "spec": spec}


def _chart(
    sql: str,
    chart_type: str,
    x: str,
    y: str,
    title: str,
    filters: dict[str, str],
    params: list[Any],
    aggregation: str = "sum",
) -> dict:
    result = execute_readonly_sql(sql, params)
    frame = pd.DataFrame(result.rows, columns=result.columns)
    return _save_dashboard_chart(
        title, build_chart_spec(frame, chart_type, x, y, title, aggregation), filters
    )


def _chart_multi(
    sql: str,
    x: str,
    columns: list[str],
    title: str,
    filters: dict[str, str],
    params: list[Any],
    secondary: list[str] | None = None,
    x_title: str | None = None,
) -> dict:
    result = execute_readonly_sql(sql, params)
    frame = pd.DataFrame(result.rows, columns=result.columns)
    return _save_dashboard_chart(
        title,
        build_multi_line_spec(
            frame, x, columns, title, secondary=secondary, x_title=x_title
        ),
        filters,
    )


def _chart_grouped(
    sql: str,
    x: str,
    columns: list[str],
    title: str,
    filters: dict[str, str],
    params: list[Any],
) -> dict:
    result = execute_readonly_sql(sql, params)
    frame = pd.DataFrame(result.rows, columns=result.columns)
    return _save_dashboard_chart(
        title, build_grouped_bar_spec(frame, x, columns, title), filters
    )


_DASHBOARD_CHARTS: dict[str, list[dict[str, Any]]] = {}


def _dashboard_charts(filters: dict[str, str] | None = None) -> list[dict[str, Any]]:
    """Build and cache the four dashboard chart specs for one filter combination."""
    filters = filters or {}
    cache_key = _filter_key(filters)
    if cache_key in _DASHBOARD_CHARTS:
        return _DASHBOARD_CHARTS[cache_key]
    where, params = _filter_clause(filters)
    charts = [
        _chart_multi(
            "SELECT substr(o.order_date, 1, 7) AS month, "
            "SUM(oi.sales) AS sales, SUM(oi.profit) AS profit"
            + _ORDER_BASE
            + where
            + " GROUP BY month ORDER BY month",
            "month", ["sales", "profit"], "Sales and profit by month",
            filters, params, secondary=["profit"], x_title="Month",
        ),
        _chart_grouped(
            "SELECT p.category AS category, SUM(oi.sales) AS sales, "
            "SUM(oi.profit) AS profit"
            + _ORDER_BASE
            + where
            + " GROUP BY category ORDER BY sales DESC",
            "category", ["sales", "profit"], "Sales and profit by category",
            filters, params,
        ),
        _chart(
            "SELECT o.state AS state, SUM(oi.sales) AS sales"
            + _ORDER_BASE
            + where
            + " GROUP BY state ORDER BY sales DESC",
            "choropleth", "state", "sales", "Sales by state", filters, params,
        ),
        _chart(
            "SELECT c.segment AS segment, SUM(oi.sales) AS sales"
            + _ORDER_BASE
            + where
            + " GROUP BY segment ORDER BY sales DESC",
            "pie", "segment", "sales", "Sales by segment", filters, params,
        ),
    ]
    _DASHBOARD_CHARTS[cache_key] = charts
    return charts


@app.get("/api/dataset/summary")
def dataset_summary(
    year: str | None = None,
    month: str | None = None,
    region: str | None = None,
    segment: str | None = None,
    category: str | None = None,
) -> dict[str, Any]:
    """Dashboard metrics and charts, computed from the connected database."""
    filters = _normalize_filters(year, month, region, segment, category)
    where, params = _filter_clause(filters)
    totals = execute_readonly_sql(
        "SELECT COALESCE(SUM(oi.sales), 0) AS sales, "
        "COALESCE(SUM(oi.profit), 0) AS profit, "
        "COUNT(DISTINCT o.order_id) AS orders, "
        "COUNT(DISTINCT c.customer_id) AS customers, "
        "COUNT(DISTINCT p.product_id) AS products"
        + _ORDER_BASE
        + where,
        params,
    ).rows[0]
    sales = float(totals["sales"] or 0.0)
    profit = float(totals["profit"] or 0.0)
    total_orders = int(totals["orders"] or 0)
    customers = int(totals["customers"] or 0)
    products = int(totals["products"] or 0)
    avg_order = sales / total_orders if total_orders else 0.0

    kpis = [
        {"label": "Total sales", "value": round(sales, 2), "format": "currency", "hint": "Sum of line-item sales"},
        {"label": "Total profit", "value": round(profit, 2), "format": "currency", "hint": "Sales minus costs and discounts"},
        {"label": "Orders", "value": total_orders, "format": "number", "hint": "Distinct orders"},
        {"label": "Customers", "value": customers, "format": "number", "hint": "Unique customers"},
        {"label": "Avg. order value", "value": round(avg_order, 2), "format": "currency", "hint": "Sales / orders"},
        {"label": "Profit margin", "value": round(profit / sales * 100, 1) if sales else 0, "format": "percent", "hint": "Profit / sales"},
    ]

    years = execute_readonly_sql(
        "SELECT MIN(substr(order_date, 1, 4)) AS first_year, "
        "MAX(substr(order_date, 1, 4)) AS last_year FROM orders"
    ).rows[0]
    return {
        "dataset": f"Sample Superstore ({years['first_year']}-{years['last_year']})",
        "kpis": kpis,
        "charts": _dashboard_charts(filters),
        "tables": [table["name"] for table in list_database_tables()],
        "filters": filters,
        "filter_options": _filter_options(),
    }


@app.get("/api/data/tables")
def data_tables() -> dict[str, Any]:
    """List the SQLite tables for the data viewer."""
    try:
        return {"tables": list_database_tables()}
    except QueryError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.get("/api/data/tables/{table_name}")
def data_table_page(
    table_name: str,
    page: int = 1,
    page_size: int = 10,
    sort: str | None = None,
    order: str = "asc",
) -> dict[str, Any]:
    """One page of a SQLite table, with optional sorting by a column."""
    try:
        return fetch_table_page(
            table_name, page=page, page_size=page_size, sort=sort, order=order
        )
    except QueryError as exc:
        message = str(exc)
        status = 404 if message.startswith("Unknown table") else 400
        raise HTTPException(status_code=status, detail=message) from exc


@app.get("/api/demo/scenarios")
def demo_scenarios() -> list[dict[str, Any]]:
    """The guided example cards (metadata only, no stored walkthrough)."""
    return demo_scenario_summaries()


@app.post("/api/demo/sync")
def demo_sync() -> dict[str, int]:
    """Materialize stored demo scenarios as read-only conversations."""
    return {"synced": sync_demo_conversations()}


@app.post("/api/conversations")
def new_conversation(payload: ConversationRequest) -> dict[str, Any]:
    conversation = create_conversation(payload.title)
    return {"id": conversation.id, "title": conversation.title}


@app.get("/api/conversations")
def conversations() -> list[dict[str, Any]]:
    return list_conversations()


@app.delete("/api/conversations")
def clear_conversations() -> dict[str, Any]:
    return {"deleted": delete_all_conversations()}


@app.get("/api/conversations/{conversation_id}")
def conversation(conversation_id: str) -> dict[str, Any]:
    found = get_conversation(conversation_id)
    if not found:
        raise HTTPException(status_code=404, detail="Conversation not found")
    return {
        "id": found.id,
        "title": found.title,
        "messages": found.ui_messages,
    }


@app.get("/api/conversations/{conversation_id}/results/{result_id}")
def stored_result(conversation_id: str, result_id: str) -> dict[str, Any]:
    """Inspect the full rows persisted for a result id used in a chat."""
    store = get_store(conversation_id)
    try:
        frame = store.get(result_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    metadata = store.metadata(result_id)
    return {
        "result_id": result_id,
        "columns": [str(c) for c in frame.columns],
        "rows": frame.to_dict(orient="records"),
        "row_count": int(len(frame)),
        "created_at": metadata.get("created_at"),
        "file": str(store.location(result_id)),
    }


@app.get("/api/conversations/{conversation_id}/charts/{chart_id}")
def stored_chart(conversation_id: str, chart_id: str) -> dict[str, Any]:
    """Serve the saved Plotly JSON spec for a chart artifact."""
    try:
        return load_chart(conversation_id, chart_id)
    except KeyError as exc:
        # Dashboard charts are deterministic; rebuild them if this serverless
        # instance never wrote the file (e.g. a different instance handled /summary).
        if conversation_id == "dashboard":
            _dashboard_charts()
            try:
                return load_chart(conversation_id, chart_id)
            except KeyError:
                pass
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@app.delete("/api/conversations/{conversation_id}")
def remove_conversation(conversation_id: str) -> dict[str, bool]:
    if not delete_conversation(conversation_id):
        raise HTTPException(status_code=404, detail="Conversation not found")
    return {"deleted": True}


@app.post("/api/chat")
def chat(payload: ChatRequest):
    from fastapi.responses import StreamingResponse

    message = payload.message.strip()
    if not message:
        raise HTTPException(status_code=400, detail="Message cannot be empty")

    conversation = get_conversation(payload.conversation_id) if payload.conversation_id else None
    if conversation is None:
        conversation = create_conversation()
    if conversation.kind == "demo":
        raise HTTPException(
            status_code=400,
            detail="Guided examples are read-only. Start a new conversation to ask a question.",
        )

    def events():
        try:
            for event in run_agent(conversation, message):
                yield f"data: {json.dumps(event, ensure_ascii=False, default=str)}\n\n"
        except QueryError as exc:
            yield f"data: {json.dumps({'type': 'error', 'message': str(exc)})}\n\n"

    return StreamingResponse(
        events(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
