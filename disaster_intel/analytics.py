"""Analytics service: every dashboard number comes from here.

All functions take validated :class:`Filters`, issue parameterised SQL and
return JSON-ready structures. Dimensions and metrics are whitelisted so
callers can never inject identifiers.
"""
from __future__ import annotations

import json
import math
from typing import Literal

from .filters import HAZARDS, TIERS, Filters
from .store import Store

Metric = Literal["events", "loss", "fatalities", "injuries"]
Dimension = Literal["hazard", "severity", "state", "country", "subtype", "month", "year", "source"]

METRIC_SQL: dict[str, str] = {
    "events": "COUNT(*)",
    "loss": "SUM(total_economic_loss_usd)",
    "fatalities": "SUM(fatalities_total)",
    "injuries": "SUM(injuries_total)",
}
DIM_SQL: dict[str, str] = {
    "hazard": "disaster_type",
    "severity": "severity_tier",
    "state": "state_province",
    "country": "country_name",
    "subtype": "disaster_subtype",
    "month": "month",
    "year": "year",
    "source": "data_source",
}
SORTABLE = {
    "start_time_utc", "total_economic_loss_usd", "fatalities_total", "injuries_total",
    "disaster_type", "severity_tier", "country_name", "state_province", "duration_hours",
}
TIER_ORDER_SQL = "list_position(['MINOR','MODERATE','SEVERE','CATASTROPHIC'], severity_tier)"


def _num(x):
    if x is None:
        return 0
    if isinstance(x, float) and (math.isnan(x) or math.isinf(x)):
        return 0
    return x


# --------------------------------------------------------------------------- meta
def meta(store: Store) -> dict:
    hazards = store.records(
        """
        SELECT disaster_type AS id, COUNT(*) AS events, MIN(year) AS year_min, MAX(year) AS year_max,
               any_value(data_source) AS source
        FROM disasters GROUP BY 1 ORDER BY 2 DESC
        """
    )
    countries = store.records(
        """
        SELECT country_iso3 AS iso3, any_value(country_name) AS name, COUNT(*) AS events
        FROM disasters WHERE country_iso3 IS NOT NULL GROUP BY 1 ORDER BY 3 DESC
        """
    )
    states = store.records(
        """
        SELECT state_province AS name, COUNT(*) AS events FROM disasters
        WHERE country_iso3 = 'USA' AND state_province IS NOT NULL GROUP BY 1 ORDER BY 1
        """
    )
    y0, y1 = store.cursor().execute("SELECT MIN(year), MAX(year) FROM disasters").fetchone()
    manifest_path = store.settings.manifest_path
    manifest = json.loads(manifest_path.read_text()) if manifest_path.exists() else None
    return {
        "total_events": store.count("disasters"),
        "hazards": hazards,
        "severity_tiers": list(TIERS),
        "year_min": y0,
        "year_max": y1,
        "countries": countries,
        "states": states,
        "sources": store.records("SELECT data_source AS id, COUNT(*) AS events FROM disasters GROUP BY 1 ORDER BY 2 DESC"),
        "manifest": manifest,
    }


# --------------------------------------------------------------------------- KPIs
def kpis(store: Store, f: Filters) -> dict:
    where, params = f.where()
    row = store.records(
        f"""
        SELECT COUNT(*) AS events,
               COALESCE(SUM(total_economic_loss_usd), 0) AS loss_usd,
               COALESCE(SUM(fatalities_total), 0) AS fatalities,
               COALESCE(SUM(injuries_total), 0) AS injuries,
               COUNT(*) FILTER (WHERE severity_tier = 'CATASTROPHIC') AS catastrophic,
               COUNT(*) FILTER (WHERE severity_tier IN ('SEVERE', 'CATASTROPHIC')) AS high_severity,
               COUNT(DISTINCT country_iso3) AS countries,
               COUNT(DISTINCT state_province) FILTER (WHERE country_iso3 = 'USA') AS us_states,
               COUNT(*) FILTER (WHERE total_economic_loss_usd > 0 OR fatalities_total > 0 OR injuries_total > 0)
                   AS events_with_impact,
               MIN(start_time_utc) AS first_event,
               MAX(start_time_utc) AS last_event
        FROM disasters {where}
        """,
        params,
    )[0]
    # Year-over-year change for the most recent year in scope.
    yoy = store.records(
        f"""
        SELECT year, COUNT(*) AS events, SUM(total_economic_loss_usd) AS loss_usd
        FROM disasters {where} GROUP BY year ORDER BY year DESC LIMIT 2
        """,
        params,
    )
    row["latest_year"] = yoy[0] if yoy else None
    row["previous_year"] = yoy[1] if len(yoy) > 1 else None
    return {k: _num(v) if not isinstance(v, (dict, str)) else v for k, v in row.items()}


