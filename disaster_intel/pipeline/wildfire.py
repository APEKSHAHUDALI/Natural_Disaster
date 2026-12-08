"""Ingest NIFC WFIGS + NOAA NCEI Wildfires + Open-Meteo ERA5 weather into the Gold lakehouse."""
from __future__ import annotations

import csv
import gzip
import json
import logging
import re
import shutil
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

from .. import __version__
from ..config import REPO_ROOT, Settings, get_settings
from .build import CORE_COLUMNS, SCHEMA_VERSION, _dir_stats, _write_partitioned
from .geo import US_STATE_NAMES, US_STATES
from .severity import compute_severity

log = logging.getLogger(__name__)

_USD_RE = re.compile(r"^\s*([0-9]+(?:\.[0-9]+)?)\s*([KMB])?\s*$", re.IGNORECASE)
_TZ_OFFSET_RE = re.compile(r"([+-]?\d+)")


def _parse_usd(raw: str | None) -> float:
    if not raw:
        return 0.0
    m = _USD_RE.match(raw)
    if not m:
        return 0.0
    mult = {"K": 1e3, "M": 1e6, "B": 1e9}.get((m.group(2) or "").upper(), 1.0)
    return float(m.group(1)) * mult


def _parse_noaa_dt(raw: str | None, tz_str: str | None) -> datetime | None:
    if not raw:
        return None
    try:
        dt = datetime.strptime(raw.strip(), "%d-%b-%y %H:%M:%S")
    except ValueError:
        return None
    offset_h = 0
    if tz_str:
        m = _TZ_OFFSET_RE.search(tz_str)
        if m:
            offset_h = int(m.group(1))
    # NOAA local time + (-offset_h) = UTC (e.g., CST-6 -> +6h to UTC)
    return (dt - timedelta(hours=offset_h)).replace(tzinfo=UTC)


def _clamp(v: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, v))


def compute_fire_weather_risk(
    temp_max_c: float | None,
    rh_min_pct: float | None,
    wind_gust_max_kmh: float | None,
    precip_mm: float | None,
) -> tuple[float | None, str | None]:
    """Compute a 0–100 composite Fire Weather Risk Score from ERA5 daily metrics."""
    if temp_max_c is None or rh_min_pct is None or wind_gust_max_kmh is None:
        return None, None
    p = 0.0 if precip_mm is None else float(precip_mm)
    t_factor = _clamp((float(temp_max_c) - 5.0) / 35.0, 0.0, 1.0)
    rh_factor = _clamp((80.0 - float(rh_min_pct)) / 70.0, 0.0, 1.0)
    w_factor = _clamp((float(wind_gust_max_kmh) - 10.0) / 80.0, 0.0, 1.0)
    p_factor = 1.0 if p < 1.0 else _clamp(1.0 - p / 15.0, 0.0, 1.0)
    score = round(25.0 * t_factor + 35.0 * rh_factor + 25.0 * w_factor + 15.0 * p_factor, 1)
    tier = "EXTREME" if score >= 75 else "HIGH" if score >= 55 else "MODERATE" if score >= 35 else "LOW"
    return score, tier


def _load_centroids(con: duckdb.DuckDBPyConnection, events_glob: str) -> tuple[dict[tuple[str, str], tuple[float, float]], dict[str, tuple[float, float]]]:
    county_rows = con.execute(
        f"""
        SELECT state_province, county_district, AVG(latitude), AVG(longitude)
        FROM read_parquet('{events_glob}', hive_partitioning = true)
        WHERE country_iso3 = 'USA' AND state_province IS NOT NULL AND county_district IS NOT NULL
        GROUP BY 1, 2
        """
    ).fetchall()
    county_map = {(s.upper(), c.upper()): (float(la), float(lo)) for s, c, la, lo in county_rows}
    state_rows = con.execute(
        f"""
        SELECT state_province, AVG(latitude), AVG(longitude)
        FROM read_parquet('{events_glob}', hive_partitioning = true)
        WHERE country_iso3 = 'USA' AND state_province IS NOT NULL
        GROUP BY 1
        """
    ).fetchall()
    state_map = {s.upper(): (float(la), float(lo)) for s, la, lo in state_rows}
    return county_map, state_map


