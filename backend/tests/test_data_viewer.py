"""Tests for the SQLite data-viewer helpers."""
from __future__ import annotations

import pytest

from backend.database import (
    QueryError,
    fetch_table_page,
    initialize_database,
    list_database_tables,
)


@pytest.fixture(autouse=True, scope="module")
def database() -> None:
    initialize_database()


def test_list_database_tables_reports_columns_and_counts() -> None:
    tables = {table["name"]: table for table in list_database_tables()}
    assert {"customers", "products", "orders", "order_items"} <= set(tables)
    assert tables["order_items"]["row_count"] == 9994
    assert "sales" in tables["order_items"]["columns"]


def test_table_page_paginates_and_clamps() -> None:
    first = fetch_table_page("orders", page=1, page_size=10)
    assert first["page"] == 1
    assert first["page_size"] == 10
    assert first["total_rows"] == 5009
    assert first["page_count"] == 501
    assert first["columns"][0] == "order_id"
    assert len(first["rows"]) == 10

    second = fetch_table_page("orders", page=2, page_size=10)
    assert second["page"] == 2
    assert second["rows"] != first["rows"]

    clamped = fetch_table_page("orders", page=99999, page_size=10)
    assert clamped["page"] == 501
    assert len(clamped["rows"]) == 5009 - 500 * 10

    assert fetch_table_page("orders", page=0, page_size=0)["page_size"] == 1
    assert fetch_table_page("orders", page=1, page_size=5000)["page_size"] == 200


def test_table_page_sorting() -> None:
    asc = fetch_table_page("order_items", page=1, page_size=10, sort="sales", order="asc")
    desc = fetch_table_page("order_items", page=1, page_size=10, sort="sales", order="desc")
    sales_index = asc["columns"].index("sales")
    asc_values = [row[sales_index] for row in asc["rows"]]
    desc_values = [row[sales_index] for row in desc["rows"]]
    assert asc_values == sorted(asc_values)
    assert desc_values == sorted(desc_values, reverse=True)
    assert asc["sort"] == "sales"
    assert asc["order"] == "asc"
    assert desc["order"] == "desc"
    assert asc["page"] == 1

    by_state = fetch_table_page("orders", page=1, page_size=10, sort="state", order="asc")
    state_index = by_state["columns"].index("state")
    states = [row[state_index] for row in by_state["rows"]]
    assert states == sorted(states)


def test_table_page_rejects_unknown_table_or_column() -> None:
    with pytest.raises(QueryError, match="Unknown table"):
        fetch_table_page("not_a_table")
    with pytest.raises(QueryError, match="Unknown column"):
        fetch_table_page("orders", sort="not_a_column")
