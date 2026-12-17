"""Names and guards for app-internal SQLite tables.

Internal tables back app features (for example the guided demo) and must never
appear in the data viewer, in schema discovery, or in arbitrary agent SQL.
They are all prefixed with an underscore.
"""
from __future__ import annotations

import re

INTERNAL_TABLE_PREFIX = "_"
DEMO_TABLE = "_demo_scenarios"

# sqlite_master/sqlite_schema would reveal the internal table names, so agent
# SQL is not allowed to inspect them either (get_tables covers that need).
_INTERNAL_REFERENCE = re.compile(
    r"(?i)\b(?:" + re.escape(DEMO_TABLE) + r"|sqlite_master|sqlite_schema)\b"
)


def is_internal_table(name: str) -> bool:
    return str(name).startswith(INTERNAL_TABLE_PREFIX)


def references_internal_table(sql: str) -> bool:
    return bool(_INTERNAL_REFERENCE.search(sql or ""))