# --------------------------------------------------------------------------- series
def timeseries(store: Store, f: Filters, grain: Literal["year", "month"] = "year", metric: Metric = "events") -> dict:
    where, params = f.where()
    m = METRIC_SQL[metric]
    bucket = "year" if grain == "year" else "strftime(date_trunc('month', start_time_utc AT TIME ZONE 'UTC'), '%Y-%m')"
    rows = store.records(
        f"""
        SELECT {bucket} AS period, disaster_type AS hazard, {m} AS value
        FROM disasters {where} GROUP BY 1, 2 ORDER BY 1, 2
        """,
        params,
    )
    periods = sorted({r["period"] for r in rows})
    series: dict[str, dict] = {}
    for r in rows:
        series.setdefault(r["hazard"], {})[r["period"]] = _num(r["value"])
    return {
        "grain": grain,
        "metric": metric,
        "periods": periods,
        "series": [
            {"hazard": h, "values": [series[h].get(p, 0) for p in periods]}
            for h in HAZARDS
            if h in series
        ],
    }


def breakdown(
    store: Store, f: Filters, dim: Dimension = "hazard", metric: Metric = "events", limit: int = 25
) -> dict:
    col = DIM_SQL[dim]
    where, params = f.and_where(f"{col} IS NOT NULL")
    order = f"{TIER_ORDER_SQL}" if dim == "severity" else ("1" if dim in ("month", "year") else "value DESC")
    rows = store.records(
        f"""
        SELECT {col} AS key, {METRIC_SQL[metric]} AS value, COUNT(*) AS events,
               SUM(total_economic_loss_usd) AS loss_usd, SUM(fatalities_total) AS fatalities
        FROM disasters {where} GROUP BY 1 ORDER BY {order} LIMIT ?
        """,
        [*params, max(1, min(limit, 200))],
    )
    for r in rows:
        for k in ("value", "loss_usd", "fatalities"):
            r[k] = _num(r[k])
    return {"dimension": dim, "metric": metric, "rows": rows}


def seasonality(store: Store, f: Filters) -> dict:
    where, params = f.where()
    rows = store.records(
        f"SELECT disaster_type AS hazard, month, COUNT(*) AS events FROM disasters {where} GROUP BY 1, 2",
        params,
    )
    grid: dict[str, list[int]] = {}
    for r in rows:
        grid.setdefault(r["hazard"], [0] * 12)[r["month"] - 1] = r["events"]
    return {"months": list(range(1, 13)), "rows": [{"hazard": h, "values": grid[h]} for h in HAZARDS if h in grid]}


def severity_matrix(store: Store, f: Filters) -> dict:
    where, params = f.where()
    rows = store.records(
        f"SELECT disaster_type AS hazard, severity_tier AS tier, COUNT(*) AS events FROM disasters {where} GROUP BY 1, 2",
        params,
    )
    grid: dict[str, dict[str, int]] = {}
    for r in rows:
        grid.setdefault(r["hazard"], {})[r["tier"]] = r["events"]
    return {
        "tiers": list(TIERS),
        "rows": [{"hazard": h, "values": [grid[h].get(t, 0) for t in TIERS]} for h in HAZARDS if h in grid],
    }


