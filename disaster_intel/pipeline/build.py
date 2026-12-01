"""Silver (SQLite) -> Gold (Parquet) lakehouse build.

Fixes the legacy exporter, which called ``pyarrow.parquet.write_to_dataset``
in append mode on every run: the committed lakehouse held 404,027 rows for
246,611 unique events (three overlapping exports), and every consumer had to
paper over it with a ``ROW_NUMBER()`` de-duplication view.

The build is now:

* **idempotent** — output is staged in a temporary directory and swapped in
  atomically, so a run never appends to or half-overwrites the gold layer;
* **validated** — primary-key uniqueness and fact-to-core referential
  integrity are asserted before anything is published;
* **typed** — timestamps are real UTC ``timestamp`` columns, not strings;
* **complete** — fact tables are exported too, so the query layer no longer
  needs DuckDB's network-downloaded SQLite extension at runtime;
* **auditable** — ``manifest.json`` records source checksum, row counts,
  partitions and file sizes.
"""
from __future__ import annotations

import hashlib
import json
import logging
import shutil
import sqlite3
import time
from datetime import UTC, datetime
from pathlib import Path

import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.dataset as ds
import pyarrow.parquet as pq

from .. import __version__
from ..config import Settings, get_settings
from .geo import US_STATE_NAMES, resolve_usgs_location
from .severity import compute_severity

log = logging.getLogger(__name__)

SCHEMA_VERSION = 2

FACT_TABLES = {
    "earthquake_metrics": "fact_earthquake_metrics",
    "storm_metrics": "fact_storm_flood_metrics",
    "weather_observations": "fact_weather_observations",
}

CORE_COLUMNS = [
    "event_id", "source_id", "data_source", "disaster_type", "disaster_subtype", "event_name",
    "country_iso3", "country_name", "state_province", "county_district", "fips_code", "region",
    "location_desc", "is_marine", "latitude", "longitude", "start_time_utc", "end_time_utc",
    "year", "month", "day", "day_of_year", "duration_hours", "fatalities_direct",
    "fatalities_indirect", "fatalities_total", "injuries_direct", "injuries_indirect",
    "injuries_total", "property_damage_usd", "crop_damage_usd", "total_economic_loss_usd",
    "severity_tier", "severity_drivers", "severity_tier_source",
]


class BuildError(RuntimeError):
    pass


def sha256_file(path: Path, chunk: int = 1 << 20) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for block in iter(lambda: fh.read(chunk), b""):
            h.update(block)
    return h.hexdigest()


def read_silver(sqlite_path: Path) -> dict[str, pd.DataFrame]:
    if not sqlite_path.exists():
        raise BuildError(
            f"Silver database not found at {sqlite_path}. Run `python -m disaster_intel fetch-db` first."
        )
    uri = f"file:{sqlite_path.as_posix()}?mode=ro"
    with sqlite3.connect(uri, uri=True) as con:
        frames = {"core": pd.read_sql("SELECT * FROM dim_disaster_core", con)}
        for gold_name, table in FACT_TABLES.items():
            frames[gold_name] = pd.read_sql(f"SELECT * FROM {table}", con)  # noqa: S608 - constant names
    return frames


def _normalise_state(value: object) -> object:
    if not isinstance(value, str):
        return value
    return US_STATE_NAMES.get(value.strip().lower(), value.strip())


def transform_core(core: pd.DataFrame, quakes: pd.DataFrame, storms: pd.DataFrame) -> pd.DataFrame:
    df = core.copy()
    df["severity_tier_source"] = df["severity_tier"]

    usgs = df["data_source"].eq("USGS")
    locs = [
        resolve_usgs_location(label, place)
        for label, place in zip(df.loc[usgs, "country_name"], df.loc[usgs, "state_province"], strict=True)
    ]
    df["location_desc"] = None
    df["region"] = None
    df["is_marine"] = False
    df.loc[usgs, "location_desc"] = df.loc[usgs, "state_province"].to_numpy()
    df.loc[usgs, "country_iso3"] = [loc.country_iso3 for loc in locs]
    df.loc[usgs, "country_name"] = [loc.country_name for loc in locs]
    df.loc[usgs, "state_province"] = [loc.state_province for loc in locs]
    df.loc[usgs, "region"] = [loc.region for loc in locs]
    df.loc[usgs, "is_marine"] = [loc.is_marine for loc in locs]

    noaa = ~usgs
    df.loc[noaa, "state_province"] = df.loc[noaa, "state_province"].map(_normalise_state)
    df.loc[noaa, "region"] = df.loc[noaa, "state_province"]
    county = df.loc[noaa, "county_district"].fillna("").str.title()
    df.loc[noaa, "location_desc"] = np.where(
        county.str.len() > 0, county + ", " + df.loc[noaa, "state_province"].fillna(""), df.loc[noaa, "state_province"]
    )

    for col in ("start_time_utc", "end_time_utc"):
        df[col] = pd.to_datetime(df[col], utc=True, format="ISO8601", errors="coerce")
    if df["start_time_utc"].isna().any():
        raise BuildError(f"{int(df['start_time_utc'].isna().sum())} rows have unparseable start_time_utc")

    for col in ("fatalities_direct", "fatalities_indirect", "injuries_direct", "injuries_indirect"):
        df[col] = df[col].fillna(0).astype("int32")
    for col in ("property_damage_usd", "crop_damage_usd", "total_economic_loss_usd"):
        df[col] = df[col].fillna(0.0).astype("float64")
    for col in ("year", "month", "day", "day_of_year"):
        df[col] = df[col].astype("int16")

    df = compute_severity(df, quakes, storms)
    df["fatalities_total"] = df["fatalities_total"].astype("int32")
    df["injuries_total"] = df["injuries_total"].astype("int32")
    df["is_marine"] = df["is_marine"].astype(bool)
    return df[CORE_COLUMNS].sort_values(["disaster_type", "start_time_utc", "event_id"], kind="stable")


