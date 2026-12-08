"""Locked-down, thread-safe DuckDB query layer over the gold lakehouse.

Design decisions (each replaces a legacy failure mode):

* Gold Parquet is loaded once into an **in-memory** DuckDB database
  (~250k rows, well under 100 MB), after which ``enable_external_access`` is
  disabled and the configuration is locked. User- or LLM-originated SQL can
  therefore never read local files, attach databases or change settings —
  a sandbox the old regex blocklist could not provide.
* No SQLite ``ATTACH``: the legacy app depended on DuckDB downloading its
  ``sqlite_scanner`` extension at runtime, which fails offline.
* Every request gets its own cursor (DuckDB cursors are safe to use from
  separate threads), and long queries are interrupted after a timeout.
"""
from __future__ import annotations

import logging
import threading
import time
from dataclasses import dataclass
from functools import lru_cache
from typing import Any

import duckdb
import pandas as pd

from .config import Settings, get_settings

log = logging.getLogger(__name__)

TABLES = ("disasters", "earthquake_metrics", "storm_metrics", "wildfire_metrics", "weather_observations")


class StoreError(RuntimeError):
    pass


class QueryTimeout(StoreError):
    pass


@dataclass
class QueryResult:
    columns: list[str]
    rows: list[list[Any]]
    elapsed_ms: float
    truncated: bool

    def to_frame(self) -> pd.DataFrame:
        return pd.DataFrame(self.rows, columns=self.columns)


def _jsonable(value: Any) -> Any:
    if value is None:
        return None
    if isinstance(value, float) and value != value:  # NaN
        return None
    if hasattr(value, "isoformat"):
        return value.isoformat()
    if isinstance(value, (bytes, bytearray)):
        return value.hex()
    return value


class Store:
    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()
        gold = self.settings.gold_path
        if not (gold / "disaster_events").exists():
            raise StoreError(
                f"Gold lakehouse not found at {gold}. Run `python -m disaster_intel build` "
                "(after `python -m disaster_intel fetch-db` if the silver DB is missing)."
            )
        t0 = time.perf_counter()
        self._con = duckdb.connect(":memory:")
        g = gold.as_posix()
        self._con.execute(
            f"CREATE TABLE disasters AS SELECT * FROM read_parquet('{g}/disaster_events/**/*.parquet', "
            "hive_partitioning = true, hive_types = {'disaster_type': VARCHAR, 'year': SMALLINT})"
        )
        for name in TABLES[1:]:
            if (gold / name).exists():
                self._con.execute(f"CREATE TABLE {name} AS SELECT * FROM read_parquet('{g}/{name}/*.parquet')")
            elif name == "wildfire_metrics":
                self._con.execute(
                    """
                    CREATE TABLE wildfire_metrics (
                        event_id VARCHAR, acres_burned DOUBLE, discovery_acres DOUBLE,
                        fire_cause VARCHAR, fuel_model VARCHAR, fire_behavior VARCHAR,
                        percent_contained DOUBLE, estimated_cost_usd DOUBLE,
                        personnel_count INTEGER, fire_weather_risk_score DOUBLE, risk_tier VARCHAR
                    )
                    """
                )
        self._con.execute(
            """
            CREATE VIEW earthquakes AS
            SELECT d.*, e.* EXCLUDE (event_id) FROM disasters d JOIN earthquake_metrics e USING (event_id)
            """
        )
        self._con.execute(
            """
            CREATE VIEW storms AS
            SELECT d.*, s.* EXCLUDE (event_id) FROM disasters d JOIN storm_metrics s USING (event_id)
            """
        )
        self._con.execute(
            """
            CREATE VIEW wildfires AS
            SELECT d.*, w.* EXCLUDE (event_id) FROM disasters d JOIN wildfire_metrics w USING (event_id)
            """
        )
        self._con.execute("SET enable_external_access = false")
        self._con.execute("SET lock_configuration = true")
        self.load_ms = (time.perf_counter() - t0) * 1000
        log.info("Store loaded %s rows in %.0f ms", f"{self.count('disasters'):,}", self.load_ms)

    # ------------------------------------------------------------------ helpers
    def cursor(self) -> duckdb.DuckDBPyConnection:
        return self._con.cursor()

    def count(self, table: str) -> int:
        if table not in TABLES:
            raise StoreError(f"unknown table {table}")
        return self.cursor().execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]

    def frame(self, sql: str, params: list | dict | None = None) -> pd.DataFrame:
        return self.cursor().execute(sql, params or []).df()

    def records(self, sql: str, params: list | dict | None = None) -> list[dict]:
        cur = self.cursor().execute(sql, params or [])
        cols = [d[0] for d in cur.description]
        return [{c: _jsonable(v) for c, v in zip(cols, row, strict=True)} for row in cur.fetchall()]

    def scalar(self, sql: str, params: list | dict | None = None) -> Any:
        row = self.cursor().execute(sql, params or []).fetchone()
        return _jsonable(row[0]) if row else None

    def run(
        self,
        sql: str,
        params: list | dict | None = None,
        *,
        timeout_s: float | None = None,
        max_rows: int | None = None,
    ) -> QueryResult:
        """Execute untrusted-but-validated SQL with a timeout and a row cap."""
        timeout_s = timeout_s or self.settings.query_timeout_s
        max_rows = max_rows or self.settings.max_result_rows
        cur = self.cursor()
        timed_out = threading.Event()

        def _interrupt() -> None:
            timed_out.set()
            cur.interrupt()

        timer = threading.Timer(timeout_s, _interrupt)
        t0 = time.perf_counter()
        timer.start()
        try:
            cur.execute(sql, params or [])
            cols = [d[0] for d in cur.description] if cur.description else []
            rows = cur.fetchmany(max_rows + 1)
        except duckdb.InterruptException as exc:
            raise QueryTimeout(f"query exceeded {timeout_s:.0f}s") from exc
        except duckdb.Error as exc:
            if timed_out.is_set():
                raise QueryTimeout(f"query exceeded {timeout_s:.0f}s") from exc
            raise StoreError(str(exc).split("\n")[0]) from exc
        finally:
            timer.cancel()
        truncated = len(rows) > max_rows
        rows = rows[:max_rows]
        return QueryResult(
            columns=cols,
            rows=[[_jsonable(v) for v in r] for r in rows],
            elapsed_ms=(time.perf_counter() - t0) * 1000,
            truncated=truncated,
        )

    def describe(self) -> list[dict]:
        out = []
        for table in (*TABLES, "earthquakes", "storms", "wildfires"):
            cols = self.cursor().execute(f"DESCRIBE {table}").fetchall()
            out.append(
                {
                    "name": table,
                    "kind": "view" if table in ("earthquakes", "storms", "wildfires") else "table",
                    "rows": self.scalar(f"SELECT COUNT(*) FROM {table}"),
                    "columns": [{"name": c[0], "type": c[1]} for c in cols],
                }
            )
        return out


@lru_cache(maxsize=1)
def get_store() -> Store:
    return Store()
