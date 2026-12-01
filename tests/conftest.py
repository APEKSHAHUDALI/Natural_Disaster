"""Shared fixtures: a small synthetic silver database -> gold lakehouse -> Store."""
from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest

from disaster_intel.config import Settings
from disaster_intel.pipeline.build import build
from disaster_intel.store import Store

REPO = Path(__file__).resolve().parent.parent

CORE_COLS = [
    "event_id", "source_id", "data_source", "disaster_type", "disaster_subtype", "event_name", "country_iso3",
    "country_name", "state_province", "county_district", "fips_code", "latitude", "longitude", "start_time_utc",
    "end_time_utc", "year", "month", "day", "day_of_year", "duration_hours", "fatalities_direct",
    "fatalities_indirect", "injuries_direct", "injuries_indirect", "property_damage_usd", "crop_damage_usd",
    "total_economic_loss_usd", "severity_tier",
]
EQ_COLS = [
    "event_id", "magnitude", "magnitude_type", "focal_depth_km", "mmi_intensity", "felt_reports_count",
    "cdi_intensity", "alert_level", "tsunami_flag", "significance_score", "azimuthal_gap_deg", "dmin_deg",
    "rms_seconds", "horizontal_error_km", "depth_error_km",
]
STORM_COLS = [
    "event_id", "tornado_f_scale", "tornado_length_miles", "tornado_width_yards", "wind_speed_gust_knots",
    "hail_size_inches", "flood_cause", "track_begin_lat", "track_begin_lon", "track_end_lat", "track_end_lon",
]
WEATHER_COLS = [
    "event_id", "temp_max_c", "temp_min_c", "temp_mean_c", "precipitation_mm", "wind_speed_max_kmh",
    "wind_gust_max_kmh", "wind_direction_dominant_deg", "solar_radiation_mj", "relative_humidity_max_pct",
    "relative_humidity_min_pct", "weather_data_source",
]


def _core(eid, src, dtype, sub, name, iso, country, state, lat, lon, ts, *, deaths=0, inj=0, prop=0.0, crop=0.0, tier="MINOR", county=None):
    year, month, day = int(ts[:4]), int(ts[5:7]), int(ts[8:10])
    import datetime as dt

    doy = dt.date(year, month, day).timetuple().tm_yday
    return dict(
        event_id=eid, source_id=eid.split("-", 1)[1], data_source=src, disaster_type=dtype, disaster_subtype=sub,
        event_name=name, country_iso3=iso, country_name=country, state_province=state, county_district=county,
        fips_code=None, latitude=lat, longitude=lon, start_time_utc=ts, end_time_utc=ts, year=year, month=month,
        day=day, day_of_year=doy, duration_hours=1.0, fatalities_direct=deaths, fatalities_indirect=0,
        injuries_direct=inj, injuries_indirect=0, property_damage_usd=prop, crop_damage_usd=crop,
        total_economic_loss_usd=prop + crop, severity_tier=tier,
    )


