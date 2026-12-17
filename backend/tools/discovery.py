"""Data-discovery tools: list tables and inspect their schemas."""
from __future__ import annotations

from ..database import QueryError, execute_readonly_sql
from ..internal import is_internal_table


def _quote(identifier: str) -> str:
    return '"' + identifier.replace('"', '""') + '"'


def get_tables() -> dict:
    """List all user tables and their row counts."""
    try:
        names = execute_readonly_sql(
            "SELECT name FROM sqlite_master "
            "WHERE type = 'table' AND name NOT LIKE 'sqlite_%' ORDER BY name"
        ).rows
    except QueryError as exc:
        return {"error": str(exc)}

    tables = []
    for row in names:
        name = row["name"]
        if is_internal_table(name):
            continue
        try:
            count = execute_readonly_sql(f"SELECT COUNT(*) AS n FROM {_quote(name)}").rows[0]["n"]
        except QueryError as exc:
            return {"error": str(exc)}
        tables.append({"name": name, "row_count": count})
    return {
        "tables": tables,
        "message": f"Found {len(tables)} tables: "
        + ", ".join(f"{t['name']} ({t['row_count']} rows)" for t in tables),
    }


def get_schema(table_name: str) -> dict:
    """Inspect columns, keys and a few sample rows of one table."""
    if not table_name or not isinstance(table_name, str):
        return {"error": "A table_name string is required."}
    if is_internal_table(table_name):
        return {"error": f"Unknown table '{table_name}'. Call get_tables first."}

    try:
        exists = execute_readonly_sql(
            "SELECT name FROM sqlite_master WHERE type = 'table' AND name = ?",
            params=(table_name,),
        ).rows
        if not exists:
            return {"error": f"Unknown table '{table_name}'. Call get_tables first."}

        columns = execute_readonly_sql(
            "SELECT name AS column_name, type, \"notnull\" AS not_null, pk, "
            "dflt_value AS default_value FROM pragma_table_info(?) ORDER BY cid",
            params=(table_name,),
        ).rows
        foreign_keys = execute_readonly_sql(
            "SELECT \"from\" AS column, \"table\" AS referenced_table, "
            "\"to\" AS referenced_column FROM pragma_foreign_key_list(?)",
            params=(table_name,),
        ).rows
        sample = execute_readonly_sql(
            f"SELECT * FROM {_quote(table_name)} LIMIT 3"
        ).rows
        profiles = []
        for column in columns:
            name = _quote(column["column_name"])
            stats = execute_readonly_sql(
                f"SELECT COUNT({name}) AS present, COUNT(DISTINCT {name}) AS distinct_values, "
                f"MIN({name}) AS min_value, MAX({name}) AS max_value "
                f"FROM {_quote(table_name)}"
            ).rows[0]
            profile: dict = {
                "column": column["column_name"],
                "distinct_values": stats["distinct_values"],
                "min": stats["min_value"],
                "max": stats["max_value"],
            }
            if 0 < stats["distinct_values"] <= 12:
                values = execute_readonly_sql(
                    f"SELECT DISTINCT {name} AS value FROM {_quote(table_name)} "
                    f"WHERE {name} IS NOT NULL ORDER BY value LIMIT 12"
                ).rows
                profile["values"] = [row["value"] for row in values]
            profiles.append(profile)
    except QueryError as exc:
        return {"error": str(exc)}

    return {
        "table": table_name,
        "columns": columns,
        "profiles": profiles,
        "foreign_keys": foreign_keys,
        "sample_rows": sample,
        "message": f"Table '{table_name}' has {len(columns)} columns and "
        f"{len(foreign_keys)} foreign key(s).",
    }
