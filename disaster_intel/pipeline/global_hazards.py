"""Ingest required global 2018-2024 multi-hazard datasets (Flood, Storm, Tornado, Hail, Landslide, Wildfire).

Kept required non-US sources:
* GDACS (UN / EC JRC): global floods (FL), tropical cyclones (TC), wildfires (WF)
* Dartmouth Flood Observatory (DFO / Zenodo 19288171): global floods with fatalities & cause
* NASA Global Landslide Catalog (GLC): global landslides with fatalities & triggers
* Northern Tornadoes Project (NTP_CANADA): Canadian verified tornadoes
* Integrated Canadian Hail Database (CAN_HAIL): Canadian verified hail reports
"""
from __future__ import annotations

import csv
import json
import logging
import math
import re
import shutil
import sqlite3
import time
from datetime import UTC, datetime
from pathlib import Path

import duckdb
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq
import pycountry

from .. import __version__
from ..config import REPO_ROOT, Settings, get_settings
from .build import CORE_COLUMNS, SCHEMA_VERSION, _dir_stats, _write_partitioned
from .geo import iso3_to_name, name_to_iso3
from .severity import TIERS, TIER_RANK, compute_severity

log = logging.getLogger(__name__)

_ALPHA2_MAP: dict[str, str] = {}
for _c in pycountry.countries:
    _ALPHA2_MAP[_c.alpha_2] = _c.alpha_3

_VALID_ISO3 = {c.alpha_3 for c in pycountry.countries}
_COUNTRY_FIXES = {
    "united states of america": "USA",
    "usa": "USA",
    "uk": "GBR",
    "united kingdom": "GBR",
    "russia": "RUS",
    "russian federation": "RUS",
    "korea, republic of": "KOR",
    "south korea": "KOR",
    "north korea": "PRK",
    "iran": "IRN",
    "syria": "SYR",
    "vietnam": "VNM",
    "viet nam": "VNM",
    "laos": "LAO",
    "tanzania": "TZA",
    "bolivia": "BOL",
    "venezuela": "VEN",
    "turkey": "TUR",
    "turkiye": "TUR",
    "moldova": "MDA",
    "dr congo": "COD",
    "democratic republic of the congo": "COD",
    "congo": "COG",
    "republic of the congo": "COG",
    "taiwan": "TWN",
    "palestine": "PSE",
    "ivory coast": "CIV",
    "cote d'ivoire": "CIV",
    "myanmar": "MMR",
    "burma": "MMR",
    "cape verde": "CPV",
    "cabo verde": "CPV",
    "eswatini": "SWZ",
    "swaziland": "SWZ",
    "north macedonia": "MKD",
    "czech republic": "CZE",
    "czechia": "CZE",
    "brunei": "BRN",
    "micronesia": "FSM",
    "timor-leste": "TLS",
    "east timor": "TLS",
    "china": "CHN",
    "india": "IND",
    "sol": "SOM",  # Somaliland -> Somalia ISO3
}


def _clean_iso3(code: str | None) -> str | None:
    if not code:
        return None
    c = code.strip().upper()
    if c == "SOL":
        return "SOM"
    if len(c) == 2 and c in _ALPHA2_MAP:
        return _ALPHA2_MAP[c]
    if len(c) == 3 and c in _VALID_ISO3 and not c.startswith("X"):
        return c
    return None


def _resolve_country_text(name: str | None) -> str | None:
    if not name:
        return None
    low = re.sub(r"\s+", " ", name.strip().lower())
    if not low or low in ("unknown", "ocean", "marine", "international waters"):
        return None
    if low in _COUNTRY_FIXES:
        return _COUNTRY_FIXES[low]
    iso = name_to_iso3(name)
    if iso and iso in _VALID_ISO3 and not iso.startswith("X"):
        return iso
    try:
        rec = pycountry.countries.lookup(name.strip())
        return rec.alpha_3
    except LookupError:
        return None