# --------------------------------------------------------------------------- geo
def _geo_where(
    f: Filters,
    lat_min: float | None = None,
    lat_max: float | None = None,
    lon_min: float | None = None,
    lon_max: float | None = None,
) -> tuple[str, list]:
    clauses: list[str] = []
    extra_params: list = []
    if lat_min is not None:
        clauses.append("latitude >= ?")
        extra_params.append(lat_min)
    if lat_max is not None:
        clauses.append("latitude <= ?")
        extra_params.append(lat_max)
    if lon_min is not None and lon_max is not None:
        if lon_min <= lon_max:
            clauses.append("longitude BETWEEN ? AND ?")
            extra_params += [lon_min, lon_max]
        else:
            # Antimeridian wrap (e.g., Pacific Ring of Fire: 95°E .. -125°W)
            clauses.append("(longitude >= ? OR longitude <= ?)")
            extra_params += [lon_min, lon_max]
    elif lon_min is not None:
        clauses.append("longitude >= ?")
        extra_params.append(lon_min)
    elif lon_max is not None:
        clauses.append("longitude <= ?")
        extra_params.append(lon_max)

    where, params = f.where()
    if not clauses:
        return where, params
    extra_sql = " AND ".join(clauses)
    return (f"{where} AND {extra_sql}" if where else f"WHERE {extra_sql}"), [*params, *extra_params]


def geo_grid(
    store: Store,
    f: Filters,
    cell_deg: float = 1.0,
    lat_min: float | None = None,
    lat_max: float | None = None,
    lon_min: float | None = None,
    lon_max: float | None = None,
) -> dict:
    cell = min(max(cell_deg, 0.1), 10.0)
    where, params = _geo_where(f, lat_min, lat_max, lon_min, lon_max)
    rows = store.records(
        f"""
        SELECT round(floor(latitude / ?) * ? + ? / 2, 3) AS lat,
               round(floor(longitude / ?) * ? + ? / 2, 3) AS lon,
               COUNT(*) AS events,
               SUM(total_economic_loss_usd) AS loss_usd,
               SUM(fatalities_total) AS fatalities,
               mode(disaster_type) AS top_hazard,
               max({TIER_ORDER_SQL}) AS max_tier
        FROM disasters {where}
        GROUP BY 1, 2
        """,
        [cell, cell, cell, cell, cell, cell, *params],
    )
    for r in rows:
        r["max_tier"] = TIERS[(r["max_tier"] or 1) - 1]
        r["loss_usd"] = _num(r["loss_usd"])
        r["fatalities"] = _num(r["fatalities"])
    return {"cell_deg": cell, "cells": rows}


def geo_points(
    store: Store,
    f: Filters,
    limit: int = 2000,
    lat_min: float | None = None,
    lat_max: float | None = None,
    lon_min: float | None = None,
    lon_max: float | None = None,
) -> dict:
    """Most significant individual events, stratified across active hazards."""
    where, params = _geo_where(f, lat_min, lat_max, lon_min, lon_max)
    rows = store.records(
        f"""
        WITH ranked AS (
            SELECT event_id, disaster_type AS hazard, event_name, latitude AS lat, longitude AS lon,
                   severity_tier, fatalities_total, total_economic_loss_usd AS loss_usd,
                   strftime(start_time_utc AT TIME ZONE 'UTC', '%Y-%m-%d') AS date,
                   {TIER_ORDER_SQL} AS tier_rank,
                   row_number() OVER (
                       PARTITION BY disaster_type
                       ORDER BY {TIER_ORDER_SQL} DESC, fatalities_total DESC, total_economic_loss_usd DESC, start_time_utc DESC
                   ) AS rn
            FROM disasters {where}
        )
        SELECT event_id, hazard, event_name, lat, lon, severity_tier, fatalities_total, loss_usd, date
        FROM ranked
        ORDER BY rn ASC, tier_rank DESC, fatalities_total DESC, loss_usd DESC
        LIMIT ?
        """,
        [*params, max(1, min(limit, 10000))],
    )
    return {"points": rows}


# --------------------------------------------------------------------------- events
def list_events(
    store: Store,
    f: Filters,
    sort: str = "start_time_utc",
    order: Literal["asc", "desc"] = "desc",
    page: int = 1,
    page_size: int = 50,
) -> dict:
    if sort not in SORTABLE:
        sort = "start_time_utc"
    direction = "ASC" if order == "asc" else "DESC"
    sort_sql = TIER_ORDER_SQL if sort == "severity_tier" else sort
    page_size = max(1, min(page_size, 500))
    page = max(1, page)
    where, params = f.where()
    total = store.scalar(f"SELECT COUNT(*) FROM disasters {where}", params)
    rows = store.records(
        f"""
        SELECT event_id, disaster_type, disaster_subtype, event_name, country_iso3, country_name,
               state_province, location_desc, latitude, longitude, start_time_utc, duration_hours,
               fatalities_total, injuries_total, total_economic_loss_usd, severity_tier, severity_drivers
        FROM disasters {where}
        ORDER BY {sort_sql} {direction} NULLS LAST, event_id
        LIMIT ? OFFSET ?
        """,
        [*params, page_size, (page - 1) * page_size],
    )
    return {"total": total, "page": page, "page_size": page_size, "rows": rows}


