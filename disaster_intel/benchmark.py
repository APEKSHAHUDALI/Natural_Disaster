"""Engine benchmark with a correctness check.

The legacy benchmark timed a single cold run per engine and compared engines
that were not even reading the same data (Parquet held 404k duplicated rows,
SQLite 246k). Here every engine runs the same aggregation, timings are the
median of several warm runs, and results are cross-checked for equality.
"""
from __future__ import annotations

import sqlite3
import statistics
import time

import duckdb
import polars as pl

from .config import Settings
from .store import Store

QUERY_LABEL = "SELECT disaster_type, COUNT(*), SUM(total_economic_loss_usd) FROM disasters GROUP BY disaster_type"


def _time(fn, runs: int) -> tuple[float, list[float], object]:
    result = fn()  # warm-up (also captured for the correctness check)
    samples = []
    for _ in range(runs):
        t0 = time.perf_counter()
        fn()
        samples.append((time.perf_counter() - t0) * 1000)
    return statistics.median(samples), samples, result


def _norm(rows) -> dict[str, tuple[int, float]]:
    return {r[0]: (int(r[1]), round(float(r[2] or 0), 0)) for r in rows}


def run_benchmark(store: Store, settings: Settings | None = None, runs: int = 5) -> dict:
    settings = settings or store.settings
    runs = max(1, min(runs, 20))
    glob = (settings.events_path / "**" / "*.parquet").as_posix()
    engines: list[dict] = []

    def add(name: str, storage: str, fn) -> None:
        try:
            median, samples, result = _time(fn, runs)
            engines.append({"engine": name, "storage": storage, "median_ms": round(median, 2),
                            "min_ms": round(min(samples), 2), "max_ms": round(max(samples), 2),
                            "result": _norm(result)})
        except Exception as exc:  # an unavailable engine is reported, not fatal
            engines.append({"engine": name, "storage": storage, "error": f"{type(exc).__name__}: {exc}"})

    add("DuckDB (in-memory)", "Columnar tables loaded from gold Parquet",
        lambda: store.cursor().execute(QUERY_LABEL).fetchall())

    scan_con = duckdb.connect()
    add("DuckDB (Parquet scan)", "Hive-partitioned Parquet on disk",
        lambda: scan_con.execute(
            f"SELECT disaster_type, COUNT(*), SUM(total_economic_loss_usd) FROM read_parquet('{glob}', "
            "hive_partitioning = true) GROUP BY 1"
        ).fetchall())

    def _polars():
        df = (
            pl.scan_parquet(glob, hive_partitioning=True)
            .group_by("disaster_type")
            .agg(pl.len(), pl.col("total_economic_loss_usd").sum())
            .collect()
        )
        return df.rows()

    add("Polars (lazy Parquet scan)", "Hive-partitioned Parquet on disk", _polars)

    if settings.sqlite_path.exists():
        uri = f"file:{settings.sqlite_path.as_posix()}?mode=ro"

        def _sqlite():
            with sqlite3.connect(uri, uri=True) as con:
                return con.execute(
                    "SELECT disaster_type, COUNT(*), SUM(total_economic_loss_usd) FROM dim_disaster_core GROUP BY 1"
                ).fetchall()

        add("SQLite (B-tree, row store)", "Silver-layer SQLite database", _sqlite)
    else:
        engines.append({"engine": "SQLite (B-tree, row store)", "storage": "Silver-layer SQLite database",
                        "error": "silver database not present (run `python -m disaster_intel fetch-db`)"})
    scan_con.close()

    ok = [e for e in engines if "result" in e]
    reference = ok[0]["result"] if ok else {}
    for e in ok:
        e["matches_reference"] = e["result"] == reference
        e.pop("result")
    fastest = min((e["median_ms"] for e in ok), default=None)
    for e in ok:
        e["relative"] = round(e["median_ms"] / fastest, 2) if fastest else None
    return {
        "query": QUERY_LABEL,
        "runs": runs,
        "rows_scanned": store.count("disasters"),
        "engines": engines,
        "consistent": all(e.get("matches_reference") for e in ok),
    }
