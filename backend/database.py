"""SQLite access with a strict read-only guard, timeout and row cap."""
from __future__ import annotations

import re
import sqlite3
import time
from dataclasses import dataclass
from typing import Any, Sequence

from .config import settings
from .internal import is_internal_table

# Actions a read-only SELECT query is allowed to perform.
_ALLOWED = {
    sqlite3.SQLITE_SELECT,
    sqlite3.SQLITE_READ,
    sqlite3.SQLITE_FUNCTION,
    sqlite3.SQLITE_RECURSIVE,
}


class QueryError(Exception):
    """Raised for anything that fails before/while running a read-only query."""


@dataclass
class QueryResult:
    columns: list[str]
    rows: list[dict[str, Any]]
    row_count: int
    truncated: bool = False
    elapsed_ms: float = 0.0


def get_connection() -> sqlite3.Connection:
    # Open the bundled database read-only: the app never writes to it, and on
    # serverless hosts the project directory is not writable.
    uri = settings.db_path.resolve().as_uri() + "?mode=ro"
    conn = sqlite3.connect(uri, uri=True, timeout=5)
    conn.row_factory = sqlite3.Row

    def authorizer(action: int, arg1: str, _arg2: str, _db: str, _trigger: str) -> int:
        if action in _ALLOWED:
            return sqlite3.SQLITE_OK
        # Read-only pragma table-valued functions used by schema discovery.
        if action == sqlite3.SQLITE_PRAGMA and (arg1 or "").lower() in {
            "table_info",
            "foreign_key_list",
        }:
            return sqlite3.SQLITE_OK
        return sqlite3.SQLITE_DENY

    conn.set_authorizer(authorizer)
    return conn


def initialize_database() -> None:
    """Create the demo database from the bundled CSV if it is missing."""
    if settings.db_path.exists():
        return
    from .seed import generate

    settings.db_path.parent.mkdir(parents=True, exist_ok=True)
    generate(settings.db_path)


def _jsonable(value: Any) -> Any:
    if isinstance(value, bytes):
        return value.decode("utf-8", errors="replace")
    return value


def split_sql_statements(sql: str) -> list[str]:
    """Split on semicolons that are outside quoted strings/identifiers."""
    statements: list[str] = []
    buffer: list[str] = []
    quote: str | None = None
    index = 0
    while index < len(sql):
        char = sql[index]
        if quote is not None:
            buffer.append(char)
            if char == quote:
                if quote != "`" and index + 1 < len(sql) and sql[index + 1] == quote:
                    buffer.append(sql[index + 1])
                    index += 2
                    continue
                quote = None
        elif char in ("'", '"', "`"):
            quote = char
            buffer.append(char)
        elif char == ";":
            statement = "".join(buffer).strip()
            if statement:
                statements.append(statement)
            buffer = []
        else:
            buffer.append(char)
        index += 1
    tail = "".join(buffer).strip()
    if tail:
        statements.append(tail)
    return statements


# Phrases a small model tends to append when it starts second-guessing itself
# inside the sql argument instead of finishing the statement.
_PROSE_MARKERS = re.compile(
    r"\b(?:actually|wait|hmm|let me|need proper|instead)\b", re.IGNORECASE
)


def _code_only(sql: str) -> str:
    """Blank out string literals, quoted identifiers and comments."""
    out: list[str] = []
    quote: str | None = None
    index = 0
    while index < len(sql):
        char = sql[index]
        if quote is not None:
            out.append(" ")
            if char == quote:
                if quote != "`" and index + 1 < len(sql) and sql[index + 1] == quote:
                    out.append(" ")
                    index += 2
                    continue
                quote = None
        elif char in ("'", '"', "`"):
            quote = char
            out.append(" ")
        elif sql.startswith("--", index):
            end = sql.find("\n", index)
            end = len(sql) if end == -1 else end
            out.append(" " * (end - index))
            index = end
            continue
        elif sql.startswith("/*", index):
            end = sql.find("*/", index + 2)
            end = len(sql) if end == -1 else end + 2
            out.append(" " * (end - index))
            index = end
            continue
        else:
            out.append(char)
        index += 1
    return "".join(out)


def find_sql_commentary(sql: str) -> str | None:
    """Return the first bit of leaked commentary in a SQL string, if any.

    Small models sometimes keep talking inside the sql argument, e.g.
    ``... ORDER BY o.order_date? Actually group by month.``. A bare ``?``
    outside strings/comments is never valid here (tool calls never bind
    parameters), and self-correction phrases are not SQL either.
    """
    code = _code_only(sql)
    placeholder = re.search(r"\?", code)
    if placeholder:
        return "?"
    prose = _PROSE_MARKERS.search(code)
    return prose.group(0) if prose else None