def _point_in_ring(lon: float, lat: float, ring: list[list[float]]) -> bool:
    inside = False
    n = len(ring)
    if n < 3:
        return False
    x1, y1 = ring[0][0], ring[0][1]
    for i in range(1, n + 1):
        x2, y2 = ring[i % n][0], ring[i % n][1]
        if ((y1 > lat) != (y2 > lat)) and (lon < (x2 - x1) * (lat - y1) / (y2 - y1 + 1e-15) + x1):
            inside = not inside
        x1, y1 = x2, y2
    return inside


class CountryLocator:
    """Fast point-in-polygon country ISO3 locator backed by Natural Earth 50m GeoJSON."""

    def __init__(self, geojson_path: Path) -> None:
        data = json.loads(geojson_path.read_text(encoding="utf-8"))
        self._polys: list[tuple[str, str, float, float, float, float, list[list[list[float]]]]] = []
        for feat in data.get("features", []):
            p = feat.get("properties") or {}
            iso = _clean_iso3(p.get("ISO_A3_EH")) or _clean_iso3(p.get("ISO_A3")) or _clean_iso3(p.get("ADM0_A3"))
            if not iso:
                continue
            cname = iso3_to_name(iso) or p.get("NAME") or iso
            geom = feat.get("geometry") or {}
            gtype = geom.get("type")
            coords = geom.get("coordinates") or []
            polygons = [coords] if gtype == "Polygon" else (coords if gtype == "MultiPolygon" else [])
            for poly in polygons:
                if not poly or not poly[0]:
                    continue
                outer = poly[0]
                xs = [pt[0] for pt in outer]
                ys = [pt[1] for pt in outer]
                self._polys.append((iso, cname, min(xs), min(ys), max(xs), max(ys), poly))

    def locate(self, lat: float, lon: float) -> tuple[str | None, str | None]:
        for iso, cname, minx, miny, maxx, maxy, rings in self._polys:
            if not (minx <= lon <= maxx and miny <= lat <= maxy):
                continue
            if _point_in_ring(lon, lat, rings[0]):
                in_hole = any(_point_in_ring(lon, lat, hole) for hole in rings[1:])
                if not in_hole:
                    return iso, cname
        return None, None


def _approx_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    return math.hypot((lat2 - lat1) * 111.0, (lon2 - lon1) * 111.0 * math.cos(math.radians((lat1 + lat2) / 2.0)))


def _parse_iso_dt(raw: str | None) -> datetime | None:
    if not raw:
        return None
    s = raw.strip().replace("Z", "+00:00")
    try:
        dt = datetime.fromisoformat(s)
        return dt.replace(tzinfo=UTC) if dt.tzinfo is None else dt.astimezone(UTC)
    except ValueError:
        for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d"):
            try:
                return datetime.strptime(s[:19], fmt).replace(tzinfo=UTC)
            except ValueError:
                continue
    return None


def _make_core(
    *,
    event_id: str,
    source_id: str,
    data_source: str,
    disaster_type: str,
    disaster_subtype: str,
    event_name: str,
    country_iso3: str | None,
    country_name: str | None,
    location_desc: str | None,
    lat: float,
    lon: float,
    start_dt: datetime,
    end_dt: datetime,
    fatalities: int = 0,
    injuries: int = 0,
    severity_floor: str = "MINOR",
    extra_driver: str | None = None,
) -> dict:
    if end_dt < start_dt:
        end_dt = start_dt
    is_marine = country_iso3 is None
    cname = country_name if not is_marine else (country_name or "Oceanic / International Waters")
    return {
        "event_id": event_id,
        "source_id": source_id,
        "data_source": data_source,
        "disaster_type": disaster_type,
        "disaster_subtype": disaster_subtype,
        "event_name": event_name[:220],
        "country_iso3": country_iso3,
        "country_name": cname,
        "state_province": None,  # Non-US events keep state_province=None so US State views stay US-only
        "county_district": None,
        "fips_code": None,
        "region": cname,
        "location_desc": (location_desc or cname)[:220],
        "is_marine": is_marine,
        "latitude": float(lat),
        "longitude": float(lon),
        "start_time_utc": start_dt,
        "end_time_utc": end_dt,
        "fatalities_direct": max(0, int(fatalities)),
        "fatalities_indirect": 0,
        "injuries_direct": max(0, int(injuries)),
        "injuries_indirect": 0,
        "property_damage_usd": 0.0,
        "crop_damage_usd": 0.0,
        "severity_tier_source": severity_floor,
        "_extra_driver": extra_driver,
    }