def _resolve_noaa_coords(
    state: str,
    cz_name: str,
    county_map: dict[tuple[str, str], tuple[float, float]],
    state_map: dict[str, tuple[float, float]],
) -> tuple[float, float] | None:
    st_u = state.upper()
    cz_u = cz_name.upper().strip()
    if (st_u, cz_u) in county_map:
        return county_map[(st_u, cz_u)]
    cleaned = re.sub(r"\b(NORTHERN|SOUTHERN|EASTERN|WESTERN|CENTRAL|UPPER|LOWER|NORTHEAST|NORTHWEST|SOUTHEAST|SOUTHWEST|COUNTY|ZONE|VALLEY|MOUNTAINS|COAST|BASIN)\b", " ", cz_u)
    tokens = [t for t in re.split(r"[^A-Z]+", cleaned) if len(t) >= 4]
    for tok in tokens:
        for (s_k, c_k), coords in county_map.items():
            if s_k == st_u and tok in c_k:
                return coords
    return state_map.get(st_u)


def _load_noaa_wildfires(
    raw_dir: Path,
    county_map: dict[tuple[str, str], tuple[float, float]],
    state_map: dict[str, tuple[float, float]],
) -> list[dict]:
    records = []
    for p in sorted(raw_dir.glob("StormEvents_details*.csv.gz")):
        with gzip.open(p, "rt", encoding="utf-8", errors="replace") as f:
            for r in csv.DictReader(f):
                if (r.get("EVENT_TYPE") or "").strip().lower() != "wildfire":
                    continue
                state_raw = (r.get("STATE") or "").strip()
                state = US_STATE_NAMES.get(state_raw.lower(), state_raw.title())
                cz = (r.get("CZ_NAME") or "").strip().title()
                start_dt = _parse_noaa_dt(r.get("BEGIN_DATE_TIME"), r.get("CZ_TIMEZONE"))
                if start_dt is None:
                    continue
                end_dt = _parse_noaa_dt(r.get("END_DATE_TIME"), r.get("CZ_TIMEZONE")) or start_dt
                if end_dt < start_dt:
                    end_dt = start_dt
                coords = None
                if r.get("BEGIN_LAT") and r.get("BEGIN_LON"):
                    try:
                        coords = (float(r["BEGIN_LAT"]), float(r["BEGIN_LON"]))
                    except ValueError:
                        coords = None
                if coords is None:
                    coords = _resolve_noaa_coords(state, cz, county_map, state_map)
                if coords is None or not (-90 <= coords[0] <= 90 and -180 <= coords[1] <= 180):
                    continue
                prop = _parse_usd(r.get("DAMAGE_PROPERTY"))
                crop = _parse_usd(r.get("DAMAGE_CROPS"))
                narrative = f"{r.get('EPISODE_NARRATIVE') or ''} {r.get('EVENT_NARRATIVE') or ''}".lower()
                records.append({
                    "event_id": f"NOAA-{r['EVENT_ID'].strip()}",
                    "source_id": r["EVENT_ID"].strip(),
                    "state": state,
                    "cz": cz,
                    "fips": (r.get("STATE_FIPS") or "").zfill(2) + (r.get("CZ_FIPS") or "").zfill(3),
                    "lat": coords[0],
                    "lon": coords[1],
                    "start": start_dt,
                    "end": end_dt,
                    "deaths_d": int(r.get("DEATHS_DIRECT") or 0),
                    "deaths_i": int(r.get("DEATHS_INDIRECT") or 0),
                    "inj_d": int(r.get("INJURIES_DIRECT") or 0),
                    "inj_i": int(r.get("INJURIES_INDIRECT") or 0),
                    "prop": prop,
                    "crop": crop,
                    "narrative": narrative,
                })
    return records


