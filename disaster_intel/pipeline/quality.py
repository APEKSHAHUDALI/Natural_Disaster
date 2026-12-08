"""Data-quality validation suite, run against the gold layer.

Each check returns a structured :class:`CheckResult` (consumed by the CLI and
the ``/api/quality`` endpoint) instead of printing. Unlike the legacy suite,
checks cover the lakehouse itself (duplicates, referential integrity,
manifest drift) and the earthquake check is a real Gutenberg-Richter b-value
fit rather than "M5 > M6 > M7".
"""
from __future__ import annotations

import json
import math
import time
from collections.abc import Callable
from dataclasses import asdict, dataclass

import duckdb

from ..config import Settings, get_settings


@dataclass
class CheckResult:
    name: str
    category: str
    passed: bool
    detail: str
    value: float | int | None = None
    severity: str = "error"  # error | warning
    ms: float = 0.0

    def to_dict(self) -> dict:
        return asdict(self)


Check = Callable[[duckdb.DuckDBPyConnection], tuple[bool, str, float | int | None]]
CHECKS: list[tuple[str, str, str, Check]] = []


def check(name: str, category: str, severity: str = "error"):
    def deco(fn: Check) -> Check:
        CHECKS.append((name, category, severity, fn))
        return fn

    return deco


def _one(con: duckdb.DuckDBPyConnection, sql: str):
    return con.execute(sql).fetchone()


@check("Primary key event_id is unique", "integrity")
def _pk(con):
    total, distinct = _one(con, "SELECT COUNT(*), COUNT(DISTINCT event_id) FROM disasters")
    return total == distinct, f"{total - distinct} duplicate rows across {total:,} events", total - distinct


@check("Every fact row references a core event", "integrity")
def _fk(con):
    orphans = _one(
        con,
        """
        SELECT (SELECT COUNT(*) FROM earthquake_metrics e ANTI JOIN disasters d USING (event_id))
             + (SELECT COUNT(*) FROM storm_metrics s ANTI JOIN disasters d USING (event_id))
             + (SELECT COUNT(*) FROM wildfire_metrics w ANTI JOIN disasters d USING (event_id))
             + (SELECT COUNT(*) FROM weather_observations wo ANTI JOIN disasters d USING (event_id))
        """,
    )[0]
    return orphans == 0, f"{orphans} orphan fact rows", orphans


@check("Hazard facts are isolated by type (no cross-contamination)", "integrity")
def _isolation(con):
    bad = _one(
        con,
        """
        SELECT (SELECT COUNT(*) FROM storm_metrics JOIN disasters USING (event_id) WHERE disaster_type IN ('EARTHQUAKE', 'WILDFIRE'))
             + (SELECT COUNT(*) FROM earthquake_metrics JOIN disasters USING (event_id) WHERE disaster_type <> 'EARTHQUAKE')
             + (SELECT COUNT(*) FROM wildfire_metrics JOIN disasters USING (event_id) WHERE disaster_type <> 'WILDFIRE')
        """,
    )[0]
    return bad == 0, f"{bad} fact rows attached to the wrong hazard type", bad


@check("Coordinates inside WGS84 bounds", "validity")
def _coords(con):
    bad = _one(
        con,
        "SELECT COUNT(*) FROM disasters WHERE latitude NOT BETWEEN -90 AND 90 OR longitude NOT BETWEEN -180 AND 180",
    )[0]
    return bad == 0, f"{bad} out-of-bounds coordinates", bad


@check("Calendar fields consistent with start_time_utc", "validity")
def _calendar(con):
    bad = _one(
        con,
        """
        SELECT COUNT(*) FROM disasters
        WHERE year <> year(start_time_utc AT TIME ZONE 'UTC')
           OR month <> month(start_time_utc AT TIME ZONE 'UTC')
           OR day_of_year NOT BETWEEN 1 AND 366
        """,
    )[0]
    return bad == 0, f"{bad} rows whose year/month/day_of_year disagree with the timestamp", bad


@check("Event end is not before event start", "validity")
def _duration(con):
    bad = _one(con, "SELECT COUNT(*) FROM disasters WHERE end_time_utc < start_time_utc OR duration_hours < 0")[0]
    return bad == 0, f"{bad} events ending before they start", bad


@check("Casualty and loss figures are non-negative", "validity")
def _nonneg(con):
    bad = _one(
        con,
        """
        SELECT COUNT(*) FROM disasters
        WHERE fatalities_direct < 0 OR fatalities_indirect < 0 OR injuries_direct < 0
           OR injuries_indirect < 0 OR property_damage_usd < 0 OR crop_damage_usd < 0
        """,
    )[0]
    return bad == 0, f"{bad} negative casualty/loss values", bad