def integrate_global_hazards(settings: Settings | None = None, raw_dir: Path | None = None) -> dict:
    """Ingest 2018-2024 global multi-hazard sources into the Gold Parquet lakehouse."""
    settings = settings or get_settings()
    raw_dir = raw_dir or (REPO_ROOT / "data" / "global" / "raw")
    gold = settings.gold_path
    t0 = time.perf_counter()

    locator = CountryLocator(raw_dir / "ne_50m_admin_0_countries.geojson")
    con = duckdb.connect(":memory:")
    events_glob = (gold / "disaster_events" / "**" / "*.parquet").as_posix()

    # Keep all existing US + USGS events; replace any prior global rows for idempotency
    # (also purging removed sources NOAA_IBTRACS, NASA_EONET, SA_TORNADO, WIKIDATA).
    global_sources = (
        "GDACS", "DFO", "NOAA_IBTRACS", "NASA_EONET", "NASA_GLC",
        "NTP_CANADA", "CAN_HAIL", "SA_TORNADO", "WIKIDATA",
    )
    src_in = ", ".join(f"'{s}'" for s in global_sources)
    existing_core = con.execute(
        f"SELECT * FROM read_parquet('{events_glob}', hive_partitioning = true, "
        f"hive_types = {{'disaster_type': VARCHAR, 'year': SMALLINT}}) WHERE data_source NOT IN ({src_in})"
    ).df()
    existing_ids = set(existing_core["event_id"].astype(str))
    allowed_iso3 = {str(c) for c in existing_core["country_iso3"].dropna().unique()}
    log.info("Restricting global non-marine events to %d existing countries", len(allowed_iso3))

    existing_quakes = con.execute(
        f"SELECT * FROM read_parquet('{(gold / 'earthquake_metrics' / '*.parquet').as_posix()}')"
    ).df()
    existing_storms = con.execute(
        f"SELECT * FROM read_parquet('{(gold / 'storm_metrics' / '*.parquet').as_posix()}')"
    ).df()
    existing_storms = existing_storms[existing_storms["event_id"].isin(existing_ids)].copy()

    existing_wf = con.execute(
        f"SELECT * FROM read_parquet('{(gold / 'wildfire_metrics' / '*.parquet').as_posix()}')"
    ).df()
    existing_wf = existing_wf[existing_wf["event_id"].isin(existing_ids)].copy()

    existing_weather = con.execute(
        f"SELECT * FROM read_parquet('{(gold / 'weather_observations' / '*.parquet').as_posix()}')"
    ).df()
    existing_weather = existing_weather[existing_weather["event_id"].isin(existing_ids)].copy()

    new_core: list[dict] = []
    new_storms: list[dict] = []
    new_wf: list[dict] = []
    seen_ids = set(existing_ids)

    # Track non-US events for cross-source deduplication: {(iso3, dtype): [(start_dt, lat, lon, name)]}
    dedup_idx: dict[tuple[str | None, str], list[tuple[datetime, float, float, str]]] = {}

    def _is_dup(iso3: str | None, dtype: str, dt: datetime, lat: float, lon: float, km: float = 150.0, days: float = 5.0) -> bool:
        for d0, la0, lo0, _ in dedup_idx.get((iso3, dtype), []):
            if abs((dt - d0).total_seconds()) / 86400.0 <= days and _approx_km(lat, lon, la0, lo0) <= km:
                return True
        return False

    def _register(row: dict) -> bool:
        iso = row["country_iso3"]
        if iso is not None and iso not in allowed_iso3:
            return False
        seen_ids.add(row["event_id"])
        new_core.append(row)
        dedup_idx.setdefault((iso, row["disaster_type"]), []).append(
            (row["start_time_utc"], row["latitude"], row["longitude"], row["event_name"].lower())
        )
        return True

    # ------------------------------------------------------------------ 1. DFO Global Flood Records
    with sqlite3.connect(raw_dir / "Global_Flood_Records.gpkg") as gcon:
        dfo_rows = gcon.execute(
            """
            SELECT c.ReportNumber, c.Country, c.SubdivisionName, c.Area, c.BeginDate, c.EndDate,
                   c.NumberOfFatalities, c.MainCause, c.Severity,
                   (r.minx + r.maxx) / 2.0 AS lon, (r.miny + r.maxy) / 2.0 AS lat
            FROM combined_floods c
            JOIN rtree_combined_floods_geom r ON r.id = c.fid
            WHERE c.BeginDate >= '2018-01-01' AND c.BeginDate < '2025-01-01'
            """
        ).fetchall()

    for rep, country_str, subdiv, area_s, bdate, edate, fat_s, cause, sev_s, lon, lat in dfo_rows:
        if lat is None or lon is None or not (-90 <= lat <= 90 and -180 <= lon <= 180):
            continue
        start_dt = _parse_iso_dt(bdate)
        if not start_dt or not (2018 <= start_dt.year <= 2024):
            continue
        end_dt = _parse_iso_dt(edate) or start_dt
        iso = _resolve_country_text(country_str)
        if iso is None:
            iso, _ = locator.locate(lat, lon)
        if iso == "USA":
            continue  # US covered by NOAA NCEI
        cname = iso3_to_name(iso) if iso else None
        eid = f"DFO-{rep}"
        if eid in seen_ids:
            continue
        try:
            fat = max(0, int(float(fat_s or 0)))
        except ValueError:
            fat = 0
        sev_num = float(sev_s) if sev_s else 1.0
        sev_floor = "SEVERE" if sev_num >= 2.0 else "MODERATE" if sev_num >= 1.5 else "MINOR"
        cause_clean = (cause or "Heavy rain").strip()
        loc_desc = f"{subdiv}, {cname}" if subdiv and cname else (cname or country_str)
        row = _make_core(
            event_id=eid, source_id=str(rep), data_source="DFO", disaster_type="FLOOD",
            disaster_subtype=f"Flood ({cause_clean})",
            event_name=f"{cname or 'Flood'} Flood ({cause_clean})",
            country_iso3=iso, country_name=cname, location_desc=loc_desc,
            lat=lat, lon=lon, start_dt=start_dt, end_dt=end_dt, fatalities=fat,
            severity_floor=sev_floor, extra_driver=f"dfo_sev={sev_num:g}" if sev_num >= 1.5 else None,
        )
        if _register(row):
            new_storms.append({
                "event_id": eid, "tornado_f_scale": None, "tornado_length_miles": None, "tornado_width_yards": None,
                "wind_speed_gust_knots": None, "hail_size_inches": None, "flood_cause": cause_clean,
                "track_begin_lat": None, "track_begin_lon": None, "track_end_lat": None, "track_end_lon": None,
            })

    # ------------------------------------------------------------------ 2. GDACS (FL, TC, WF)
    gdacs_feats = json.loads((raw_dir / "gdacs_2018_2024.json").read_text(encoding="utf-8"))
    for feat in gdacs_feats:
        p = feat.get("properties") or {}
        coords = (feat.get("geometry") or {}).get("coordinates") or []
        if len(coords) < 2:
            continue
        lon, lat = float(coords[0]), float(coords[1])
        if not (-90 <= lat <= 90 and -180 <= lon <= 180):
            continue
        et = p.get("eventtype")
        dtype = {"FL": "FLOOD", "TC": "SEVERE_STORM", "WF": "WILDFIRE"}.get(et)
        if not dtype:
            continue
        start_dt = _parse_iso_dt(p.get("fromdate"))
        if not start_dt or not (2018 <= start_dt.year <= 2024):
            continue
        end_dt = _parse_iso_dt(p.get("todate")) or start_dt
        iso = _clean_iso3(p.get("iso3")) or _resolve_country_text(p.get("country"))
        if iso is None:
            iso, _ = locator.locate(lat, lon)
        if iso == "USA":
            continue
        if _is_dup(iso, dtype, start_dt, lat, lon, km=180.0, days=5.0):
            continue
        eid = f"GDACS-{et}-{p.get('eventid')}"
        if eid in seen_ids:
            continue
        cname = iso3_to_name(iso) if iso else None
        alert = (p.get("alertlevel") or "Green").strip()
        sev_floor = "CATASTROPHIC" if alert == "Red" else "SEVERE" if alert == "Orange" else "MINOR"
        sev_data = p.get("severitydata") or {}
        sev_val = sev_data.get("severity")
        sev_unit = (sev_data.get("severityunit") or "").lower()
        name = (p.get("name") or p.get("eventname") or f"{dtype.title()} ({cname or 'Global'})").strip()
        subtype = "Tropical Cyclone" if et == "TC" else ("Flood" if et == "FL" else "Wildfire")
        row = _make_core(
            event_id=eid, source_id=f"{et}-{p.get('eventid')}", data_source="GDACS", disaster_type=dtype,
            disaster_subtype=subtype, event_name=name,
            country_iso3=iso, country_name=cname, location_desc=p.get("country") or cname,
            lat=lat, lon=lon, start_dt=start_dt, end_dt=end_dt,
            severity_floor=sev_floor, extra_driver=f"gdacs={alert}" if alert != "Green" else None,
        )
        if not _register(row):
            continue
        if et == "TC":
            wind_kt = round(float(sev_val) * 0.539957, 1) if (sev_val and "km" in sev_unit) else None
            new_storms.append({
                "event_id": eid, "tornado_f_scale": None, "tornado_length_miles": None, "tornado_width_yards": None,
                "wind_speed_gust_knots": wind_kt, "hail_size_inches": None, "flood_cause": None,
                "track_begin_lat": lat, "track_begin_lon": lon, "track_end_lat": lat, "track_end_lon": lon,
            })
        elif et == "FL":
            new_storms.append({
                "event_id": eid, "tornado_f_scale": None, "tornado_length_miles": None, "tornado_width_yards": None,
                "wind_speed_gust_knots": None, "hail_size_inches": None, "flood_cause": "Heavy Rain / Riverine",
                "track_begin_lat": None, "track_begin_lon": None, "track_end_lat": None, "track_end_lon": None,
            })
        elif et == "WF":
            acres = round(float(sev_val) * 2.47105, 1) if (sev_val and sev_unit == "ha" and float(sev_val) > 0) else None
            new_wf.append({
                "event_id": eid, "acres_burned": acres, "discovery_acres": None, "fire_cause": "Unknown",
                "fuel_model": None, "fire_behavior": f"GDACS {alert}", "percent_contained": None,
                "estimated_cost_usd": None, "personnel_count": None, "fire_weather_risk_score": None, "risk_tier": None,
            })

    # ------------------------------------------------------------------ 3. NASA Global Landslide Catalog (GLC)
    glc_rows = json.loads((raw_dir / "glc_landslides_2018_2024.json").read_text(encoding="utf-8"))
    for r in glc_rows:
        lat, lon = r.get("latitude"), r.get("longitude")
        if lat is None or lon is None or not (-90 <= lat <= 90 and -180 <= lon <= 180):
            continue
        ms = r.get("event_date")
        if ms is None:
            continue
        start_dt = datetime.fromtimestamp(ms / 1000.0, tz=UTC)
        if not (2018 <= start_dt.year <= 2024):
            continue
        iso = _clean_iso3(r.get("country_co")) or _resolve_country_text(r.get("country_na"))
        if iso is None:
            iso, _ = locator.locate(float(lat), float(lon))
        if iso == "USA":
            continue
        eid = f"GLC-{r.get('event_id') or r.get('FID')}"
        if eid in seen_ids:
            continue
        cname = iso3_to_name(iso) if iso else None
        fat = int(r.get("fatality_c") or 0)
        inj = int(r.get("injury_cou") or 0)
        ltype = (r.get("landslide_") or "landslide").strip().title()
        trig = (r.get("landslide1") or "unknown").strip()
        admin = (r.get("admin_divi") or "").strip()
        title = (r.get("event_titl") or f"{ltype} in {cname or 'Global'}").strip()
        row = _make_core(
            event_id=eid, source_id=str(r.get("event_id") or r.get("FID")), data_source="NASA_GLC",
            disaster_type="LANDSLIDE", disaster_subtype=f"{ltype} ({trig})", event_name=title,
            country_iso3=iso, country_name=cname, location_desc=f"{admin}, {cname}" if admin and cname else cname,
            lat=float(lat), lon=float(lon), start_dt=start_dt, end_dt=start_dt, fatalities=fat, injuries=inj,
        )
        _register(row)

    # ------------------------------------------------------------------ 4. Canada Northern Tornadoes Project (NTP)
    ntp_rows = json.loads((raw_dir / "ntp_canada_2018_2023.json").read_text(encoding="utf-8"))
    for r in ntp_rows:
        lat, lon = r.get("_lat"), r.get("_lon")
        if lat is None or lon is None or not (-90 <= lat <= 90 and -180 <= lon <= 180):
            continue
        ms = r.get("F_date")
        if ms is None:
            continue
        start_dt = datetime.fromtimestamp(ms / 1000.0, tz=UTC)
        if not (2018 <= start_dt.year <= 2024):
            continue
        eid = f"NTP-{r.get('objectid')}"
        if eid in seen_ids:
            continue
        prov = (r.get("province") or "").strip()
        name = (r.get("event_name") or f"Canada Tornado ({prov})").strip()
        ef_raw = (r.get("EFDOD") or r.get("damage") or "").strip().upper()
        ef_m = re.search(r"\b(EF[0-5])\b", ef_raw)
        ef_scale = ef_m.group(1) if ef_m else None
        len_km = float(r["track_length"]) if r.get("track_length") is not None else None
        wid_m = float(r["max_path_width"]) if r.get("max_path_width") is not None else None
        wind_kmh = float(r["max_wind_speed"]) if r.get("max_wind_speed") is not None else None
        row = _make_core(
            event_id=eid, source_id=str(r.get("objectid")), data_source="NTP_CANADA",
            disaster_type="TORNADO", disaster_subtype="Tornado Vortex",
            event_name=f"{name} Tornado ({prov})" if prov else f"{name} Tornado",
            country_iso3="CAN", country_name="Canada", location_desc=f"{prov}, Canada" if prov else "Canada",
            lat=float(lat), lon=float(lon), start_dt=start_dt, end_dt=start_dt,
        )
        if _register(row):
            new_storms.append({
                "event_id": eid,
                "tornado_f_scale": ef_scale,
                "tornado_length_miles": round(len_km * 0.621371, 2) if len_km is not None else None,
                "tornado_width_yards": round(wid_m * 1.09361, 1) if wid_m is not None else None,
                "wind_speed_gust_knots": round(wind_kmh * 0.539957, 1) if wind_kmh is not None else None,
                "hail_size_inches": None, "flood_cause": None,
                "track_begin_lat": float(lat), "track_begin_lon": float(lon),
                "track_end_lat": float(lat), "track_end_lon": float(lon),
            })

    # ------------------------------------------------------------------ 5. Integrated Canadian Hail Database
    can_hail_path = raw_dir / "canadian_hail_2005_2023.csv"
    if can_hail_path.exists():
        with can_hail_path.open(encoding="utf-8-sig", errors="replace") as f:
            for idx, r in enumerate(csv.DictReader(f)):
                yr_s = (r.get("Year") or "").strip()
                if not yr_s.isdigit() or not (2018 <= int(yr_s) <= 2024):
                    continue
                try:
                    lat = float(r["Latitude"])
                    lon = float(r["Longitude"])
                except (ValueError, KeyError):
                    continue
                if not (-90 <= lat <= 90 and -180 <= lon <= 180):
                    continue
                dt = _parse_iso_dt(r.get("Start Time"))
                if not dt or not (2018 <= dt.year <= 2024):
                    continue
                eid = f"CANHAIL-{yr_s}-{idx}"
                if eid in seen_ids:
                    continue
                prov = (r.get("Province Code") or "").strip()
                mm_s = (r.get("Hail Diameter (mm)") or "").strip()
                try:
                    hail_in = round(float(mm_s) / 25.4, 2) if mm_s else None
                except ValueError:
                    hail_in = None
                row = _make_core(
                    event_id=eid, source_id=str(idx), data_source="CAN_HAIL",
                    disaster_type="HAIL", disaster_subtype="Hailstorm",
                    event_name=f"Canada Hail ({prov})" if prov else "Canada Hail",
                    country_iso3="CAN", country_name="Canada",
                    location_desc=f"{prov}, Canada" if prov else "Canada",
                    lat=lat, lon=lon, start_dt=dt, end_dt=dt,
                )
                if _register(row):
                    new_storms.append({
                        "event_id": eid, "tornado_f_scale": None, "tornado_length_miles": None, "tornado_width_yards": None,
                        "wind_speed_gust_knots": None, "hail_size_inches": hail_in, "flood_cause": None,
                        "track_begin_lat": lat, "track_begin_lon": lon, "track_end_lat": lat, "track_end_lon": lon,
                    })

    log.info(
        "Global events added: %d core (%d storm_metrics, %d wildfire_metrics)",
        len(new_core), len(new_storms), len(new_wf),
    )

    # ------------------------------------------------------------------ 7. Compute severity & merge Gold tables
    g_core = pd.DataFrame(new_core)
    g_storms = pd.DataFrame(new_storms) if new_storms else pd.DataFrame(columns=existing_storms.columns)
    g_wf = pd.DataFrame(new_wf) if new_wf else pd.DataFrame(columns=existing_wf.columns)

    g_core["year"] = g_core["start_time_utc"].dt.year.astype("int16")
    g_core["month"] = g_core["start_time_utc"].dt.month.astype("int16")
    g_core["day"] = g_core["start_time_utc"].dt.day.astype("int16")
    g_core["day_of_year"] = g_core["start_time_utc"].dt.day_of_year.astype("int16")
    g_core["duration_hours"] = ((g_core["end_time_utc"] - g_core["start_time_utc"]).dt.total_seconds() / 3600.0).clip(lower=0.0).astype("float64")
    for c in ("fatalities_direct", "fatalities_indirect", "injuries_direct", "injuries_indirect"):
        g_core[c] = g_core[c].fillna(0).astype("int32")
    for c in ("property_damage_usd", "crop_damage_usd"):
        g_core[c] = g_core[c].fillna(0.0).astype("float64")
    g_core["total_economic_loss_usd"] = (g_core["property_damage_usd"] + g_core["crop_damage_usd"]).astype("float64")

    g_core = compute_severity(
        g_core,
        pd.DataFrame(columns=["event_id", "magnitude", "alert_level"]),
        g_storms,
        g_wf,
    )
    # Apply external alert floor (GDACS Orange/Red, DFO Sev 2, IBTrACS Cat3+)
    floors = g_core["severity_tier_source"].map(TIER_RANK).fillna(0).to_numpy()
    computed = g_core["severity_tier"].map(TIER_RANK).fillna(0).to_numpy()
    final_rank = [max(int(a), int(b)) for a, b in zip(computed, floors, strict=True)]
    g_core["severity_tier"] = [TIERS[r] for r in final_rank]
    drivers_out = []
    for drv, ext, c_r, f_r in zip(g_core["severity_drivers"], g_core["_extra_driver"], computed, floors, strict=True):
        if ext and f_r >= c_r:
            drivers_out.append(ext if drv == "baseline" else f"{drv};{ext}")
        else:
            drivers_out.append(drv)
    g_core["severity_drivers"] = drivers_out
    g_core["fatalities_total"] = g_core["fatalities_total"].astype("int32")
    g_core["injuries_total"] = g_core["injuries_total"].astype("int32")
    g_core["is_marine"] = g_core["is_marine"].astype(bool)
    g_core = g_core[CORE_COLUMNS]

    for col in ("start_time_utc", "end_time_utc"):
        existing_core[col] = pd.to_datetime(existing_core[col], utc=True)
    existing_core["year"] = existing_core["year"].astype("int16")

    full_core = pd.concat([existing_core[CORE_COLUMNS], g_core], ignore_index=True)
    full_core = full_core.sort_values(["disaster_type", "start_time_utc", "event_id"], kind="stable")
    full_storms = pd.concat([existing_storms, g_storms], ignore_index=True)
    full_wf = pd.concat([existing_wf, g_wf], ignore_index=True)
    full_wf["personnel_count"] = full_wf["personnel_count"].astype("Int32")

    assert not full_core["event_id"].duplicated().any(), "duplicate event_id"
    assert not full_storms["event_id"].duplicated().any(), "duplicate storm_metrics"
    assert not full_wf["event_id"].duplicated().any(), "duplicate wildfire_metrics"

    stage = gold.with_name(gold.name + ".__global_staging__")
    if stage.exists():
        shutil.rmtree(stage)
    stage.mkdir(parents=True)

    _write_partitioned(full_core, stage / "disaster_events")
    for name, df in [
        ("earthquake_metrics", existing_quakes),
        ("storm_metrics", full_storms),
        ("wildfire_metrics", full_wf),
        ("weather_observations", existing_weather),
    ]:
        (stage / name).mkdir()
        pq.write_table(pa.Table.from_pandas(df, preserve_index=False), stage / name / "part-0.parquet", compression="zstd")

    old_manifest = json.loads((gold / "manifest.json").read_text(encoding="utf-8")) if (gold / "manifest.json").exists() else {}
    tables = {}
    for name, df in [
        ("disaster_events", full_core),
        ("earthquake_metrics", existing_quakes),
        ("storm_metrics", full_storms),
        ("wildfire_metrics", full_wf),
        ("weather_observations", existing_weather),
    ]:
        n_files, n_bytes = _dir_stats(stage / name)
        tables[name] = {"rows": len(df), "files": n_files, "bytes": n_bytes}

    manifest = {
        "schema_version": SCHEMA_VERSION,
        "builder_version": __version__,
        "built_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "source": old_manifest.get("source"),
        "global_sources": [
            "USGS (Earthquakes, 130 countries)",
            "NOAA_NCEI (US Storms/Floods/Tornadoes/Hail/Landslides/Wildfires)",
            "NIFC_WFIGS (US Wildfires)",
            "GDACS (Global Floods/Cyclones/Wildfires)",
            "DFO (Global Flood Archive)",
            "NASA_GLC (Global Landslides)",
            "NTP_CANADA (Canadian Tornadoes)",
            "CAN_HAIL (Integrated Canadian Hail DB)",
        ],
        "tables": tables,
        "partitions": (
            full_core.groupby(["disaster_type", "year"]).size().rename("rows").reset_index().to_dict("records")
        ),
        "build_seconds": round(time.perf_counter() - t0, 2),
    }
    (stage / "manifest.json").write_text(json.dumps(manifest, indent=2, default=int), encoding="utf-8")

    backup = gold.with_name(gold.name + ".__global_previous__")
    if backup.exists():
        shutil.rmtree(backup)
    gold.rename(backup)
    stage.rename(gold)
    shutil.rmtree(backup)
    con.close()
    return manifest


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    res = integrate_global_hazards()
    print(json.dumps(res["tables"], indent=2))