def event_detail(store: Store, event_id: str) -> dict | None:
    core = store.records("SELECT * FROM disasters WHERE event_id = ?", [event_id])
    if not core:
        return None
    ev = core[0]
    detail: dict = {"event": ev, "earthquake": None, "storm": None, "wildfire": None, "weather": None}
    for key, table in (
        ("earthquake", "earthquake_metrics"),
        ("storm", "storm_metrics"),
        ("wildfire", "wildfire_metrics"),
        ("weather", "weather_observations"),
    ):
        rows = store.records(f"SELECT * EXCLUDE (event_id) FROM {table} WHERE event_id = ?", [event_id])
        detail[key] = rows[0] if rows else None
    # Spatio-temporal neighbours: other events within 150 km and +/- 3 days.
    detail["nearby"] = store.records(
        """
        WITH me AS (SELECT latitude AS la, longitude AS lo, start_time_utc AS t FROM disasters WHERE event_id = ?)
        SELECT d.event_id, d.disaster_type, d.event_name, d.severity_tier,
               strftime(d.start_time_utc AT TIME ZONE 'UTC', '%Y-%m-%d %H:%M') AS start,
               round(6371 * 2 * asin(sqrt(
                   power(sin(radians(d.latitude - me.la) / 2), 2)
                   + cos(radians(me.la)) * cos(radians(d.latitude)) * power(sin(radians(d.longitude - me.lo) / 2), 2)
               )), 1) AS distance_km
        FROM disasters d, me
        WHERE d.event_id <> ?
          AND d.start_time_utc BETWEEN me.t - INTERVAL 3 DAY AND me.t + INTERVAL 3 DAY
          AND abs(d.latitude - me.la) < 1.5 AND abs(d.longitude - me.lo) < 2.5
        ORDER BY distance_km
        LIMIT 12
        """,
        [event_id, event_id],
    )
    detail["nearby"] = [n for n in detail["nearby"] if n["distance_km"] is not None and n["distance_km"] <= 150]
    return detail


# --------------------------------------------------------------------------- hazard profiles
def seismic_profile(store: Store, f: Filters) -> dict:
    f = f.model_copy(update={"hazards": ["EARTHQUAKE"]})
    where, params = f.where("d")
    base = f"FROM disasters d JOIN earthquake_metrics e USING (event_id) {where}"
    hist = store.records(
        f"SELECT round(e.magnitude, 1) AS magnitude, COUNT(*) AS events {base} GROUP BY 1 ORDER BY 1", params
    )
    # Cumulative N(>=M) for the Gutenberg-Richter plot.
    running = 0
    for row in reversed(hist):
        running += row["events"]
        row["cumulative"] = running
    stats = store.records(
        f"""
        SELECT COUNT(*) AS n, AVG(e.magnitude) AS mean_mag, MAX(e.magnitude) AS max_mag,
               MEDIAN(e.focal_depth_km) AS median_depth_km,
               COUNT(*) FILTER (WHERE e.tsunami_flag = 1) AS tsunami_flagged,
               COUNT(*) FILTER (WHERE e.alert_level IN ('orange', 'red')) AS pager_orange_red
        {base}
        """,
        params,
    )[0]
    mc = 5.0
    b = None
    if stats["n"] and stats["mean_mag"] and stats["mean_mag"] > mc - 0.05:
        b = math.log10(math.e) / (stats["mean_mag"] - (mc - 0.05))
    a = math.log10(stats["n"]) + (b or 0) * mc if stats["n"] else None
    depth = store.records(
        f"""
        SELECT CASE WHEN e.focal_depth_km < 70 THEN 'Shallow (<70 km)'
                    WHEN e.focal_depth_km < 300 THEN 'Intermediate (70-300 km)'
                    ELSE 'Deep (>=300 km)' END AS band,
               COUNT(*) AS events, round(AVG(e.magnitude), 2) AS mean_mag
        {base} GROUP BY 1 ORDER BY min(e.focal_depth_km)
        """,
        params,
    )
    alerts = store.records(
        f"SELECT COALESCE(e.alert_level, 'none') AS alert, COUNT(*) AS events {base} GROUP BY 1 ORDER BY 2 DESC",
        params,
    )
    scatter = store.records(
        f"""
        SELECT e.magnitude, e.focal_depth_km AS depth_km, d.event_name, d.event_id
        {base} ORDER BY e.magnitude DESC LIMIT 1500
        """,
        params,
    )
    strongest = store.records(
        f"""
        SELECT d.event_id, d.event_name, d.country_name, e.magnitude, e.focal_depth_km AS depth_km,
               e.alert_level, e.tsunami_flag, strftime(d.start_time_utc AT TIME ZONE 'UTC', '%Y-%m-%d') AS date
        {base} ORDER BY e.magnitude DESC, d.start_time_utc LIMIT 15
        """,
        params,
    )
    return {
        "stats": {k: _num(v) for k, v in stats.items()},
        "b_value": round(b, 3) if b else None,
        "a_value": round(a, 3) if a else None,
        "completeness_mag": mc,
        "magnitude_histogram": hist,
        "depth_bands": depth,
        "alert_levels": alerts,
        "scatter": scatter,
        "strongest": strongest,
    }


