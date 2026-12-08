"""Deterministic SQL generation from (intent, entities).

All identifiers come from closed whitelists; all literals go through
:func:`lit`, which escapes quotes (the legacy builder crashed on country
labels containing apostrophes, e.g. "D'Entrecasteaux Islands region").
"""
from __future__ import annotations

from .entities import Entities

DIM_COLS = {
    "country": "country_name", "state": "state_province", "month": "month", "year": "year",
    "severity": "severity_tier", "source": "data_source", "subtype": "disaster_subtype",
    "hazard": "disaster_type",
}
EQ_COLS = {"magnitude", "focal_depth_km", "mmi_intensity"}
STORM_COLS = {"hail_size_inches", "wind_speed_gust_knots", "tornado_length_miles"}
WF_COLS = {"acres_burned", "fire_weather_risk_score", "estimated_cost_usd"}
PLURAL = {
    "EARTHQUAKE": "earthquakes", "FLOOD": "floods", "TORNADO": "tornadoes", "SEVERE_STORM": "severe storms",
    "HAIL": "hail events", "LANDSLIDE": "landslides", "WILDFIRE": "wildfires",
}
MONTH_NAMES = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
ALIASES = {
    "total_economic_loss_usd": "loss_usd", "property_damage_usd": "property_damage_usd",
    "crop_damage_usd": "crop_damage_usd", "fatalities_total": "fatalities", "injuries_total": "injuries",
    "duration_hours": "duration_hours", "magnitude": "magnitude", "focal_depth_km": "depth_km",
    "mmi_intensity": "mmi", "hail_size_inches": "hail_size_in", "wind_speed_gust_knots": "wind_gust_kt",
    "tornado_length_miles": "path_length_mi",
    "acres_burned": "acres_burned", "fire_weather_risk_score": "fire_risk_score",
    "estimated_cost_usd": "suppression_cost_usd",
}
CORE_NUMERIC = {
    "total_economic_loss_usd", "property_damage_usd", "crop_damage_usd", "fatalities_total",
    "injuries_total", "duration_hours",
}
LABELS = {
    "total_economic_loss_usd": "economic loss (USD)", "property_damage_usd": "property damage (USD)",
    "crop_damage_usd": "crop damage (USD)", "fatalities_total": "fatalities", "injuries_total": "injuries",
    "duration_hours": "duration (hours)", "magnitude": "magnitude", "focal_depth_km": "focal depth (km)",
    "mmi_intensity": "MMI intensity", "hail_size_inches": "hail size (in)",
    "wind_speed_gust_knots": "wind gust (kt)", "tornado_length_miles": "tornado path length (mi)",
    "acres_burned": "acres burned", "fire_weather_risk_score": "fire weather risk score",
    "estimated_cost_usd": "suppression cost (USD)",
}
TIER_ORDER = "list_position(['MINOR','MODERATE','SEVERE','CATASTROPHIC'], d.severity_tier)"


def lit(value: str | int | float) -> str:
    if isinstance(value, bool):
        return "TRUE" if value else "FALSE"
    if isinstance(value, (int, float)):
        return repr(value)
    return "'" + str(value).replace("'", "''") + "'"


def _in(col: str, values: list) -> str:
    return f"{col} IN ({', '.join(lit(v) for v in values)})" if len(values) > 1 else f"{col} = {lit(values[0])}"