def make_silver(path: Path) -> None:
    core = [
        # USGS: routine M5 with tsunami messaging (legacy tagged it CATASTROPHIC)
        _core("USGS-a1", "USGS", "EARTHQUAKE", "Seismic Magnitude 5.0 MB", "M 5.0 - 161 km NW of Neiafu, Tonga", "TON", "Tonga",
              "161 km NW of Neiafu, Tonga", -17.4, -174.8, "2019-03-01T10:00:00+00:00", tier="CATASTROPHIC"),
        _core("USGS-a2", "USGS", "EARTHQUAKE", "Seismic Magnitude 7.8 MWW", "M 7.8 - Kahramanmaras earthquake sequence", "XAA",
              "Kahramanmaras earthquake sequence", "Kahramanmaras earthquake sequence", 37.2, 37.0, "2023-02-06T01:17:00+00:00",
              tier="CATASTROPHIC"),
        _core("USGS-a3", "USGS", "EARTHQUAKE", "Seismic Magnitude 5.2 MB", "M 5.2 - northern Mid-Atlantic Ridge", "XAR",
              "Mid-Atlantic Ridge", "northern Mid-Atlantic Ridge", 15.2, -46.3, "2020-06-01T00:00:00+00:00"),
        _core("USGS-a4", "USGS", "EARTHQUAKE", "Seismic Magnitude 6.4 MWW", "M 6.4 - 10 km SW of Ridgecrest, CA", "XAA", "CA",
              "10 km SW of Ridgecrest, CA", 35.7, -117.5, "2019-07-04T17:33:00+00:00"),
        _core("USGS-a5", "USGS", "EARTHQUAKE", "Seismic Magnitude 5.1 MB", "M 5.1 - D'Entrecasteaux Islands region", "XAA",
              "D'Entrecasteaux Islands region", "D'Entrecasteaux Islands region", -9.5, 150.8, "2021-01-01T00:00:00+00:00"),
        _core("USGS-a6", "USGS", "EARTHQUAKE", "Seismic Magnitude 5.5 MWW", "M 5.5 - 50 km S of Tokyo, Japan", "JPN", "Japan",
              "50 km S of Tokyo, Japan", 35.2, 139.7, "2022-05-05T00:00:00+00:00"),
        # NOAA
        _core("NOAA-1", "NOAA_NCEI", "TORNADO", "Tornado Vortex", "Texas Tornado (Dallas)", "USA", "United States", "Texas",
              32.7, -96.8, "2023-04-02T20:00:00+00:00", tier="SEVERE", county="DALLAS"),
        _core("NOAA-2", "NOAA_NCEI", "TORNADO", "Tornado Vortex", "Kentucky Tornado (Graves)", "USA", "United States", "Kentucky",
              36.6, -88.8, "2021-12-10T21:00:00+00:00", deaths=24, inj=210, tier="CATASTROPHIC", county="GRAVES"),
        _core("NOAA-3", "NOAA_NCEI", "FLOOD", "Flash Flood", "West Virginia Flash Flood (Kanawha)", "USA", "United States",
              "West Virginia", 38.3, -81.6, "2022-07-15T03:00:00+00:00", prop=6e6, tier="SEVERE"),
        _core("NOAA-4", "NOAA_NCEI", "FLOOD", "Riverine / General Flood", "Virginia Flood (Fairfax)", "USA", "United States",
              "Virginia", 38.8, -77.3, "2022-05-20T03:00:00+00:00", prop=50e3),
        _core("NOAA-5", "NOAA_NCEI", "HAIL", "Hailstorm", "Texas Hail (Collin)", "USA", "United States", "Texas",
              33.1, -96.6, "2023-05-19T22:00:00+00:00", prop=4e8, tier="CATASTROPHIC"),
        _core("NOAA-6", "NOAA_NCEI", "SEVERE_STORM", "Convective Thunderstorm Wind", "Iowa Thunderstorm Wind (Linn)", "USA",
              "United States", "Iowa", 42.0, -91.6, "2020-08-10T17:00:00+00:00", prop=2e5, crop=3e5, tier="MODERATE"),
        _core("NOAA-7", "NOAA_NCEI", "LANDSLIDE", "Debris Flow", "California Debris Flow (Santa Barbara)", "USA",
              "United States", "California", 34.4, -119.6, "2018-01-09T12:00:00+00:00", deaths=21, inj=168, prop=6.17e8,
              tier="CATASTROPHIC"),
        _core("NOAA-8", "NOAA_NCEI", "TORNADO", "Tornado Vortex", "Oklahoma Tornado (Cleveland)", "USA", "United States",
              "Oklahoma", 35.2, -97.4, "2024-05-06T23:00:00+00:00", inj=3, tier="SEVERE"),
    ]
    quakes = [
        dict(event_id="USGS-a1", magnitude=5.0, magnitude_type="mb", focal_depth_km=10.0, alert_level="green", tsunami_flag=1),
        dict(event_id="USGS-a2", magnitude=7.8, magnitude_type="mww", focal_depth_km=10.0, alert_level="red", tsunami_flag=0),
        dict(event_id="USGS-a3", magnitude=5.2, magnitude_type="mb", focal_depth_km=10.0, alert_level=None, tsunami_flag=0),
        dict(event_id="USGS-a4", magnitude=6.4, magnitude_type="mww", focal_depth_km=10.7, alert_level="yellow", tsunami_flag=0),
        dict(event_id="USGS-a5", magnitude=5.1, magnitude_type="mb", focal_depth_km=35.0, alert_level=None, tsunami_flag=0),
        dict(event_id="USGS-a6", magnitude=5.5, magnitude_type="mww", focal_depth_km=400.0, alert_level="green", tsunami_flag=1),
    ]
    storms = [
        dict(event_id="NOAA-1", tornado_f_scale="EF0", tornado_length_miles=1.2),
        dict(event_id="NOAA-2", tornado_f_scale="EF4", tornado_length_miles=21.1),
        dict(event_id="NOAA-3", flood_cause="Heavy Rain"),
        dict(event_id="NOAA-4", flood_cause="Heavy Rain"),
        dict(event_id="NOAA-5", hail_size_inches=4.5),
        dict(event_id="NOAA-6", wind_speed_gust_knots=85.0),
        dict(event_id="NOAA-7", flood_cause="Heavy Rain"),
        dict(event_id="NOAA-8", tornado_f_scale="EF2", tornado_length_miles=8.0),
    ]
    weather = [dict(event_id="NOAA-3", temp_max_c=29.0, precipitation_mm=120.0, weather_data_source="Open-Meteo ERA5")]

    with sqlite3.connect(path) as con:
        for table, cols, rows in [
            ("dim_disaster_core", CORE_COLS, core),
            ("fact_earthquake_metrics", EQ_COLS, quakes),
            ("fact_storm_flood_metrics", STORM_COLS, storms),
            ("fact_weather_observations", WEATHER_COLS, weather),
        ]:
            con.execute(f"CREATE TABLE {table} ({', '.join(cols)})")
            con.executemany(
                f"INSERT INTO {table} VALUES ({', '.join('?' * len(cols))})",
                [[r.get(c) for c in cols] for r in rows],
            )


@pytest.fixture(scope="session")
def settings(tmp_path_factory) -> Settings:
    root = tmp_path_factory.mktemp("data")
    db = root / "database" / "natural_disasters_bda.db"
    db.parent.mkdir(parents=True)
    make_silver(db)
    return Settings(data_root=root, sqlite_path=db, gold_path=root / "lakehouse" / "gold", frontend_dist=root / "dist")


@pytest.fixture(scope="session")
def built(settings) -> dict:
    return build(settings)


@pytest.fixture(scope="session")
def store(settings, built) -> Store:
    return Store(settings)


@pytest.fixture(scope="session")
def real_store() -> Store:
    s = Settings()
    if not (s.events_path).exists():
        pytest.skip("committed gold lakehouse not present")
    return Store(s)