def storm_profile(store: Store, f: Filters) -> dict:
    ef_where, ef_params = f.and_where("s.tornado_f_scale IS NOT NULL", "d")
    ef = store.records(
        f"""
        SELECT s.tornado_f_scale AS scale, COUNT(*) AS events, SUM(d.fatalities_total) AS fatalities,
               SUM(d.total_economic_loss_usd) AS loss_usd, round(AVG(s.tornado_length_miles), 2) AS mean_length_mi
        FROM disasters d JOIN storm_metrics s USING (event_id) {ef_where} GROUP BY 1 ORDER BY 1
        """,
        ef_params,
    )
    hail_where, hail_params = f.and_where("s.hail_size_inches IS NOT NULL", "d")
    hail = store.records(
        f"""
        SELECT round(s.hail_size_inches * 4) / 4 AS size_in, COUNT(*) AS events
        FROM disasters d JOIN storm_metrics s USING (event_id) {hail_where} GROUP BY 1 ORDER BY 1
        """,
        hail_params,
    )
    wind_where, wind_params = f.and_where("s.wind_speed_gust_knots IS NOT NULL", "d")
    wind = store.records(
        f"""
        SELECT floor(s.wind_speed_gust_knots / 5) * 5 AS gust_kt, COUNT(*) AS events
        FROM disasters d JOIN storm_metrics s USING (event_id) {wind_where} GROUP BY 1 ORDER BY 1
        """,
        wind_params,
    )
    flood_where, flood_params = f.and_where("d.disaster_type = 'FLOOD'", "d")
    flood = store.records(
        f"""
        SELECT COALESCE(s.flood_cause, 'Unknown') AS cause, d.disaster_subtype AS subtype, COUNT(*) AS events,
               SUM(d.total_economic_loss_usd) AS loss_usd
        FROM disasters d JOIN storm_metrics s USING (event_id) {flood_where} GROUP BY 1, 2 ORDER BY 3 DESC
        """,
        flood_params,
    )
    for group in (ef, flood):
        for r in group:
            r["loss_usd"] = _num(r.get("loss_usd"))
            if "fatalities" in r:
                r["fatalities"] = _num(r["fatalities"])
    return {"ef_scale": ef, "hail_sizes": hail, "wind_gusts": wind, "flood_causes": flood}