def integrate_wildfires(settings: Settings | None = None, raw_dir: Path | None = None) -> dict:
    """Merge extracted NIFC + NOAA wildfires + ERA5 weather into the Gold Parquet lakehouse."""
    settings = settings or get_settings()
    raw_dir = raw_dir or (REPO_ROOT / "data" / "wildfire" / "raw")
    gold = settings.gold_path
    t0 = time.perf_counter()

    con = duckdb.connect(":memory:")
    events_glob = (gold / "disaster_events" / "**" / "*.parquet").as_posix()
    county_map, state_map = _load_centroids(con, events_glob)

    # 1. Load existing non-wildfire Gold tables.
    existing_core = con.execute(
        f"SELECT * FROM read_parquet('{events_glob}', hive_partitioning = true, "
        "hive_types = {'disaster_type': VARCHAR, 'year': SMALLINT}) WHERE disaster_type <> 'WILDFIRE'"
    ).df()
    existing_quakes = con.execute(
        f"SELECT * FROM read_parquet('{(gold / 'earthquake_metrics' / '*.parquet').as_posix()}')"
    ).df()
    existing_storms = con.execute(
        f"SELECT * FROM read_parquet('{(gold / 'storm_metrics' / '*.parquet').as_posix()}')"
    ).df()
    existing_weather = con.execute(
        f"SELECT * FROM read_parquet('{(gold / 'weather_observations' / '*.parquet').as_posix()}')"
    ).df()
    existing_ids = set(existing_core["event_id"].astype(str))
    existing_weather = existing_weather[existing_weather["event_id"].isin(existing_ids)].copy()

    # 2. Load raw NOAA + NIFC + ERA5 datasets.
    noaa_wf = _load_noaa_wildfires(raw_dir, county_map, state_map)
    nifc_raw = json.loads((raw_dir / "nifc_wf_100plus_2018_2024.json").read_text(encoding="utf-8"))
    era5_path = raw_dir / "era5_grid_150.json"
    era5_cache = json.loads(era5_path.read_text(encoding="utf-8")) if era5_path.exists() else {}

    # Build quick date index for ERA5 lookup: {(lat_r, lon_r): {date_str: idx}}
    era5_dates: dict[tuple[float, float], dict[str, int]] = {}
    for k, daily in era5_cache.items():
        if not daily or not daily.get("time"):
            continue
        la_s, lo_s = k.split(",")
        era5_dates[(float(la_s), float(lo_s))] = {d: i for i, d in enumerate(daily["time"])}

    # 3. Normalize NIFC fires.
    nifc_fires: list[dict] = []
    seen_nifc: set[str] = set()
    for r in nifc_raw:
        lat, lon = r.get("InitialLatitude"), r.get("InitialLongitude")
        if lat is None or lon is None or not (-90 <= lat <= 90 and -180 <= lon <= 180):
            continue
        disc_ms = r.get("FireDiscoveryDateTime")
        if disc_ms is None:
            continue
        start_dt = datetime.fromtimestamp(disc_ms / 1000.0, tz=UTC)
        if not (2018 <= start_dt.year <= 2024):
            continue
        end_dt = start_dt
        for field_name in ("ContainmentDateTime", "ControlDateTime", "FireOutDateTime"):
            val = r.get(field_name)
            if val is not None:
                cand = datetime.fromtimestamp(val / 1000.0, tz=UTC)
                if cand >= start_dt:
                    end_dt = cand
                    break

        irwin = (r.get("IrwinID") or "").strip("{}").strip()
        src_id = irwin or str(r.get("OBJECTID"))
        eid = f"NIFC-{src_id}"
        if eid in seen_nifc or eid in existing_ids:
            continue
        seen_nifc.add(eid)

        state_code = (r.get("POOState") or "").replace("US-", "").strip().upper()
        state = US_STATES.get(state_code)
        if not state:
            continue
        county = (r.get("POOCounty") or "").strip().title() or None
        name_clean = (r.get("IncidentName") or "Unnamed").strip().title()
        cause = (r.get("FireCause") or "Unknown").strip()
        subtype = (
            "Lightning / Natural Wildfire" if cause == "Natural"
            else "Human-Caused Wildfire" if cause == "Human"
            else "Wildfire"
        )
        acres = max(float(r.get("FinalAcres") or 0), float(r.get("IncidentSize") or 0), float(r.get("DiscoveryAcres") or 0))
        cost = r.get("EstimatedFinalCost") or r.get("EstimatedCostToDate")
        nifc_fires.append({
            "event_id": eid,
            "source_id": src_id,
            "data_source": "NIFC_WFIGS",
            "disaster_type": "WILDFIRE",
            "disaster_subtype": subtype,
            "event_name": f"{name_clean} Fire ({state_code})",
            "raw_name": name_clean.lower(),
            "country_iso3": "USA",
            "country_name": "United States",
            "state_province": state,
            "county_district": county,
            "fips_code": r.get("POOFips"),
            "region": state,
            "location_desc": f"{county}, {state}" if county else state,
            "is_marine": False,
            "latitude": float(lat),
            "longitude": float(lon),
            "start_time_utc": start_dt,
            "end_time_utc": end_dt,
            "fatalities_direct": 0,
            "fatalities_indirect": 0,
            "injuries_direct": 0,
            "injuries_indirect": 0,
            "property_damage_usd": 0.0,
            "crop_damage_usd": 0.0,
            "acres_burned": acres,
            "discovery_acres": float(r.get("DiscoveryAcres") or 0) if r.get("DiscoveryAcres") is not None else None,
            "fire_cause": cause,
            "fuel_model": r.get("PrimaryFuelModel") or r.get("PredominantFuelGroup"),
            "fire_behavior": r.get("FireBehaviorGeneral"),
            "percent_contained": float(r["PercentContained"]) if r.get("PercentContained") is not None else None,
            "estimated_cost_usd": float(cost) if cost is not None and float(cost) >= 0 else None,
            "personnel_count": int(r["TotalIncidentPersonnel"]) if r.get("TotalIncidentPersonnel") is not None else None,
        })

    # Index NIFC fires by state for NOAA deduplication & impact enrichment.
    by_state: dict[str, list[dict]] = {}
    for f in nifc_fires:
        by_state.setdefault(f["state_province"], []).append(f)

    unmatched_noaa: list[dict] = []
    merged_noaa = 0
    for nr in noaa_wf:
        cands = by_state.get(nr["state"], [])
        best = None
        best_score = 0
        for f in cands:
            day_diff = abs((f["start_time_utc"] - nr["start"]).total_seconds()) / 86400.0
            if day_diff > 7.0:
                continue
            score = 0
            name_tokens = [tok for tok in re.split(r"[^a-z]+", f["raw_name"]) if len(tok) >= 4]
            if any(tok in nr["narrative"] for tok in name_tokens):
                score += 3
            if f["county_district"] and f["county_district"].lower() in nr["cz"].lower():
                score += 2
            if day_diff <= 2.0:
                score += 1
            if score >= 3 and score > best_score:
                best = f
                best_score = score
        if best is not None:
            best["fatalities_direct"] += nr["deaths_d"]
            best["fatalities_indirect"] += nr["deaths_i"]
            best["injuries_direct"] += nr["inj_d"]
            best["injuries_indirect"] += nr["inj_i"]
            best["property_damage_usd"] += nr["prop"]
            best["crop_damage_usd"] += nr["crop"]
            merged_noaa += 1
        else:
            unmatched_noaa.append(nr)

    # Convert unmatched NOAA wildfires into unified records.
    all_wf: list[dict] = list(nifc_fires)
    for nr in unmatched_noaa:
        if nr["event_id"] in existing_ids:
            continue
        state_abbr = next((k for k, v in US_STATES.items() if v == nr["state"]), "US")
        all_wf.append({
            "event_id": nr["event_id"],
            "source_id": nr["source_id"],
            "data_source": "NOAA_NCEI",
            "disaster_type": "WILDFIRE",
            "disaster_subtype": "Wildfire",
            "event_name": f"{nr['state']} Wildfire ({nr['cz'] or state_abbr})",
            "country_iso3": "USA",
            "country_name": "United States",
            "state_province": nr["state"],
            "county_district": nr["cz"] or None,
            "fips_code": nr["fips"],
            "region": nr["state"],
            "location_desc": f"{nr['cz']}, {nr['state']}" if nr["cz"] else nr["state"],
            "is_marine": False,
            "latitude": nr["lat"],
            "longitude": nr["lon"],
            "start_time_utc": nr["start"],
            "end_time_utc": nr["end"],
            "fatalities_direct": nr["deaths_d"],
            "fatalities_indirect": nr["deaths_i"],
            "injuries_direct": nr["inj_d"],
            "injuries_indirect": nr["inj_i"],
            "property_damage_usd": nr["prop"],
            "crop_damage_usd": nr["crop"],
            "acres_burned": None,
            "discovery_acres": None,
            "fire_cause": "Unknown",
            "fuel_model": None,
            "fire_behavior": None,
            "percent_contained": None,
            "estimated_cost_usd": None,
            "personnel_count": None,
        })

    log.info("Wildfires prepared: %d NIFC (%d NOAA merged) + %d unmatched NOAA = %d total",
             len(nifc_fires), merged_noaa, len(unmatched_noaa), len(all_wf))

    # 4. Attach ERA5 weather & Fire Weather Risk Score.
    wf_weather_rows: list[dict] = []
    wf_metric_rows: list[dict] = []
    for f in all_wf:
        cell = (round(f["latitude"], 0), round(f["longitude"], 0))
        d_str = f["start_time_utc"].strftime("%Y-%m-%d")
        idx = era5_dates.get(cell, {}).get(d_str)
        risk_score, risk_tier = None, None
        if idx is not None:
            daily = era5_cache[f"{cell[0]},{cell[1]}"]
            tmax = daily["temperature_2m_max"][idx]
            tmin = daily["temperature_2m_min"][idx]
            tmean = daily["temperature_2m_mean"][idx]
            precip = daily["precipitation_sum"][idx]
            wspd = daily["wind_speed_10m_max"][idx]
            wgst = daily["wind_gusts_10m_max"][idx]
            wdir = daily["wind_direction_10m_dominant"][idx]
            srad = daily["shortwave_radiation_sum"][idx]
            rhmax = daily["relative_humidity_2m_max"][idx]
            rhmin = daily["relative_humidity_2m_min"][idx]
            wf_weather_rows.append({
                "event_id": f["event_id"],
                "temp_max_c": float(tmax) if tmax is not None else None,
                "temp_min_c": float(tmin) if tmin is not None else None,
                "temp_mean_c": float(tmean) if tmean is not None else None,
                "precipitation_mm": float(precip) if precip is not None else None,
                "wind_speed_max_kmh": float(wspd) if wspd is not None else None,
                "wind_gust_max_kmh": float(wgst) if wgst is not None else None,
                "wind_direction_dominant_deg": float(wdir) if wdir is not None else None,
                "solar_radiation_mj": float(srad) if srad is not None else None,
                "relative_humidity_max_pct": float(rhmax) if rhmax is not None else None,
                "relative_humidity_min_pct": float(rhmin) if rhmin is not None else None,
                "weather_data_source": "Open-Meteo ERA5",
            })
            risk_score, risk_tier = compute_fire_weather_risk(tmax, rhmin, wgst, precip)

        wf_metric_rows.append({
            "event_id": f["event_id"],
            "acres_burned": f["acres_burned"],
            "discovery_acres": f["discovery_acres"],
            "fire_cause": f["fire_cause"],
            "fuel_model": f["fuel_model"],
            "fire_behavior": f["fire_behavior"],
            "percent_contained": f["percent_contained"],
            "estimated_cost_usd": f["estimated_cost_usd"],
            "personnel_count": f["personnel_count"],
            "fire_weather_risk_score": risk_score,
            "risk_tier": risk_tier,
        })

    # 5. Build DataFrames and compute severity for wildfire rows.
    wf_core = pd.DataFrame(all_wf)
    wf_core["year"] = wf_core["start_time_utc"].dt.year.astype("int16")
    wf_core["month"] = wf_core["start_time_utc"].dt.month.astype("int16")
    wf_core["day"] = wf_core["start_time_utc"].dt.day.astype("int16")
    wf_core["day_of_year"] = wf_core["start_time_utc"].dt.dayofyear.astype("int16")
    wf_core["duration_hours"] = ((wf_core["end_time_utc"] - wf_core["start_time_utc"]).dt.total_seconds() / 3600.0).clip(lower=0.0).astype("float64")
    for c in ("fatalities_direct", "fatalities_indirect", "injuries_direct", "injuries_indirect"):
        wf_core[c] = wf_core[c].fillna(0).astype("int32")
    for c in ("property_damage_usd", "crop_damage_usd"):
        wf_core[c] = wf_core[c].fillna(0.0).astype("float64")
    wf_core["total_economic_loss_usd"] = (wf_core["property_damage_usd"] + wf_core["crop_damage_usd"]).astype("float64")
    wf_core["severity_tier_source"] = "NIFC_NOAA"

    wf_metrics_df = pd.DataFrame(wf_metric_rows)
    wf_metrics_df["personnel_count"] = wf_metrics_df["personnel_count"].astype("Int32")
    wf_core = compute_severity(
        wf_core,
        pd.DataFrame(columns=["event_id", "magnitude", "alert_level"]),
        pd.DataFrame(columns=["event_id", "tornado_f_scale", "hail_size_inches", "wind_speed_gust_knots"]),
        wf_metrics_df,
    )
    wf_core["fatalities_total"] = wf_core["fatalities_total"].astype("int32")
    wf_core["injuries_total"] = wf_core["injuries_total"].astype("int32")
    wf_core["is_marine"] = wf_core["is_marine"].astype(bool)
    wf_core = wf_core[CORE_COLUMNS]

    # Align timestamps on existing_core to UTC before concat.
    for col in ("start_time_utc", "end_time_utc"):
        existing_core[col] = pd.to_datetime(existing_core[col], utc=True)
    existing_core["year"] = existing_core["year"].astype("int16")

    full_core = pd.concat([existing_core[CORE_COLUMNS], wf_core], ignore_index=True)
    full_core = full_core.sort_values(["disaster_type", "start_time_utc", "event_id"], kind="stable")

    wf_weather_df = pd.DataFrame(wf_weather_rows)
    full_weather = pd.concat([existing_weather, wf_weather_df], ignore_index=True)

    # Validate before staging.
    assert not full_core["event_id"].duplicated().any(), "duplicate event_id in full_core"
    assert not wf_metrics_df["event_id"].duplicated().any(), "duplicate event_id in wildfire_metrics"
    assert not full_weather["event_id"].duplicated().any(), "duplicate event_id in weather_observations"

    stage = gold.with_name(gold.name + ".__wf_staging__")
    if stage.exists():
        shutil.rmtree(stage)
    stage.mkdir(parents=True)

    _write_partitioned(full_core, stage / "disaster_events")
    for name, df in [
        ("earthquake_metrics", existing_quakes),
        ("storm_metrics", existing_storms),
        ("wildfire_metrics", wf_metrics_df),
        ("weather_observations", full_weather),
    ]:
        (stage / name).mkdir()
        pq.write_table(pa.Table.from_pandas(df, preserve_index=False), stage / name / "part-0.parquet", compression="zstd")

    old_manifest = json.loads((gold / "manifest.json").read_text(encoding="utf-8")) if (gold / "manifest.json").exists() else {}
    tables = {}
    for name, df in [
        ("disaster_events", full_core),
        ("earthquake_metrics", existing_quakes),
        ("storm_metrics", existing_storms),
        ("wildfire_metrics", wf_metrics_df),
        ("weather_observations", full_weather),
    ]:
        n_files, n_bytes = _dir_stats(stage / name)
        tables[name] = {"rows": len(df), "files": n_files, "bytes": n_bytes}

    manifest = {
        "schema_version": SCHEMA_VERSION,
        "builder_version": __version__,
        "built_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "source": old_manifest.get("source"),
        "wildfire_sources": ["NIFC_WFIGS (2018-2024 >=100ac)", "NOAA_NCEI StormEvents (2018-2024)", "Open-Meteo ERA5"],
        "tables": tables,
        "partitions": (
            full_core.groupby(["disaster_type", "year"]).size().rename("rows").reset_index().to_dict("records")
        ),
        "build_seconds": round(time.perf_counter() - t0, 2),
    }
    (stage / "manifest.json").write_text(json.dumps(manifest, indent=2, default=int), encoding="utf-8")

    backup = gold.with_name(gold.name + ".__wf_previous__")
    if backup.exists():
        shutil.rmtree(backup)
    gold.rename(backup)
    stage.rename(gold)
    shutil.rmtree(backup)
    con.close()
    return manifest


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    res = integrate_wildfires()
    print(json.dumps(res["tables"], indent=2))