def validate(frames: dict[str, pd.DataFrame]) -> None:
    core = frames["core"]
    dupes = core["event_id"].duplicated().sum()
    if dupes:
        raise BuildError(f"{dupes} duplicate event_id values in core")
    ids = set(core["event_id"])
    for name in FACT_TABLES:
        fact = frames[name]
        if fact["event_id"].duplicated().any():
            raise BuildError(f"duplicate event_id in {name}")
        orphans = (~fact["event_id"].isin(ids)).sum()
        if orphans:
            raise BuildError(f"{orphans} orphan rows in {name}")


def _write_partitioned(df: pd.DataFrame, out: Path) -> None:
    table = pa.Table.from_pandas(df, preserve_index=False)
    ds.write_dataset(
        table,
        base_dir=str(out),
        format="parquet",
        partitioning=ds.partitioning(
            pa.schema([("disaster_type", pa.string()), ("year", pa.int16())]), flavor="hive"
        ),
        basename_template="part-{i}.parquet",
        existing_data_behavior="error",
        file_options=ds.ParquetFileFormat().make_write_options(compression="zstd"),
        max_rows_per_group=64_000,
    )


def _dir_stats(path: Path) -> tuple[int, int]:
    files = [p for p in path.rglob("*.parquet") if p.is_file()]
    return len(files), sum(p.stat().st_size for p in files)


def build(settings: Settings | None = None, *, verify_checksum: bool = False) -> dict:
    """Rebuild the gold layer from the silver SQLite DB. Returns the manifest."""
    settings = settings or get_settings()
    t0 = time.perf_counter()
    src = settings.sqlite_path
    log.info("Reading silver layer from %s", src)
    raw = read_silver(src)
    frames = {
        "core": transform_core(raw["core"], raw["earthquake_metrics"], raw["storm_metrics"]),
        **{k: raw[k] for k in FACT_TABLES},
    }
    validate(frames)

    gold = settings.gold_path
    gold.parent.mkdir(parents=True, exist_ok=True)
    stage = gold.with_name(gold.name + ".__staging__")
    if stage.exists():
        shutil.rmtree(stage)
    stage.mkdir(parents=True)

    _write_partitioned(frames["core"], stage / "disaster_events")
    for name in FACT_TABLES:
        (stage / name).mkdir()
        pq.write_table(
            pa.Table.from_pandas(frames[name], preserve_index=False),
            stage / name / "part-0.parquet",
            compression="zstd",
        )

    core = frames["core"]
    tables = {}
    for name, path in [("disaster_events", stage / "disaster_events"), *[(n, stage / n) for n in FACT_TABLES]]:
        n_files, n_bytes = _dir_stats(path)
        rows = len(core) if name == "disaster_events" else len(frames[name])
        tables[name] = {"rows": rows, "files": n_files, "bytes": n_bytes}

    manifest = {
        "schema_version": SCHEMA_VERSION,
        "builder_version": __version__,
        "built_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "source": {
            "path": src.name,
            "bytes": src.stat().st_size,
            "sha256": sha256_file(src) if verify_checksum else None,
        },
        "tables": tables,
        "partitions": (
            core.groupby(["disaster_type", "year"]).size().rename("rows").reset_index().to_dict("records")
        ),
        "severity_reclassified": int((core["severity_tier"] != core["severity_tier_source"]).sum()),
        "build_seconds": None,
    }
    manifest["build_seconds"] = round(time.perf_counter() - t0, 2)
    (stage / "manifest.json").write_text(json.dumps(manifest, indent=2, default=int))

    # Atomic publish: move the old layer aside, move the new one in, then delete the old.
    backup = gold.with_name(gold.name + ".__previous__")
    if backup.exists():
        shutil.rmtree(backup)
    if gold.exists():
        gold.rename(backup)
    stage.rename(gold)
    if backup.exists():
        shutil.rmtree(backup)
    log.info("Gold layer published at %s in %.1fs", gold, manifest["build_seconds"])
    return manifest