def wildfire_profile(store: Store, f: Filters) -> dict:
    """Wildfire metrics, ERA5 fire-weather risk tiers, and cross-hazard cascade correlations."""
    wf_f = f.model_copy(update={"hazards": ["WILDFIRE"]})
    where, params = wf_f.where("d")
    base = f"FROM disasters d JOIN wildfire_metrics w USING (event_id) LEFT JOIN weather_observations wo USING (event_id) {where}"

    stats = store.records(
        f"""
        SELECT COUNT(*) AS n,
               COALESCE(SUM(w.acres_burned), 0) AS total_acres,
               ROUND(AVG(w.acres_burned), 1) AS mean_acres,
               COALESCE(MAX(w.acres_burned), 0) AS max_acres,
               COALESCE(SUM(w.estimated_cost_usd), 0) AS total_cost_usd,
               COALESCE(SUM(d.total_economic_loss_usd), 0) AS total_loss_usd,
               COALESCE(SUM(d.fatalities_total), 0) AS fatalities,
               COUNT(*) FILTER (WHERE w.fire_cause = 'Natural') AS natural_count,
               COUNT(*) FILTER (WHERE w.fire_cause = 'Human') AS human_count,
               COUNT(wo.event_id) AS weather_matched,
               ROUND(AVG(w.fire_weather_risk_score), 1) AS mean_risk_score,
               COUNT(*) FILTER (WHERE w.risk_tier IN ('HIGH', 'EXTREME')) AS high_extreme_risk
        {base}
        """,
        params,
    )[0]

    causes = store.records(
        f"""
        SELECT COALESCE(w.fire_cause, 'Unknown') AS cause,
               COUNT(*) AS events,
               COALESCE(SUM(w.acres_burned), 0) AS acres,
               COALESCE(SUM(d.total_economic_loss_usd), 0) AS loss_usd,
               COALESCE(SUM(d.fatalities_total), 0) AS fatalities
        {base}
        GROUP BY 1 ORDER BY 2 DESC
        """,
        params,
    )

    risk_tiers = store.records(
        f"""
        SELECT COALESCE(w.risk_tier, 'UNSCORED') AS tier,
               COUNT(*) AS events,
               ROUND(AVG(w.acres_burned), 1) AS mean_acres,
               ROUND(AVG(wo.temp_max_c), 1) AS mean_temp_c,
               ROUND(AVG(wo.relative_humidity_min_pct), 1) AS mean_rh_min,
               ROUND(AVG(wo.wind_gust_max_kmh), 1) AS mean_wind_gust_kmh
        {base}
        GROUP BY 1
        ORDER BY list_position(['LOW', 'MODERATE', 'HIGH', 'EXTREME', 'UNSCORED'], COALESCE(w.risk_tier, 'UNSCORED'))
        """,
        params,
    )

    fuel_models = store.records(
        f"""
        SELECT COALESCE(w.fuel_model, 'Unspecified') AS fuel,
               COUNT(*) AS events,
               COALESCE(SUM(w.acres_burned), 0) AS acres
        {base}
        WHERE w.fuel_model IS NOT NULL
        GROUP BY 1 ORDER BY 3 DESC LIMIT 10
        """ if not where else f"""
        SELECT COALESCE(w.fuel_model, 'Unspecified') AS fuel,
               COUNT(*) AS events,
               COALESCE(SUM(w.acres_burned), 0) AS acres
        {base} AND w.fuel_model IS NOT NULL
        GROUP BY 1 ORDER BY 3 DESC LIMIT 10
        """,
        params,
    )

    largest = store.records(
        f"""
        SELECT d.event_id, d.event_name, d.state_province AS state,
               strftime(d.start_time_utc AT TIME ZONE 'UTC', '%Y-%m-%d') AS date,
               w.acres_burned, w.fire_cause, w.fire_weather_risk_score AS risk_score, w.risk_tier,
               d.fatalities_total AS fatalities, d.total_economic_loss_usd AS loss_usd
        {base}
        ORDER BY COALESCE(w.acres_burned, 0) DESC, d.total_economic_loss_usd DESC, d.start_time_utc DESC
        LIMIT 15
        """,
        params,
    )

    # Cross-hazard correlations (US-scoped using active non-hazard filters).
    all_f = f.model_copy(update={"hazards": []})
    c_where, c_params = all_f.and_where("country_iso3 = 'USA'")

    # 1) State-level multi-hazard co-occurrence: Wildfire vs Severe Storm, Flood, Landslide.
    state_corr = store.records(
        f"""
        SELECT state_province AS state,
               COUNT(*) FILTER (WHERE disaster_type = 'WILDFIRE') AS wildfires,
               COUNT(*) FILTER (WHERE disaster_type = 'SEVERE_STORM') AS severe_storms,
               COUNT(*) FILTER (WHERE disaster_type = 'FLOOD') AS floods,
               COUNT(*) FILTER (WHERE disaster_type = 'LANDSLIDE') AS landslides,
               COUNT(*) FILTER (WHERE disaster_type = 'EARTHQUAKE') AS earthquakes
        FROM disasters {c_where} AND state_province IS NOT NULL
        GROUP BY 1
        HAVING wildfires > 0
        ORDER BY wildfires DESC
        LIMIT 12
        """,
        c_params,
    )

    # 2) Post-wildfire flood/landslide cascade (1..365 days after fire, within ~0.5 deg ~55 km).
    post_fire = store.records(
        f"""
        WITH scoped AS (
            SELECT event_id, disaster_type, event_name, state_province, latitude, longitude, start_time_utc, severity_tier
            FROM disasters {c_where}
        ),
        wf AS (SELECT * FROM scoped WHERE disaster_type = 'WILDFIRE'),
        sec AS (SELECT * FROM scoped WHERE disaster_type IN ('FLOOD', 'LANDSLIDE'))
        SELECT sec.disaster_type AS secondary_hazard,
               COUNT(DISTINCT sec.event_id) AS events,
               COUNT(DISTINCT wf.event_id) AS linked_wildfires
        FROM wf
        JOIN sec
          ON sec.state_province = wf.state_province
         AND sec.start_time_utc > wf.start_time_utc
         AND sec.start_time_utc <= wf.start_time_utc + INTERVAL 365 DAY
         AND abs(sec.latitude - wf.latitude) <= 0.5
         AND abs(sec.longitude - wf.longitude) <= 0.5
        GROUP BY 1 ORDER BY 2 DESC
        """,
        c_params,
    )

    # 3) Storm-to-wildfire trigger window (SEVERE_STORM 0..7 days before WILDFIRE within ~0.75 deg ~80 km).
    storm_trigger = store.records(
        f"""
        WITH scoped AS (
            SELECT event_id, disaster_type, state_province, latitude, longitude, start_time_utc
            FROM disasters {c_where}
        ),
        wf AS (
            SELECT s.*, w.fire_cause
            FROM scoped s JOIN wildfire_metrics w USING (event_id)
            WHERE s.disaster_type = 'WILDFIRE'
        ),
        st AS (SELECT * FROM scoped WHERE disaster_type IN ('SEVERE_STORM', 'TORNADO'))
        SELECT COALESCE(wf.fire_cause, 'Unknown') AS fire_cause,
               COUNT(DISTINCT wf.event_id) AS wildfires_preceded_by_storm
        FROM wf
        JOIN st
          ON st.state_province = wf.state_province
         AND st.start_time_utc >= wf.start_time_utc - INTERVAL 7 DAY
         AND st.start_time_utc <= wf.start_time_utc
         AND abs(st.latitude - wf.latitude) <= 0.75
         AND abs(st.longitude - wf.longitude) <= 0.75
        GROUP BY 1 ORDER BY 2 DESC
        """,
        c_params,
    )

    # 4) Monthly wildfire risk & occurrence cadence.
    monthly = store.records(
        f"""
        SELECT d.month,
               COUNT(*) AS events,
               COALESCE(SUM(w.acres_burned), 0) AS acres,
               ROUND(AVG(w.fire_weather_risk_score), 1) AS mean_risk_score
        {base}
        GROUP BY 1 ORDER BY 1
        """,
        params,
    )

    for r in causes:
        r["acres"] = _num(r["acres"])
        r["loss_usd"] = _num(r["loss_usd"])
        r["fatalities"] = _num(r["fatalities"])
    for r in fuel_models:
        r["acres"] = _num(r["acres"])
    for r in largest:
        r["acres_burned"] = _num(r["acres_burned"])
        r["loss_usd"] = _num(r["loss_usd"])
        r["fatalities"] = _num(r["fatalities"])

    return {
        "stats": {k: _num(v) for k, v in stats.items()},
        "causes": causes,
        "risk_tiers": risk_tiers,
        "fuel_models": fuel_models,
        "largest": largest,
        "monthly": monthly,
        "correlations": {
            "state_cooccurrence": state_corr,
            "post_fire_cascades": post_fire,
            "storm_preceded": storm_trigger,
        },
    }
