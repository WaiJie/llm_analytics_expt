"""Build the SQLite demo database from the Sample Superstore CSV export."""
from __future__ import annotations

import csv
import io
import sqlite3
import zipfile
from datetime import datetime
from pathlib import Path

CSV_ZIP = Path(__file__).resolve().parent.parent / "data" / "Sample - Superstore.csv.zip"
CSV_NAME = "Sample - Superstore.csv"

SCHEMA = """
CREATE TABLE customers (
    customer_id TEXT PRIMARY KEY,
    customer_name TEXT NOT NULL,
    segment TEXT NOT NULL
);
CREATE TABLE products (
    product_id TEXT PRIMARY KEY,
    product_name TEXT NOT NULL,
    category TEXT NOT NULL,
    sub_category TEXT NOT NULL
);
CREATE TABLE orders (
    order_id TEXT PRIMARY KEY,
    customer_id TEXT NOT NULL REFERENCES customers(customer_id),
    order_date TEXT NOT NULL,
    ship_date TEXT NOT NULL,
    ship_mode TEXT NOT NULL,
    city TEXT NOT NULL,
    state TEXT NOT NULL,
    postal_code TEXT,
    region TEXT NOT NULL,
    country TEXT NOT NULL
);
CREATE TABLE order_items (
    row_id INTEGER PRIMARY KEY,
    order_id TEXT NOT NULL REFERENCES orders(order_id),
    product_id TEXT NOT NULL REFERENCES products(product_id),
    sales REAL NOT NULL,
    quantity INTEGER NOT NULL,
    discount REAL NOT NULL,
    profit REAL NOT NULL
);
CREATE INDEX idx_orders_date ON orders(order_date);
CREATE INDEX idx_orders_customer ON orders(customer_id);
CREATE INDEX idx_items_order ON order_items(order_id);
CREATE INDEX idx_items_product ON order_items(product_id);
"""


def _iso_date(value: str) -> str:
    return datetime.strptime(value.strip(), "%m/%d/%Y").date().isoformat()


def _rows() -> list[dict[str, str]]:
    with zipfile.ZipFile(CSV_ZIP) as archive:
        with archive.open(CSV_NAME) as raw:
            text = io.TextIOWrapper(raw, encoding="cp1252", errors="replace")
            return list(csv.DictReader(text))


def generate(path: Path) -> None:
    """Create a fresh SQLite database at *path* from the zipped Superstore CSV."""
    source = _rows()
    customers: dict[str, tuple] = {}
    products: dict[str, tuple] = {}
    orders: dict[str, tuple] = {}
    items: list[tuple] = []

    for row in source:
        customer_id = row["Customer ID"].strip()
        customers.setdefault(
            customer_id,
            (customer_id, row["Customer Name"].strip(), row["Segment"].strip()),
        )

        product_id = row["Product ID"].strip()
        products.setdefault(
            product_id,
            (
                product_id,
                row["Product Name"].strip(),
                row["Category"].strip(),
                row["Sub-Category"].strip(),
            ),
        )

        order_id = row["Order ID"].strip()
        orders.setdefault(
            order_id,
            (
                order_id,
                customer_id,
                _iso_date(row["Order Date"]),
                _iso_date(row["Ship Date"]),
                row["Ship Mode"].strip(),
                row["City"].strip(),
                row["State"].strip(),
                row["Postal Code"].strip(),
                row["Region"].strip(),
                row["Country"].strip(),
            ),
        )

        items.append(
            (
                int(row["Row ID"]),
                order_id,
                product_id,
                float(row["Sales"]),
                int(row["Quantity"]),
                float(row["Discount"]),
                float(row["Profit"]),
            )
        )

    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path))
    try:
        conn.executescript(SCHEMA)
        conn.executemany("INSERT INTO customers VALUES (?, ?, ?)", list(customers.values()))
        conn.executemany("INSERT INTO products VALUES (?, ?, ?, ?)", list(products.values()))
        conn.executemany("INSERT INTO orders VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)", list(orders.values()))
        conn.executemany("INSERT INTO order_items VALUES (?, ?, ?, ?, ?, ?, ?)", items)
        conn.commit()
    finally:
        conn.close()