@check("Total loss equals property + crop damage", "consistency")
def _loss_sum(con):
    bad = _one(
        con,
        "SELECT COUNT(*) FROM disasters WHERE abs(property_damage_usd + crop_damage_usd - total_economic_loss_usd) > 1",
    )[0]
    return bad == 0, f"{bad} rows where components do not sum to the total", bad


@check("Severity tiers use the controlled vocabulary", "validity")
def _tiers(con):
    bad = _one(
        con,
        "SELECT COUNT(*) FROM disasters WHERE severity_tier NOT IN ('MINOR','MODERATE','SEVERE','CATASTROPHIC')",
    )[0]
    return bad == 0, f"{bad} rows with an unknown tier", bad


@check("Country codes are real ISO 3166 or explicitly marine", "validity")
def _iso(con):
    bad = _one(
        con,
        """
        SELECT COUNT(*) FROM disasters
        WHERE (country_iso3 IS NULL) <> is_marine OR country_iso3 LIKE 'X%'
        """,
    )[0]
    return bad == 0, f"{bad} rows with placeholder or missing country codes", bad


@check("Earthquake magnitudes follow Gutenberg-Richter (b ~ 1)", "plausibility")
def _gutenberg_richter(con):
    # Aki (1965) maximum-likelihood b-value above completeness magnitude Mc = 5.0,
    # with Utsu's correction for 0.1-binned magnitudes.
    n, mean = _one(con, "SELECT COUNT(*), AVG(magnitude) FROM earthquake_metrics WHERE magnitude >= 5.0")
    if not n:
        return False, "no earthquakes above Mc=5.0", None
    b = math.log10(math.e) / (mean - (5.0 - 0.05))
    return 0.7 <= b <= 1.3, f"b-value = {b:.2f} from {n:,} events (expected 0.7-1.3)", round(b, 3)


@check("Multi-hazard coverage (>= 5 hazard types, >= 5 years)", "coverage")
def _coverage(con):
    types, y0, y1 = _one(con, "SELECT COUNT(DISTINCT disaster_type), MIN(year), MAX(year) FROM disasters")
    ok = types >= 5 and (y1 - y0 + 1) >= 5
    return ok, f"{types} hazard types over {y0}-{y1}", types


@check("Global geographic coverage (>= 50 countries)", "coverage", severity="warning")
def _geo(con):
    n = _one(con, "SELECT COUNT(DISTINCT country_iso3) FROM disasters WHERE NOT is_marine")[0]
    return n >= 50, f"{n} distinct countries/territories", n


@check("Weather observation coverage", "coverage", severity="warning")
def _weather(con):
    n, total = _one(con, "SELECT (SELECT COUNT(*) FROM weather_observations), (SELECT COUNT(*) FROM disasters)")
    pct = 100 * n / total if total else 0
    return pct >= 1, f"{n} of {total:,} events ({pct:.2f}%) have ERA5 weather observations", n


def run_checks(con: duckdb.DuckDBPyConnection, settings: Settings | None = None) -> dict:
    settings = settings or get_settings()
    results: list[CheckResult] = []
    for name, category, severity, fn in CHECKS:
        t0 = time.perf_counter()
        try:
            ok, detail, value = fn(con)
        except Exception as exc:  # a crashing check is a failed check, never a crashed suite
            ok, detail, value = False, f"check raised {type(exc).__name__}: {exc}", None
        results.append(CheckResult(name, category, bool(ok), detail, value, severity, (time.perf_counter() - t0) * 1000))

    # Manifest drift: the published row counts must match what is actually queryable.
    if settings.manifest_path.exists():
        manifest = json.loads(settings.manifest_path.read_text())
        actual = _one(con, "SELECT COUNT(*) FROM disasters")[0]
        expected = manifest["tables"]["disaster_events"]["rows"]
        results.append(
            CheckResult(
                "Gold layer matches its manifest",
                "lineage",
                actual == expected,
                f"manifest {expected:,} rows, queryable {actual:,} rows",
                actual - expected,
            )
        )

    errors = [r for r in results if not r.passed and r.severity == "error"]
    warnings = [r for r in results if not r.passed and r.severity == "warning"]
    return {
        "passed": not errors,
        "summary": {"total": len(results), "failed": len(errors), "warnings": len(warnings)},
        "checks": [r.to_dict() for r in results],
    }