class SQLBuilder:
    MAX_LIMIT = 500
    singular = False  # set per question by the engine ("the deadliest tornado" -> 1 row)

    def _joins(self, e: Entities, force_eq: bool = False, force_storm: bool = False, force_wf: bool = False) -> str:
        joins = []
        if force_eq or e.magnitude_op or e.depth_op or e.tsunami_only or e.agg_col in EQ_COLS or e.order_col == "magnitude":
            joins.append("JOIN earthquake_metrics e ON e.event_id = d.event_id")
        if force_storm or e.ef_scale or e.agg_col in STORM_COLS or any(c in STORM_COLS for c, _, _ in e.metric_ops):
            joins.append("JOIN storm_metrics s ON s.event_id = d.event_id")
        if force_wf or e.agg_col in WF_COLS or any(c in WF_COLS for c, _, _ in e.metric_ops):
            joins.append("JOIN wildfire_metrics w ON w.event_id = d.event_id")
        return "".join("\n" + j for j in joins)

    def _clauses(self, e: Entities) -> list[str]:
        c: list[str] = []
        if e.disaster_types:
            c.append(_in("d.disaster_type", e.disaster_types))
        if e.countries:
            c.append(_in("d.country_iso3", e.countries))
        if e.states:
            c.append(_in("d.state_province", e.states))
        if e.year_range:
            c.append(f"d.year BETWEEN {e.year_range[0]} AND {e.year_range[1]}")
        elif e.year_op:
            c.append(f"d.year {e.year_op[0]} {e.year_op[1]}")
        elif e.years:
            c.append(_in("d.year", e.years))
        if e.months:
            c.append(_in("d.month", e.months))
        if e.severity:
            c.append(_in("d.severity_tier", e.severity))
        if e.magnitude_op:
            c.append(f"e.magnitude {e.magnitude_op[0]} {e.magnitude_op[1]}")
        if e.depth_op:
            c.append(f"e.focal_depth_km {e.depth_op[0]} {e.depth_op[1]}")
        if e.tsunami_only:
            c.append("e.tsunami_flag = 1")
        if e.ef_scale:
            c.append(_in("s.tornado_f_scale", e.ef_scale))
        if e.fatalities_op:
            c.append(f"d.fatalities_total {e.fatalities_op[0]} {e.fatalities_op[1]}")
        if e.loss_op:
            c.append(f"d.total_economic_loss_usd {e.loss_op[0]} {e.loss_op[1]:.0f}")
        for col, op, val in e.metric_ops:
            c.append(f"{self._metric(col)} {op} {val}")
        return c

    def _where(self, e: Entities, *extra: str) -> str:
        c = self._clauses(e) + [x for x in extra if x]
        return ("\nWHERE " + "\n  AND ".join(c)) if c else ""

    def _limit(self, e: Entities, default: int = 10) -> int:
        return min(e.limit or default, self.MAX_LIMIT)

    def _metric(self, col: str) -> str:
        if col in EQ_COLS:
            return f"e.{col}"
        if col in STORM_COLS:
            return f"s.{col}"
        if col in WF_COLS:
            return f"w.{col}"
        return f"d.{col}"

    country_names: dict[str, str] = {}

    @staticmethod
    def _multi_dims(e: Entities) -> list[str]:
        dims: list[str] = []
        if len(e.states) >= 2:
            dims.append("state")
        elif len(e.countries) >= 2:
            dims.append("country")
        if len(e.disaster_types) >= 2:
            dims.append("hazard")
        if len(e.years) >= 2 and not e.year_range and not e.year_op:
            dims.append("year")
        return dims

    def _describe(self, e: Entities) -> str:
        parts = []
        if e.severity:
            parts.append("/".join(s.lower() for s in e.severity))
        if e.ef_scale:
            parts.append(e.ef_scale[0] + "+" if len(e.ef_scale) > 1 else e.ef_scale[0])
        parts.append(" and ".join(PLURAL[t] for t in e.disaster_types) if e.disaster_types else "events")
        places = e.states + [self.country_names.get(c, c) for c in e.countries]
        if places:
            parts.append("in " + " and ".join(places))
        if e.months:
            parts.append("in " + "/".join(MONTH_NAMES[m - 1] for m in e.months))
        if e.year_range:
            parts.append(f"{e.year_range[0]}–{e.year_range[1]}")
        elif e.years:
            parts.append(("in " if not e.months else "") + ", ".join(map(str, e.years)))
        elif e.year_op:
            parts.append({">=": "since", ">": "after", "<": "before"}.get(e.year_op[0], "year") + f" {e.year_op[1]}")
        return " ".join(parts)

    _EVENT_COLS = (
        "d.event_id, d.disaster_type, d.event_name, d.country_name, d.state_province,\n"
        "       strftime(d.start_time_utc, '%Y-%m-%d') AS date, d.fatalities_total, d.injuries_total,\n"
        "       d.total_economic_loss_usd, d.severity_tier"
    )

    def build(self, intent: str, e: Entities) -> tuple[str, str]:  # noqa: C901 - dispatch table
        scope = self._describe(e)
        limit = self._limit(e)
        j = self._joins(e)

        if intent == "CASCADE" and e.cascade:
            h1, h2 = e.cascade
            dist_km = e.distance_km if e.distance_km is not None else 55.0
            days = e.window_days if e.window_days is not None else 365
            cell_lat = round(max(dist_km / 110.0, 0.25), 6)
            cell_lon = round(max(dist_km / 35.0, 0.25), 6)

            def _scope_clauses(alias: str, hazard: str, include_time: bool) -> str:
                parts = [f"{alias}.disaster_type = {lit(hazard)}"]
                if include_time:
                    if e.year_range:
                        parts.append(f"{alias}.year BETWEEN {e.year_range[0]} AND {e.year_range[1]}")
                    elif e.year_op:
                        parts.append(f"{alias}.year {e.year_op[0]} {e.year_op[1]}")
                    elif e.years:
                        parts.append(_in(f"{alias}.year", e.years))
                    if e.months:
                        parts.append(_in(f"{alias}.month", e.months))
                    if e.states:
                        parts.append(_in(f"{alias}.state_province", e.states))
                    if e.countries:
                        parts.append(_in(f"{alias}.country_iso3", e.countries))
                    if e.severity:
                        parts.append(_in(f"{alias}.severity_tier", e.severity))
                return " AND ".join(parts)

            p1 = PLURAL.get(h1, h1.lower())
            p2 = PLURAL.get(h2, h2.lower())
            haversine = (
                "6371 * 2 * asin(sqrt(least(1.0,\n"
                "        power(sin(radians(b.latitude - a.latitude) / 2), 2)\n"
                "        + cos(radians(a.latitude)) * cos(radians(b.latitude))\n"
                "        * power(sin(radians(b.longitude - a.longitude) / 2), 2))))"
            )
            ctes = (
                f"WITH primary_ev AS (\n"
                f"    SELECT a.event_id, a.event_name, a.country_name, a.state_province, a.year, a.month,\n"
                f"           a.latitude, a.longitude, a.start_time_utc,\n"
                f"           CAST(floor(a.latitude / {cell_lat}) AS BIGINT) + dlat AS lat_bin,\n"
                f"           CAST(floor(a.longitude / {cell_lon}) AS BIGINT) + dlon AS lon_bin\n"
                f"    FROM disasters a\n"
                f"    CROSS JOIN UNNEST([-1, 0, 1]) AS t1(dlat)\n"
                f"    CROSS JOIN UNNEST([-1, 0, 1]) AS t2(dlon)\n"
                f"    WHERE {_scope_clauses('a', h1, include_time=True)}\n"
                f"),\n"
                f"secondary_ev AS (\n"
                f"    SELECT b.event_id, b.event_name, b.state_province, b.latitude, b.longitude, b.start_time_utc,\n"
                f"           b.total_economic_loss_usd, b.fatalities_total,\n"
                f"           CAST(floor(b.latitude / {cell_lat}) AS BIGINT) AS lat_bin,\n"
                f"           CAST(floor(b.longitude / {cell_lon}) AS BIGINT) AS lon_bin\n"
                f"    FROM disasters b\n"
                f"    WHERE {_scope_clauses('b', h2, include_time=False)}\n"
                f"),\n"
                f"pairs AS (\n"
                f"    SELECT a.event_id AS primary_id, a.event_name AS primary_name,\n"
                f"           a.state_province, a.country_name, a.year, a.month, a.start_time_utc AS primary_start,\n"
                f"           b.event_id AS secondary_id, b.event_name AS secondary_name,\n"
                f"           b.start_time_utc AS secondary_start, b.total_economic_loss_usd, b.fatalities_total,\n"
                f"           {haversine} AS distance_km,\n"
                f"           epoch(b.start_time_utc - a.start_time_utc) / 86400.0 AS lag_days\n"
                f"    FROM primary_ev a\n"
                f"    JOIN secondary_ev b\n"
                f"      ON b.lat_bin = a.lat_bin\n"
                f"     AND b.lon_bin = a.lon_bin\n"
                f"     AND b.start_time_utc > a.start_time_utc\n"
                f"     AND b.start_time_utc <= a.start_time_utc + INTERVAL {int(days)} DAY\n"
                f"    WHERE {haversine} <= {dist_km}\n"
                f")\n"
            )
            slug1 = p1.replace(" ", "_")
            slug2 = p2.replace(" ", "_")
            if e.group_by in ("state", "country", "year", "month"):
                col = DIM_COLS[e.group_by]
                order = "1 ASC" if e.group_by in ("year", "month") else f"cascade_pairs {e.order_dir}"
                sql = (
                    f"{ctes}"
                    f"SELECT {col} AS {e.group_by},\n"
                    f"       COUNT(DISTINCT primary_id) AS {slug1}_followed,\n"
                    f"       COUNT(DISTINCT secondary_id) AS subsequent_{slug2},\n"
                    f"       COUNT(*) AS cascade_pairs,\n"
                    f"       ROUND(AVG(distance_km), 1) AS avg_distance_km,\n"
                    f"       ROUND(AVG(lag_days), 1) AS avg_lag_days\n"
                    f"FROM pairs\n"
                    f"WHERE {col} IS NOT NULL\n"
                    f"GROUP BY 1\n"
                    f"ORDER BY {order}\n"
                    f"LIMIT {self._limit(e, 60)}"
                )
                return sql, (
                    f"{p1.title()} followed by {p2} within {dist_km:g} km and {days} days, "
                    f"grouped by {e.group_by}."
                )
            if e.wants_count:
                sql = (
                    f"{ctes}"
                    f"SELECT COUNT(DISTINCT primary_id) AS {slug1}_followed,\n"
                    f"       COUNT(DISTINCT secondary_id) AS subsequent_{slug2},\n"
                    f"       COUNT(*) AS cascade_pairs,\n"
                    f"       ROUND(AVG(distance_km), 1) AS avg_distance_km,\n"
                    f"       ROUND(AVG(lag_days), 1) AS avg_lag_days\n"
                    f"FROM pairs"
                )
                return sql, f"Count of {p1} followed by {p2} within {dist_km:g} km and {days} days."
            sql = (
                f"{ctes}"
                f"SELECT primary_id AS {h1.lower()}_id, primary_name AS {h1.lower()}_name, state_province AS state,\n"
                f"       strftime(primary_start, '%Y-%m-%d') AS {h1.lower()}_date,\n"
                f"       secondary_id AS {h2.lower()}_id, secondary_name AS {h2.lower()}_name,\n"
                f"       strftime(secondary_start, '%Y-%m-%d') AS {h2.lower()}_date,\n"
                f"       ROUND(distance_km, 1) AS distance_km, ROUND(lag_days, 1) AS lag_days,\n"
                f"       total_economic_loss_usd AS {h2.lower()}_loss_usd, fatalities_total AS {h2.lower()}_fatalities\n"
                f"FROM pairs\n"
                f"ORDER BY distance_km ASC, lag_days ASC\n"
                f"LIMIT {self._limit(e, 50)}"
            )
            return sql, f"Pairs of {p1} followed by {p2} within {dist_km:g} km and {days} days."

        if intent == "CO_OCCURRENCE" and e.co_occur and len(e.disaster_types) >= 2:
            dim = e.group_by if e.group_by in ("state", "country", "year", "month") else (
                "country" if e.countries else "state"
            )
            col = DIM_COLS[dim]
            hazards = e.disaster_types
            n_haz = len(hazards)
            hazard_names = ", ".join(PLURAL.get(h, h.lower()) for h in hazards)
            filters_list = [f"d.disaster_type IN ({', '.join(lit(h) for h in hazards)})", f"d.{col} IS NOT NULL"]
            if e.year_range:
                filters_list.append(f"d.year BETWEEN {e.year_range[0]} AND {e.year_range[1]}")
            elif e.year_op:
                filters_list.append(f"d.year {e.year_op[0]} {e.year_op[1]}")
            elif e.years:
                filters_list.append(_in("d.year", e.years))
            if e.months:
                filters_list.append(_in("d.month", e.months))
            if e.states:
                filters_list.append(_in("d.state_province", e.states))
            if e.countries:
                filters_list.append(_in("d.country_iso3", e.countries))
            if e.severity:
                filters_list.append(_in("d.severity_tier", e.severity))
            where_sql = " AND ".join(filters_list)

            per_hazard_cols = ", ".join(
                f"COUNT(*) FILTER (WHERE d.disaster_type = {lit(h)}) AS {PLURAL.get(h, h.lower()).replace(' ', '_')}"
                for h in hazards
            )
            if e.co_occur in ("year", "month") and dim not in ("year", "month"):
                period_col = "d.year" if e.co_occur == "year" else "strftime(d.start_time_utc, '%Y-%m')"
                period_alias = "year" if e.co_occur == "year" else "year_month"
                sum_cols = ", ".join(
                    f"SUM({PLURAL.get(h, h.lower()).replace(' ', '_')}) AS {PLURAL.get(h, h.lower()).replace(' ', '_')}"
                    for h in hazards
                )
                sql = (
                    f"WITH co_periods AS (\n"
                    f"    SELECT d.{col} AS {dim}, {period_col} AS {period_alias},\n"
                    f"           COUNT(*) AS events, {per_hazard_cols},\n"
                    f"           SUM(d.total_economic_loss_usd) AS loss_usd,\n"
                    f"           SUM(d.fatalities_total) AS fatalities\n"
                    f"    FROM disasters d\n"
                    f"    WHERE {where_sql}\n"
                    f"    GROUP BY 1, 2\n"
                    f"    HAVING COUNT(DISTINCT d.disaster_type) = {n_haz}\n"
                    f")\n"
                    f"SELECT {dim},\n"
                    f"       COUNT(*) AS matching_{e.co_occur}s,\n"
                    f"       MIN({period_alias}) AS first_{e.co_occur},\n"
                    f"       MAX({period_alias}) AS last_{e.co_occur},\n"
                    f"       SUM(events) AS total_events,\n"
                    f"       {sum_cols},\n"
                    f"       SUM(loss_usd) AS loss_usd,\n"
                    f"       SUM(fatalities) AS fatalities\n"
                    f"FROM co_periods\n"
                    f"GROUP BY 1\n"
                    f"ORDER BY matching_{e.co_occur}s DESC, total_events DESC\n"
                    f"LIMIT {self._limit(e, 60)}"
                )
                return sql, (
                    f"{dim.title()}s where all {n_haz} hazards ({hazard_names}) occurred within the same {e.co_occur}."
                )

            sql = (
                f"SELECT d.{col} AS {dim}, COUNT(*) AS total_events, {per_hazard_cols},\n"
                f"       SUM(d.total_economic_loss_usd) AS loss_usd, SUM(d.fatalities_total) AS fatalities\n"
                f"FROM disasters d\n"
                f"WHERE {where_sql}\n"
                f"GROUP BY 1\n"
                f"HAVING COUNT(DISTINCT d.disaster_type) = {n_haz}\n"
                f"ORDER BY total_events DESC\n"
                f"LIMIT {self._limit(e, 60)}"
            )
            return sql, f"{dim.title()}s where all {n_haz} hazards ({hazard_names}) occurred."

        if intent == "GROUP_HAVING" and e.having:
            dim = e.group_by or "country"
            col = DIM_COLS[dim]
            h = e.having
            sql = (
                f"SELECT d.{col} AS {dim}, COUNT(*) AS events, COUNT(DISTINCT d.disaster_type) AS hazard_types,\n"
                f"       SUM(d.total_economic_loss_usd) AS loss_usd, SUM(d.fatalities_total) AS fatalities\n"
                f"FROM disasters d{j}{self._where(e, f'd.{col} IS NOT NULL')}\n"
                f"GROUP BY 1\nHAVING {h['expr'].replace('disaster_type', 'd.disaster_type').replace('total_economic', 'd.total_economic')} {h['op']} {h['val']}\n"
                f"ORDER BY {'hazard_types' if h['alias'] == 'hazard_types' else 'loss_usd' if h['alias'] == 'loss_usd' else 'events'} DESC\n"
                f"LIMIT {min(e.limit or 50, self.MAX_LIMIT)}"
            )
            return sql, f"{dim.title()} values ({scope}) where {h['alias'].replace('_', ' ')} {h['op']} {h['val']:,}."

        if intent == "COUNT_DISTINCT":
            dim = e.distinct_target or "hazard"
            return (
                f"SELECT COUNT(DISTINCT d.{DIM_COLS[dim]}) AS distinct_{dim}_count\nFROM disasters d{j}{self._where(e)}",
                f"Number of distinct {dim} values for {scope}.",
            )

        if intent == "DISTINCT":
            dim = e.distinct_target or e.group_by or "hazard"
            col = DIM_COLS[dim]
            sql = (
                f"SELECT d.{col} AS {dim}, COUNT(*) AS events, SUM(d.total_economic_loss_usd) AS loss_usd,\n"
                f"       SUM(d.fatalities_total) AS fatalities\n"
                f"FROM disasters d{j}{self._where(e, f'd.{col} IS NOT NULL')}\nGROUP BY 1\nORDER BY events DESC\n"
                f"LIMIT {min(e.limit or 200, self.MAX_LIMIT)}"
            )
            return sql, f"Every distinct {dim} with its event count ({scope})."

        if intent == "SUMMARY":
            return (
                "SELECT COUNT(*) AS events, COUNT(DISTINCT disaster_type) AS hazard_types,\n"
                "       COUNT(DISTINCT country_iso3) AS countries, MIN(year) AS first_year, MAX(year) AS last_year,\n"
                "       SUM(total_economic_loss_usd) AS loss_usd, SUM(fatalities_total) AS fatalities,\n"
                "       SUM(injuries_total) AS injuries\nFROM disasters",
                "Headline summary of the whole lakehouse.",
            )

        if intent == "SUBTYPE":
            sql = (
                f"SELECT d.disaster_type, d.disaster_subtype, COUNT(*) AS events,\n"
                f"       SUM(d.total_economic_loss_usd) AS loss_usd, SUM(d.fatalities_total) AS fatalities\n"
                f"FROM disasters d{j}{self._where(e, 'd.disaster_subtype IS NOT NULL')}\nGROUP BY 1, 2\n"
                f"ORDER BY events DESC\nLIMIT {self._limit(e, 50)}"
            )
            return sql, f"Disaster subtypes by frequency ({scope})."

        if intent == "TREND":
            agg = e.agg_col if e.agg_col in CORE_NUMERIC else None
            extra = f",\n       SUM({self._metric(agg)}) AS {agg}" if agg and agg not in ("total_economic_loss_usd", "fatalities_total") else ""
            series_col, series_alias = (
                ("d.state_province", "state") if len(e.states) >= 2
                else ("d.country_name", "country") if len(e.countries) >= 2
                else ("d.disaster_type", "disaster_type") if len(e.disaster_types) >= 2
                else (None, None)
            )
            if series_col:
                sql = (
                    f"SELECT d.year, {series_col} AS {series_alias}, COUNT(*) AS events, SUM(d.total_economic_loss_usd) AS loss_usd,\n"
                    f"       SUM(d.fatalities_total) AS fatalities{extra}\nFROM disasters d{j}{self._where(e, f'{series_col} IS NOT NULL')}\n"
                    f"GROUP BY 1, 2\nORDER BY 1, 2"
                )
            else:
                sql = (
                    f"SELECT d.year, COUNT(*) AS events, SUM(d.total_economic_loss_usd) AS loss_usd,\n"
                    f"       SUM(d.fatalities_total) AS fatalities{extra}\nFROM disasters d{j}{self._where(e)}\n"
                    f"GROUP BY 1\nORDER BY 1"
                )
            return sql, f"Year-by-year trend for {scope}."

        if intent == "SEASONAL":
            series_col, series_alias = (
                ("d.state_province", "state") if len(e.states) >= 2
                else ("d.country_name", "country") if len(e.countries) >= 2
                else ("d.disaster_type", "disaster_type") if len(e.disaster_types) >= 2
                else (None, None)
            )
            if series_col:
                sql = (
                    f"SELECT d.month, {series_col} AS {series_alias}, COUNT(*) AS events, SUM(d.total_economic_loss_usd) AS loss_usd,\n"
                    f"       SUM(d.fatalities_total) AS fatalities\nFROM disasters d{j}{self._where(e, f'{series_col} IS NOT NULL')}\n"
                    f"GROUP BY 1, 2\nORDER BY 1, 2"
                )
            else:
                sql = (
                    f"SELECT d.month, COUNT(*) AS events, SUM(d.total_economic_loss_usd) AS loss_usd,\n"
                    f"       SUM(d.fatalities_total) AS fatalities\nFROM disasters d{j}{self._where(e)}\nGROUP BY 1\nORDER BY 1"
                )
            return sql, f"Monthly seasonality for {scope}."

        if intent == "COUNT":
            if e.group_by:
                return self.build("GROUP_BY", e)
            multi = self._multi_dims(e)
            if multi:
                select_dims = ", ".join(f"d.{DIM_COLS[d]} AS {d}" for d in multi)
                null_guards = [f"d.{DIM_COLS[d]} IS NOT NULL" for d in multi]
                group_nums = ", ".join(str(i) for i in range(1, len(multi) + 1))
                order = "1, events DESC" if len(multi) > 1 else "events DESC"
                sql = (
                    f"SELECT {select_dims}, COUNT(*) AS events, SUM(d.total_economic_loss_usd) AS loss_usd,\n"
                    f"       SUM(d.fatalities_total) AS fatalities\n"
                    f"FROM disasters d{j}{self._where(e, *null_guards)}\nGROUP BY {group_nums}\nORDER BY {order}\n"
                    f"LIMIT {self._limit(e, 60)}"
                )
                return sql, f"Number of {scope}, broken down by {', '.join(multi)}."
            return f"SELECT COUNT(*) AS events\nFROM disasters d{j}{self._where(e)}", f"Number of {scope}."

        if intent in ("SUM", "AVG"):
            col = e.agg_col or ("fatalities_total" if intent == "SUM" and "people" in scope else "total_economic_loss_usd")
            if intent == "SUM" and col in EQ_COLS | STORM_COLS:
                intent = "AVG"
            fn = "SUM" if intent == "SUM" else "AVG"
            metric = self._metric(col)
            j = self._joins(e, force_eq=col in EQ_COLS, force_storm=col in STORM_COLS, force_wf=col in WF_COLS)
            alias = ("total_" if fn == "SUM" else "avg_") + ALIASES.get(col, col)
            expr = f"ROUND({fn}({metric}), 2)" if fn == "AVG" else f"SUM({metric})"
            word = "Total" if fn == "SUM" else "Average"
            if e.group_by:
                dcol = DIM_COLS[e.group_by]
                sql = (
                    f"SELECT d.{dcol} AS {e.group_by}, COUNT(*) AS events, {expr} AS {alias}\n"
                    f"FROM disasters d{j}{self._where(e, f'd.{dcol} IS NOT NULL')}\nGROUP BY 1\n"
                    f"ORDER BY {'1' if e.group_by in ('year', 'month') else f'{alias} {e.order_dir} NULLS LAST'}\n"
                    f"LIMIT {self._limit(e, 25)}"
                )
                return sql, f"{word} {LABELS.get(col, col)} by {e.group_by} ({scope})."
            multi = self._multi_dims(e)
            if multi:
                select_dims = ", ".join(f"d.{DIM_COLS[d]} AS {d}" for d in multi)
                null_guards = [f"d.{DIM_COLS[d]} IS NOT NULL" for d in multi]
                group_nums = ", ".join(str(i) for i in range(1, len(multi) + 1))
                sql = (
                    f"SELECT {select_dims}, COUNT(*) AS events, {expr} AS {alias}\n"
                    f"FROM disasters d{j}{self._where(e, *null_guards)}\nGROUP BY {group_nums}\n"
                    f"ORDER BY {alias} {e.order_dir} NULLS LAST\nLIMIT {self._limit(e, 60)}"
                )
                return sql, f"{word} {LABELS.get(col, col)} by {', '.join(multi)} ({scope})."
            sql = f"SELECT {expr} AS {alias}, COUNT(*) AS events\nFROM disasters d{j}{self._where(e)}"
            return sql, f"{word} {LABELS.get(col, col)} for {scope}."

        if intent == "GROUP_BY":
            dim = e.group_by or ("state" if e.states else "country" if e.countries else "hazard")
            col = DIM_COLS[dim]
            order = "1" if dim in ("year", "month") else (TIER_ORDER.replace("d.severity_tier", "severity") if dim == "severity" else f"events {e.order_dir}")
            sql = (
                f"SELECT d.{col} AS {dim}, COUNT(*) AS events, SUM(d.total_economic_loss_usd) AS loss_usd,\n"
                f"       SUM(d.fatalities_total) AS fatalities\n"
                f"FROM disasters d{j}{self._where(e, f'd.{col} IS NOT NULL')}\nGROUP BY 1\nORDER BY {order}\n"
                f"LIMIT {self._limit(e, 25 if dim not in ('state', 'country') else 60)}"
            )
            return sql, f"{scope[0].upper() + scope[1:]} grouped by {dim}."

        if intent == "ORDER_RANK":
            dim = e.group_by if e.group_by in ("country", "state", "year", "month", "hazard", "subtype") else (
                "state" if (e.states or (e.disaster_types and "EARTHQUAKE" not in e.disaster_types)) else "country"
            )
            col = DIM_COLS[dim]
            rank_by = {"total_economic_loss_usd": "loss_usd", "fatalities_total": "fatalities", "injuries_total": "injuries"}.get(
                e.order_col or e.agg_col or "", "events"
            )
            sql = (
                f"SELECT d.{col} AS {dim}, COUNT(*) AS events, SUM(d.total_economic_loss_usd) AS loss_usd,\n"
                f"       SUM(d.fatalities_total) AS fatalities, SUM(d.injuries_total) AS injuries\n"
                f"FROM disasters d{j}{self._where(e, f'd.{col} IS NOT NULL')}\nGROUP BY 1\n"
                f"ORDER BY {rank_by} {e.order_dir}\nLIMIT {limit}"
            )
            return sql, f"{dim.title()} ranked by {rank_by.replace('_', ' ')} ({scope})."

        if intent in ("MAX_MIN", "TOP_N", "JOIN_EARTHQUAKE") and (
            e.order_col == "magnitude" or e.agg_col in EQ_COLS or intent == "JOIN_EARTHQUAKE"
        ) and (not e.disaster_types or e.disaster_types == ["EARTHQUAKE"]):
            j = self._joins(e, force_eq=True)
            sort = "e.focal_depth_km" if e.agg_col == "focal_depth_km" else "e.magnitude"
            sql = (
                f"SELECT d.event_id, d.event_name, d.country_name, strftime(d.start_time_utc, '%Y-%m-%d') AS date,\n"
                f"       e.magnitude, e.magnitude_type, e.focal_depth_km, e.mmi_intensity, e.alert_level,\n"
                f"       e.tsunami_flag, d.latitude, d.longitude\n"
                f"FROM disasters d{j}{self._where(e)}\nORDER BY {sort} {e.order_dir} NULLS LAST\nLIMIT {limit}"
            )
            return sql, f"Earthquakes ({scope}) ranked by {sort.split('.')[1].replace('_', ' ')}."

        if intent == "JOIN_STORM" or (intent in ("TOP_N", "MAX_MIN") and (e.ef_scale or e.agg_col in STORM_COLS)):
            j = self._joins(e, force_storm=True)
            sort = self._metric(e.agg_col) if e.agg_col in STORM_COLS else (
                f"d.{e.order_col}" if e.order_col in CORE_NUMERIC | {"start_time_utc"} else "d.total_economic_loss_usd"
            )
            sql = (
                f"SELECT {self._EVENT_COLS},\n       s.tornado_f_scale, s.tornado_length_miles, s.wind_speed_gust_knots,\n"
                f"       s.hail_size_inches, s.flood_cause\nFROM disasters d{j}{self._where(e)}\n"
                f"ORDER BY {sort} {e.order_dir} NULLS LAST\nLIMIT {limit}"
            )
            return sql, f"Storm/flood events ({scope}) with hazard metrics."

        if intent == "COMPARE":
            if e.group_by in ("year", "month") or e.wants_diff:
                dim = e.group_by if e.group_by in ("year", "month") else "year"
                dcol = DIM_COLS[dim]
                agg = e.agg_col if e.agg_col in CORE_NUMERIC else None
                metric_suffix = ALIASES.get(agg, agg) if agg else "events"

                def _agg_expr(cond: str | None = None) -> str:
                    f_clause = f" FILTER (WHERE {cond})" if cond else ""
                    if agg:
                        return f"COALESCE(SUM({self._metric(agg)}){f_clause}, 0)"
                    return f"COUNT(*){f_clause}"

                def _slug(val: str) -> str:
                    return "".join(ch if ch.isalnum() else "_" for ch in val.lower()).strip("_")

                if len(e.states) == 2:
                    a, b = e.states[0], e.states[1]
                    col_cmp, ca, cb = "d.state_province", a, b
                    aa, ab = f"{_slug(a)}_{metric_suffix}", f"{_slug(b)}_{metric_suffix}"
                elif len(e.countries) == 2:
                    a, b = e.countries[0], e.countries[1]
                    col_cmp, ca, cb = "d.country_iso3", a, b
                    aa, ab = f"{_slug(self.country_names.get(a, a))}_{metric_suffix}", f"{_slug(self.country_names.get(b, b))}_{metric_suffix}"
                elif len(e.disaster_types) == 2:
                    a, b = e.disaster_types[0], e.disaster_types[1]
                    col_cmp, ca, cb = "d.disaster_type", a, b
                    aa, ab = f"{_slug(a)}_{metric_suffix}", f"{_slug(b)}_{metric_suffix}"
                else:
                    col_cmp = None

                if col_cmp is not None:
                    ea = _agg_expr(f"{col_cmp} = {lit(ca)}")
                    eb = _agg_expr(f"{col_cmp} = {lit(cb)}")
                    order_sql = f"difference {e.diff_dir}, 1 ASC" if e.wants_diff else "1 ASC"
                    sql = (
                        f"SELECT d.{dcol} AS {dim},\n"
                        f"       {ea} AS {aa},\n"
                        f"       {eb} AS {ab},\n"
                        f"       ABS({ea} - {eb}) AS difference\n"
                        f"FROM disasters d{j}{self._where(e)}\nGROUP BY 1\nORDER BY {order_sql}"
                    )
                    label_word = "Yearly" if dim == "year" else "Monthly"
                    return sql, f"{label_word} comparison ({scope})."

                group_col = "d.state_province" if len(e.states) >= 2 else ("d.country_name" if len(e.countries) >= 2 else "d.disaster_type")
                group_alias = "state" if len(e.states) >= 2 else ("country" if len(e.countries) >= 2 else "hazard")
                sql = (
                    f"SELECT d.{dcol} AS {dim}, {group_col} AS {group_alias}, {_agg_expr()} AS {metric_suffix}\n"
                    f"FROM disasters d{j}{self._where(e)}\nGROUP BY 1, 2\nORDER BY 1, 3 DESC"
                )
                return sql, f"Temporal comparison ({scope})."

            if len(e.states) >= 2 or len(e.countries) >= 2:
                col, label = ("state_province", "state") if len(e.states) >= 2 else ("country_name", "country")
                sql = (
                    f"SELECT d.{col} AS {label}, d.disaster_type, COUNT(*) AS events,\n"
                    f"       SUM(d.total_economic_loss_usd) AS loss_usd, SUM(d.fatalities_total) AS fatalities\n"
                    f"FROM disasters d{j}{self._where(e)}\nGROUP BY 1, 2\nORDER BY 1, events DESC"
                )
                return sql, f"Side-by-side comparison ({scope})."
            sql = (
                f"SELECT d.disaster_type, COUNT(*) AS events, SUM(d.total_economic_loss_usd) AS loss_usd,\n"
                f"       SUM(d.fatalities_total) AS fatalities, SUM(d.injuries_total) AS injuries,\n"
                f"       ROUND(AVG(d.total_economic_loss_usd), 0) AS avg_loss_usd\n"
                f"FROM disasters d{j}{self._where(e)}\nGROUP BY 1\nORDER BY events DESC"
            )
            return sql, f"Hazard comparison ({scope})."

        if intent in ("TOP_N", "MAX_MIN", "FILTER") and (e.agg_col in WF_COLS or any(c in WF_COLS for c, _, _ in e.metric_ops)):
            j = self._joins(e, force_wf=True)
            wf_op_col = next((c for c, _, _ in e.metric_ops if c in WF_COLS), None)
            sort = self._metric(e.agg_col if e.agg_col in WF_COLS else (wf_op_col or "acres_burned"))
            sql = (
                f"SELECT {self._EVENT_COLS},\n       w.acres_burned, w.fire_cause, w.fire_weather_risk_score, w.risk_tier\n"
                f"FROM disasters d{j}{self._where(e)}\nORDER BY {sort} {e.order_dir} NULLS LAST\nLIMIT {limit}"
            )
            return sql, f"Wildfire events ({scope}) with burned area and fire-weather risk."

        # TOP_N / MAX_MIN / FILTER: individual events.
        order_col = e.order_col if e.order_col in CORE_NUMERIC | {"start_time_utc"} else (
            e.agg_col if e.agg_col in CORE_NUMERIC else None
        )
        if order_col is None:
            order_col = "total_economic_loss_usd" if intent in ("TOP_N", "MAX_MIN") else "start_time_utc"
        default_limit = 1 if intent == "MAX_MIN" and self.singular else (10 if intent != "FILTER" else 50)
        sql = (
            f"SELECT {self._EVENT_COLS}, d.latitude, d.longitude\nFROM disasters d{j}{self._where(e)}\n"
            f"ORDER BY d.{order_col} {e.order_dir} NULLS LAST, d.start_time_utc DESC\n"
            f"LIMIT {self._limit(e, default_limit)}"
        )
        what = LABELS.get(order_col, "date")
        return sql, f"{scope[0].upper() + scope[1:]} ordered by {what} ({'highest' if e.order_dir == 'DESC' else 'lowest'} first)."
