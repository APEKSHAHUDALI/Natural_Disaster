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
PLURAL = {
    "EARTHQUAKE": "earthquakes", "FLOOD": "floods", "TORNADO": "tornadoes", "SEVERE_STORM": "severe storms",
    "HAIL": "hail events", "LANDSLIDE": "landslides",
}
MONTH_NAMES = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
ALIASES = {
    "total_economic_loss_usd": "loss_usd", "property_damage_usd": "property_damage_usd",
    "crop_damage_usd": "crop_damage_usd", "fatalities_total": "fatalities", "injuries_total": "injuries",
    "duration_hours": "duration_hours", "magnitude": "magnitude", "focal_depth_km": "depth_km",
    "mmi_intensity": "mmi", "hail_size_inches": "hail_size_in", "wind_speed_gust_knots": "wind_gust_kt",
    "tornado_length_miles": "path_length_mi",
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

    def _joins(self, e: Entities, force_eq: bool = False, force_storm: bool = False) -> str:
        joins = []
        if force_eq or e.magnitude_op or e.depth_op or e.tsunami_only or e.agg_col in EQ_COLS or e.order_col == "magnitude":
            joins.append("JOIN earthquake_metrics e ON e.event_id = d.event_id")
        if force_storm or e.ef_scale or e.agg_col in STORM_COLS or any(c in STORM_COLS for c, _, _ in e.metric_ops):
            joins.append("JOIN storm_metrics s ON s.event_id = d.event_id")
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
        return f"d.{col}"

    country_names: dict[str, str] = {}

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
            if len(e.disaster_types) >= 2:
                sql = (
                    f"SELECT d.year, d.disaster_type, COUNT(*) AS events, SUM(d.total_economic_loss_usd) AS loss_usd,\n"
                    f"       SUM(d.fatalities_total) AS fatalities{extra}\nFROM disasters d{j}{self._where(e)}\n"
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
            sql = (
                f"SELECT d.month, COUNT(*) AS events, SUM(d.total_economic_loss_usd) AS loss_usd,\n"
                f"       SUM(d.fatalities_total) AS fatalities\nFROM disasters d{j}{self._where(e)}\nGROUP BY 1\nORDER BY 1"
            )
            return sql, f"Monthly seasonality for {scope}."

        if intent == "COUNT":
            if e.group_by:
                return self.build("GROUP_BY", e)
            return f"SELECT COUNT(*) AS events\nFROM disasters d{j}{self._where(e)}", f"Number of {scope}."

        if intent in ("SUM", "AVG"):
            col = e.agg_col or ("fatalities_total" if intent == "SUM" and "people" in scope else "total_economic_loss_usd")
            if intent == "SUM" and col in EQ_COLS | STORM_COLS:
                intent = "AVG"
            fn = "SUM" if intent == "SUM" else "AVG"
            metric = self._metric(col)
            j = self._joins(e, force_eq=col in EQ_COLS, force_storm=col in STORM_COLS)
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