def execute_readonly_sql(
    sql: str,
    params: Sequence[Any] | None = None,
    timeout_ms: int | None = None,
) -> QueryResult:
    """Run one read-only statement and return all its rows as JSON-friendly data.

    Rows are deliberately not capped: the LLM only sees a short preview, while
    analysis and presentation tools use the full result. A query-timeout is the
    guard against unreasonable queries.
    """
    timeout_ms = timeout_ms if timeout_ms is not None else settings.sql_timeout_ms

    statement = (sql or "").strip()
    if not statement:
        raise QueryError("The SQL statement is empty.")
    statement = statement.rstrip().rstrip(";").rstrip()
    if len(split_sql_statements(statement)) > 1:
        raise QueryError("Only one SQL statement is allowed at a time.")
    first = re.match(r"^\s*([A-Za-z]+)", statement)
    if not first or first.group(1).upper() not in {"SELECT", "WITH"}:
        raise QueryError("Only read-only SELECT or WITH queries are allowed.")
    if not params:
        commentary = find_sql_commentary(statement)
        if commentary:
            raise QueryError(
                "Your sql argument contains extra text after the query "
                f"(found {commentary!r} outside a string literal). Send exactly "
                "ONE finished SQL statement, with no notes, question marks or "
                "alternative drafts."
            )

    conn = get_connection()
    deadline = time.monotonic() + timeout_ms / 1000.0

    def progress() -> int:
        return 1 if time.monotonic() > deadline else 0

    conn.set_progress_handler(progress, 1000)
    started = time.perf_counter()
    try:
        cursor = conn.execute(statement, tuple(params or ()))
        columns = [d[0] for d in cursor.description] if cursor.description else []
        raw_rows = cursor.fetchall()
    except sqlite3.Error as exc:
        message = str(exc)
        if "interrupted" in message.lower():
            raise QueryError(
                f"Query timed out after {timeout_ms} ms. Simplify the query or add a WHERE clause."
            ) from exc
        raise QueryError(f"SQLite error: {message}") from exc
    finally:
        conn.close()

    rows = [[_jsonable(v) for v in row] for row in raw_rows]
    return QueryResult(
        columns=columns,
        rows=[dict(zip(columns, row)) for row in rows],
        row_count=len(rows),
        elapsed_ms=round((time.perf_counter() - started) * 1000, 1),
    )


MAX_PAGE_SIZE = 200


def _quote_identifier(name: str) -> str:
    return '"' + name.replace('"', '""') + '"'


def _user_table_names(conn: sqlite3.Connection) -> list[str]:
    """Tables a person may see: internal (underscore-prefixed) ones are hidden."""
    return [
        row[0]
        for row in conn.execute(
            "SELECT name FROM sqlite_master "
            "WHERE type = 'table' AND name NOT LIKE 'sqlite_%' ORDER BY name"
        )
        if not is_internal_table(row[0])
    ]


def list_database_tables() -> list[dict[str, Any]]:
    """List user tables with their columns and row counts for the data viewer."""
    conn = get_connection()
    try:
        tables: list[dict[str, Any]] = []
        for name in _user_table_names(conn):
            quoted = _quote_identifier(name)
            columns = [row[1] for row in conn.execute(f"PRAGMA table_info({quoted})")]
            count = conn.execute(f"SELECT COUNT(*) FROM {quoted}").fetchone()[0]
            tables.append({"name": name, "columns": columns, "row_count": int(count)})
        return tables
    except sqlite3.Error as exc:
        raise QueryError(f"SQLite error: {exc}") from exc
    finally:
        conn.close()


def fetch_table_page(
    table: str,
    page: int = 1,
    page_size: int = 10,
    sort: str | None = None,
    order: str = "asc",
) -> dict[str, Any]:
    """Return one page of a user table, optionally sorted by one of its columns."""
    conn = get_connection()
    try:
        names = _user_table_names(conn)
        if table not in names:
            raise QueryError(f"Unknown table: {table}")
        quoted_table = _quote_identifier(table)
        columns = [row[1] for row in conn.execute(f"PRAGMA table_info({quoted_table})")]
        sort = (sort or "").strip() or None
        if sort is not None and sort not in columns:
            raise QueryError(f"Unknown column: {sort}")

        try:
            page_size = int(page_size)
        except (TypeError, ValueError):
            page_size = 10
        page_size = max(1, min(page_size, MAX_PAGE_SIZE))
        try:
            page = int(page)
        except (TypeError, ValueError):
            page = 1

        total = int(conn.execute(f"SELECT COUNT(*) FROM {quoted_table}").fetchone()[0])
        page_count = max(1, (total + page_size - 1) // page_size)
        page = max(1, min(page, page_count))

        if sort is not None:
            direction = "DESC" if str(order).lower() == "desc" else "ASC"
            order_sql = (
                f" ORDER BY {_quote_identifier(sort)} COLLATE NOCASE {direction}, rowid {direction}"
            )
        else:
            direction = "ASC"
            order_sql = " ORDER BY rowid ASC"
        offset = (page - 1) * page_size
        raw_rows = conn.execute(
            f"SELECT * FROM {quoted_table}{order_sql} LIMIT ? OFFSET ?",
            (page_size, offset),
        ).fetchall()
    except sqlite3.Error as exc:
        raise QueryError(f"SQLite error: {exc}") from exc
    finally:
        conn.close()

    return {
        "table": table,
        "columns": columns,
        "rows": [[_jsonable(v) for v in row] for row in raw_rows],
        "total_rows": total,
        "page": page,
        "page_size": page_size,
        "page_count": page_count,
        "sort": sort,
        "order": direction.lower() if sort is not None else None,
    }
