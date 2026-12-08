"""AST-based SQL guard (defence in depth on top of the locked DuckDB sandbox).

The legacy guard was a keyword regex, which both over-blocked (a column
called ``created_at`` or the word "replace" in a string literal) and
under-blocked (``read_csv('/etc/passwd')`` contains no blocked keyword).
Here the statement is parsed with sqlglot and must be exactly one
read-only query over whitelisted relations, with a bounded LIMIT.
"""
from __future__ import annotations

import sqlglot
from sqlglot import exp

ALLOWED_TABLES = {
    "disasters", "earthquake_metrics", "storm_metrics", "wildfire_metrics",
    "weather_observations", "earthquakes", "storms", "wildfires",
}
FORBIDDEN_FUNCS = {
    "read_csv", "read_csv_auto", "read_parquet", "read_json", "read_json_auto", "read_text", "read_blob",
    "glob", "sqlite_scan", "parquet_scan", "query", "query_table", "getenv", "current_setting",
}


class UnsafeSQL(ValueError):
    pass


def guard_sql(sql: str, max_limit: int = 1000) -> str:
    """Validate ``sql`` and return it (with a LIMIT appended/clamped if needed)."""
    try:
        statements = [s for s in sqlglot.parse(sql, dialect="duckdb") if s is not None]
    except sqlglot.errors.ParseError as exc:
        raise UnsafeSQL(f"SQL could not be parsed: {str(exc).splitlines()[0]}") from exc
    if len(statements) != 1:
        raise UnsafeSQL("Exactly one SQL statement is allowed.")
    tree = statements[0]
    if not isinstance(tree, (exp.Select, exp.Union, exp.Intersect, exp.Except)):
        raise UnsafeSQL(f"Only read-only SELECT queries are allowed (got {tree.key.upper()}).")
    for node in tree.walk():
        if isinstance(node, (exp.Insert, exp.Update, exp.Delete, exp.Create, exp.Drop, exp.Alter, exp.Command, exp.Copy)):
            raise UnsafeSQL("Data-modifying statements are not allowed.")
        if isinstance(node, exp.Anonymous) and node.name.lower() in FORBIDDEN_FUNCS:
            raise UnsafeSQL(f"Function {node.name} is not allowed.")
        if isinstance(node, exp.Func) and node.sql_name().lower() in FORBIDDEN_FUNCS:
            raise UnsafeSQL(f"Function {node.sql_name()} is not allowed.")

    cte_names = {cte.alias_or_name.lower() for cte in tree.find_all(exp.CTE)}
    for table in tree.find_all(exp.Table):
        name = table.name.lower()
        if not name:
            raise UnsafeSQL("Table functions are not allowed.")
        if table.args.get("db") or table.args.get("catalog"):
            raise UnsafeSQL("Schema-qualified tables are not allowed.")
        if name not in ALLOWED_TABLES and name not in cte_names:
            raise UnsafeSQL(f"Unknown table '{table.name}'. Allowed: {', '.join(sorted(ALLOWED_TABLES))}.")

    limit = tree.args.get("limit")
    if isinstance(tree, exp.Select) and limit is not None:
        value = limit.expression
        if isinstance(value, exp.Literal) and value.is_int and int(value.this) <= max_limit:
            return sql.strip().rstrip(";")
    if isinstance(tree, exp.Select) and limit is None:
        aggregates_only = tree.find(exp.Group) is None and all(
            e.find(exp.AggFunc) is not None for e in tree.expressions
        )
        if aggregates_only:
            return sql.strip().rstrip(";")
    return f"SELECT * FROM (\n{sql.strip().rstrip(';')}\n) AS q\nLIMIT {max_limit}"
