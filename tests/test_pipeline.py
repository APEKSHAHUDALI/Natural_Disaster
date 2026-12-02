import json
import sqlite3

import pytest

from disaster_intel.config import Settings
from disaster_intel.pipeline.build import BuildError, build
from disaster_intel.pipeline.geo import resolve_usgs_location
from disaster_intel.pipeline.quality import run_checks


@pytest.mark.parametrize(
    "label, place, iso, state, marine",
    [
        ("Tonga", "161 km NW of Neiafu, Tonga", "TON", None, False),
        ("CA", "10 km SW of Ridgecrest, CA", "USA", "California", False),
        ("Ridgecrest Earthquake Sequence", "Ridgecrest Earthquake Sequence", "USA", "California", False),
        ("Kahramanmaras earthquake sequence", "", "TUR", None, False),
        ("Mid-Atlantic Ridge", "northern Mid-Atlantic Ridge", None, None, True),
        ("Vietnam", "20 km N of Hanoi, Vietnam", "VNM", None, False),
        ("D'Entrecasteaux Islands region", "", "PNG", None, False),
        ("Georgia", "13 km ESE of Oni, Georgia", "GEO", None, False),
        ("Oceanic Event", "", None, None, True),
    ],
)
def test_usgs_location_resolution(label, place, iso, state, marine):
    loc = resolve_usgs_location(label, place)
    assert loc.country_iso3 == iso
    assert loc.state_province == state
    assert loc.is_marine is marine


def test_build_outputs_unique_typed_events(store, built):
    assert built["tables"]["disaster_events"]["rows"] == 14
    assert store.scalar("SELECT COUNT(*) - COUNT(DISTINCT event_id) FROM disasters") == 0
    assert store.scalar("SELECT typeof(start_time_utc) FROM disasters LIMIT 1") == "TIMESTAMP WITH TIME ZONE"
    assert store.scalar("SELECT COUNT(*) FROM disasters WHERE country_iso3 LIKE 'X%'") == 0


def test_build_is_idempotent(settings, built):
    again = build(settings)
    assert again["tables"] == built["tables"]
    files = list((settings.events_path).rglob("*.parquet"))
    assert len(files) == built["tables"]["disaster_events"]["files"]
    manifest = json.loads(settings.manifest_path.read_text())
    assert manifest["tables"]["disaster_events"]["rows"] == 14


def test_severity_is_recomputed(store):
    tiers = dict(store.cursor().execute("SELECT event_id, severity_tier FROM disasters").fetchall())
    assert tiers["USGS-a1"] == "MINOR"  # tsunami messaging alone is not catastrophic
    assert tiers["USGS-a2"] == "CATASTROPHIC"  # PAGER red
    assert tiers["USGS-a4"] == "MODERATE"  # M6.4 / PAGER yellow
    assert tiers["NOAA-1"] == "MINOR"  # EF0, no impact (legacy floor was SEVERE)
    assert tiers["NOAA-2"] == "CATASTROPHIC"  # 24 deaths
    assert tiers["NOAA-3"] == "SEVERE"  # $6M loss
    assert tiers["NOAA-5"] == "CATASTROPHIC"  # $400M loss
    assert tiers["NOAA-8"] == "MODERATE"  # EF2 + injuries
    drivers = store.scalar("SELECT severity_drivers FROM disasters WHERE event_id = 'NOAA-2'")
    assert "fatalities>=10" in drivers


def test_us_quake_gets_state(store):
    row = store.records("SELECT country_iso3, state_province, is_marine FROM disasters WHERE event_id = 'USGS-a4'")[0]
    assert row == {"country_iso3": "USA", "state_province": "California", "is_marine": False}


def test_quality_suite_passes(store, settings):
    report = run_checks(store.cursor(), settings)
    failed = [c for c in report["checks"] if not c["passed"] and c["severity"] == "error"]
    names = {c["name"] for c in failed}
    # The tiny fixture cannot satisfy statistical/coverage checks; everything else must pass.
    assert names <= {"Earthquake magnitudes follow Gutenberg-Richter (b ~ 1)", "Multi-hazard coverage (>= 5 hazard types, >= 5 years)"}


def test_build_rejects_duplicates(tmp_path):
    from tests.conftest import make_silver

    db = tmp_path / "silver.db"
    make_silver(db)
    with sqlite3.connect(db) as con:
        con.execute("INSERT INTO dim_disaster_core SELECT * FROM dim_disaster_core WHERE event_id = 'NOAA-1'")
    s = Settings(data_root=tmp_path, sqlite_path=db, gold_path=tmp_path / "gold")
    with pytest.raises(BuildError, match="duplicate"):
        build(s)
    assert not (tmp_path / "gold").exists()  # nothing published on failure


def test_build_rejects_orphan_facts(tmp_path):
    from tests.conftest import make_silver

    db = tmp_path / "silver.db"
    make_silver(db)
    with sqlite3.connect(db) as con:
        con.execute("INSERT INTO fact_storm_flood_metrics (event_id) VALUES ('NOAA-404')")
    with pytest.raises(BuildError, match="orphan"):
        build(Settings(data_root=tmp_path, sqlite_path=db, gold_path=tmp_path / "gold"))


def test_missing_silver_db_has_actionable_error(tmp_path):
    with pytest.raises(BuildError, match="fetch-db"):
        build(Settings(data_root=tmp_path, sqlite_path=tmp_path / "missing.db", gold_path=tmp_path / "gold"))
