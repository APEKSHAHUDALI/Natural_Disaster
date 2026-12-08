"""Natural-language question answering over the lakehouse.

Pipeline: scope checks -> entity extraction -> data-availability check ->
intent classification + structural overrides -> calibrated confidence ->
SQL generation (Claude when configured, deterministic rules otherwise) ->
AST guard -> sandboxed execution -> chart suggestion.
"""
from __future__ import annotations

import logging
import re
import time
from typing import Literal

from ..config import Settings
from ..pipeline.geo import iso3_to_name
from ..store import QueryTimeout, Store, StoreError
from .charts import suggest_chart
from .entities import Entities, EntityExtractor
from .guard import UnsafeSQL, guard_sql
from .intent import IntentClassifier
from .llm import ClaudeSQLProvider, LLMUnavailable
from .sqlgen import SQLBuilder
from .vocab import OUT_OF_SCOPE, UNSUPPORTED_FEATURES

log = logging.getLogger(__name__)

Mode = Literal["auto", "rules", "llm"]

EXAMPLES = [
    "How many tornadoes hit Texas in 2023?",
    "Top 10 deadliest floods",
    "Which states had more than 500 hail events?",
    "Average earthquake magnitude in Japan",
    "Show yearly economic loss from severe storms",
    "Earthquakes with magnitude above 7",
    "Compare Kansas and Oklahoma",
    "Which month has the most tornadoes?",
    "EF3+ tornadoes since 2021",
    "Total property damage from floods in Louisiana",
    "Wildfires followed by floods within 55 km and 365 days, grouped by state",
]


def _hazard_label(h: str) -> str:
    return h.lower().replace("_", " ")


class NLQEngine:
    def __init__(self, store: Store, settings: Settings | None = None) -> None:
        self.store = store
        self.settings = settings or store.settings
        countries = {
            r["iso3"]: r["name"]
            for r in store.records(
                "SELECT country_iso3 AS iso3, any_value(country_name) AS name FROM disasters "
                "WHERE country_iso3 IS NOT NULL GROUP BY 1"
            )
        }
        self.country_names = countries
        self.extractor = EntityExtractor(countries)
        self.classifier = IntentClassifier(use_embeddings=self.settings.use_embeddings)
        self.builder = SQLBuilder()
        self.builder.country_names = countries
        self._country_hazards: dict[str, set[str]] = {}
        for r in store.records("SELECT country_iso3 AS c, disaster_type AS h FROM disasters WHERE country_iso3 IS NOT NULL GROUP BY 1, 2"):
            self._country_hazards.setdefault(r["c"], set()).add(r["h"])
        self._state_hazards: dict[str, set[str]] = {}
        for r in store.records("SELECT state_province AS s, disaster_type AS h FROM disasters WHERE state_province IS NOT NULL GROUP BY 1, 2"):
            self._state_hazards.setdefault(r["s"], set()).add(r["h"])
        self._llm: ClaudeSQLProvider | None = None
        self.llm_error: str | None = None
        if self.settings.llm_enabled:
            try:
                self._llm = ClaudeSQLProvider(self.settings.llm_model)
            except LLMUnavailable as exc:
                self.llm_error = str(exc)

    @property
    def llm_available(self) -> bool:
        return self._llm is not None

    def capabilities(self) -> dict:
        return {
            "intent_backend": self.classifier.backend,
            "llm_available": self.llm_available,
            "llm_model": self.settings.llm_model if self.llm_available else None,
            "llm_error": self.llm_error,
            "examples": EXAMPLES,
        }

    # ------------------------------------------------------------------ routing
    def _resolve_intent(self, text: str, e: Entities, intent: str, score: float) -> tuple[str, float, list[str]]:
        t = text.lower()
        why: list[str] = []

        def force(new: str, s: float, reason: str) -> None:
            nonlocal intent, score
            intent, score = new, max(score, s)
            why.append(reason)

        rank_dim = re.search(
            r"\b(?:top|\d+|which|what)\s+(?:\w+\s+){0,2}?(states?|countries|country|years?|sub-?types?|hazards?|disaster types?|types? of disasters?|kinds? of disasters?)\b",
            t,
        )
        if e.cascade:
            force("CASCADE", 0.95, "spatio-temporal hazard cascade")
        elif e.co_occur:
            force("CO_OCCURRENCE", 0.95, "multi-hazard co-occurrence")
        elif e.having:
            force("GROUP_HAVING", 0.9, "threshold on a grouped count")
        elif e.is_distinct_count:
            force("COUNT_DISTINCT", 0.9, "count of distinct values")
        elif (
            re.search(r"\b(compare|comparison|versus|vs\.?|difference between)\b", t)
            or (e.wants_diff and max(len(e.disaster_types), len(e.states), len(e.countries)) >= 2)
        ):
            force("COMPARE", 0.85, "comparison keyword")
        elif re.search(r"\b(average|mean|typical)\b", t):
            force("AVG", 0.85, "average keyword")
        elif e.group_by == "month" or re.search(r"\b(season\w*|time of (the )?year|which month|what month)\b", t):
            force("SEASONAL", 0.85, "seasonality / month grouping")
        elif rank_dim and re.search(r"\b(most|least|top|highest|lowest|rank\w*|worst|fewest|deadliest|costliest|largest|biggest)\b", t):
            word = rank_dim.group(1)
            e.group_by = (
                "state" if word.startswith("state")
                else "country" if word.startswith("countr")
                else "year" if word.startswith("year")
                else "subtype" if "sub" in word
                else "hazard"
            )
            if e.group_by == "hazard" and not e.order_col and re.search(r"deadl|fatal", t):
                e.order_col = "fatalities_total"
            force("ORDER_RANK", 0.85, f"ranking of {e.group_by}s")
        elif re.search(r"\b(trend|over the years|over time|year over year|yearly|annual(ly)?|per year|each year|by year)\b", t) or e.group_by == "year":
            force("TREND", 0.85, "time-series keyword")
        elif re.search(r"\b(rank\w*|sorted by|order(ed)? by)\b", t):
            force("ORDER_RANK", 0.8, "ranking keyword")
        elif re.search(r"\b(summary|overview|statistics|how big|how many records|what data)\b", t) and not e.disaster_types:
            force("SUMMARY", 0.85, "summary keyword")
        elif re.search(r"\bsub-?types?\b", t):
            force("SUBTYPE", 0.85, "subtype keyword")
        elif e.distinct_target and re.search(r"\b(list|what|which|show|available|all|distinct|different|kinds|types)\b", t) and not e.limit:
            force("DISTINCT", 0.85, "list of distinct values")
        elif e.group_by:
            if re.search(r"\b(total|sum|how much)\b", t) and e.agg_col:
                force("SUM", 0.85, "total grouped by dimension")
            else:
                force("GROUP_BY", 0.85, f"grouped by {e.group_by}")
        elif re.search(r"\b(how many people|how many (were )?(killed|died|injured|dead|hurt))\b", t):
            e.agg_col = e.agg_col if e.agg_col in ("fatalities_total", "injuries_total") else "fatalities_total"
            force("SUM", 0.85, "casualty total")
        elif re.search(r"\b(total|sum|combined|how much|overall)\b", t) and e.agg_col and not e.limit:
            force("SUM", 0.85, "total of a metric")
        elif re.search(r"\b(how many|number of|count|how often|frequency)\b", t):
            force("COUNT", 0.85, "count keyword")
        elif e.limit or re.search(r"\b(deadliest|costliest|most expensive|strongest|largest|biggest|worst|most damaging|most destructive|longest|highest|lowest|most recent|latest)\b", t):
            force("TOP_N" if e.limit else "MAX_MIN", 0.8, "superlative / top-N")
        if intent in ("FILTER", "UNCLEAR", "TOP_N", "MAX_MIN") and (e.magnitude_op or e.depth_op or e.tsunami_only):
            force("JOIN_EARTHQUAKE", 0.8, "seismic threshold")
        if intent in ("FILTER", "UNCLEAR", "TOP_N", "MAX_MIN") and (
            e.ef_scale or e.agg_col in ("hail_size_inches", "wind_speed_gust_knots")
            or any(c in ("hail_size_inches", "wind_speed_gust_knots") for c, _, _ in e.metric_ops)
        ):
            force("JOIN_STORM", 0.8, "storm metric")
        if intent == "CASCADE" and not e.cascade:
            force("TOP_N" if e.limit else "FILTER", 0.7, "not a hazard cascade")
        if intent == "CO_OCCURRENCE" and not (e.co_occur and len(e.disaster_types) >= 2):
            force("GROUP_BY" if e.group_by else "FILTER", 0.7, "not a multi-hazard co-occurrence")
        if intent == "COMPARE" and not why and max(len(e.disaster_types), len(e.states), len(e.countries)) < 2:
            force("FILTER", 0.6, "no second item to compare")
        if intent == "UNCLEAR" and (e.disaster_types or e.states or e.countries) and e.count() >= 1:
            force("FILTER", 0.6, "entities without explicit intent")
        return intent, score, why

    def _confidence(self, text: str, intent: str, score: float, e: Entities, overridden: bool) -> dict:
        words = len(text.split())
        n_entities = e.count()
        intent_signal = min(1.0, score / (0.55 if self.classifier.backend == "tfidf" else 0.75))
        entity_signal = min(1.0, 0.45 + 0.15 * n_entities)
        penalty = 0.0
        if words <= 2:
            penalty += 0.15
        if intent == "FILTER" and n_entities == 0:
            penalty += 0.3
        if intent == "UNCLEAR":
            penalty += 0.4
        structural = 0.9 if overridden else 0.7
        overall = max(0.0, min(1.0, 0.4 * intent_signal + 0.3 * entity_signal + 0.3 * structural - penalty))
        label = "high" if overall >= 0.75 else "medium" if overall >= 0.55 else "low"
        return {
            "overall": round(overall, 3),
            "label": label,
            "intent_signal": round(intent_signal, 3),
            "entity_signal": round(entity_signal, 3),
            "structural_rule": overridden,
            "ambiguity_penalty": round(penalty, 3),
            "entities_found": n_entities,
        }

    def _availability(self, e: Entities) -> tuple[str | None, str | None]:
        """Return (message, hint) when the requested slice cannot exist in this dataset."""
        if e.unsupported_hazards and not e.disaster_types:
            haz = ", ".join(e.unsupported_hazards)
            return (
                f"This lakehouse does not contain {haz}.",
                "Covered hazards: earthquakes (USGS), floods (NOAA/GDACS/DFO), severe storms "
                "(NOAA/GDACS), wildfires (NIFC/NOAA/GDACS), landslides (NOAA/NASA GLC), "
                "tornadoes (NOAA/NTP Canada), and hail (NOAA US/Canadian Hail DB).",
            )
        if e.unknown_countries:
            iso = e.unknown_countries[0]
            name = iso3_to_name(iso) or iso
            return (
                f"{name} is not represented in the available records, so a reliable answer for it cannot be given.",
                f"Records cover {len(self.country_names)} countries and territories across all tracked hazards.",
            )
        for iso in e.countries:
            have = self._country_hazards.get(iso, set())
            missing = [h for h in e.disaster_types if h not in have]
            if missing:
                name = self.country_names.get(iso, iso)
                return (
                    f"{name} has no {', '.join(_hazard_label(m) for m in missing)} records in this dataset.",
                    f"Available for {name}: {', '.join(_hazard_label(h) for h in sorted(have)) or 'nothing'}.",
                )
        for state in e.states:
            have = self._state_hazards.get(state, set())
            missing = [h for h in e.disaster_types if h not in have]
            if missing:
                return (
                    f"{state} has no {', '.join(_hazard_label(m) for m in missing)} records in this dataset.",
                    f"Available for {state}: {', '.join(_hazard_label(h) for h in sorted(have)) or 'nothing'}.",
                )
        return None, None

    def _caveats(self, e: Entities, sql: str) -> list[str]:
        notes = []
        s = sql.lower()
        quake = "earthquake" in s or e.disaster_types == ["EARTHQUAKE"] or not e.disaster_types
        if quake and any(k in s for k in ("loss", "fatalit", "injur")) and (e.disaster_types == ["EARTHQUAKE"] or "earthquake_metrics" in s):
            notes.append("USGS earthquake records carry no loss or casualty data, so those figures read as zero.")
        if "tsunami_flag" in s:
            notes.append("tsunami_flag marks USGS tsunami messaging for an oceanic event, not a confirmed tsunami.")
        if e.countries and any(c != "USA" and self._country_hazards.get(c) == {"EARTHQUAKE"} for c in e.countries) and not e.disaster_types:
            notes.append("For the selected country, this dataset contains earthquakes only.")
        return notes

    # ------------------------------------------------------------------ public
    def ask(self, question: str, mode: Mode = "auto") -> dict:
        t0 = time.perf_counter()
        text = (question or "").strip()
        base = {
            "question": text, "status": "ok", "provider": "rules", "intent": None, "explanation": "",
            "sql": None, "columns": [], "rows": [], "row_count": 0, "truncated": False, "chart": None,
            "confidence": None, "entities": {}, "caveats": [], "warnings": [], "hint": None, "elapsed_ms": 0.0,
        }

        def done(**kw) -> dict:
            base.update(kw)
            base["elapsed_ms"] = round((time.perf_counter() - t0) * 1000, 1)
            return base

        if not text:
            return done(status="clarify", explanation="Ask a question about the disaster records.", hint=" · ".join(EXAMPLES[:3]))
        if len(text) > 500:
            return done(status="clarify", explanation="Please keep questions under 500 characters.")
        tl = text.lower()
        if re.match(r"^\s*(select|with|drop|delete|insert|update|alter|create|truncate|attach|copy|pragma|set)\b", tl):
            return done(
                status="rejected",
                explanation="This box takes plain-English questions. Use the SQL console for read-only SQL; "
                "statements that modify data are never executed.",
            )
        if any(re.search(p, tl) for p in OUT_OF_SCOPE):
            return done(
                status="out_of_scope",
                explanation="That question is outside this dataset, which covers natural-disaster events from 2018 to 2024.",
                hint="Try: " + EXAMPLES[0],
            )
        for pat, label in UNSUPPORTED_FEATURES:
            if re.search(pat, tl):
                return done(
                    status="unsupported",
                    explanation=f"The dataset does not record {label}.",
                    hint="Available measures: event counts, fatalities, injuries, property/crop/total economic loss, "
                    "magnitude, depth, PAGER alert, EF scale, hail size, wind gust, duration.",
                )

        e = self.extractor.extract(text)
        base["entities"] = e.to_dict()
        msg, hint = self._availability(e)
        if msg:
            return done(status="no_data", explanation=msg, hint=hint)

        # LLM first when requested/available; deterministic rules as the fallback.
        if mode in ("auto", "llm") and self._llm is not None:
            try:
                answer = self._llm.generate(text)
                if not answer.answerable:
                    return done(status="unsupported", provider="llm", explanation=answer.explanation, caveats=answer.caveats)
                sql = guard_sql(answer.sql, max_limit=self.settings.max_result_rows)
                res = self.store.run(sql)
                return done(
                    provider="llm", intent="LLM", sql=sql, explanation=answer.explanation, columns=res.columns,
                    rows=res.rows, row_count=len(res.rows), truncated=res.truncated,
                    chart=suggest_chart(res.columns, res.rows), caveats=answer.caveats,
                    confidence={"overall": None, "label": "model", "model": answer.model},
                    status="ok" if res.rows else "empty",
                )
            except (LLMUnavailable, UnsafeSQL, StoreError) as exc:
                base["warnings"].append(f"Claude path failed ({exc}); answered with the rule-based engine.")
        elif mode == "llm":
            base["warnings"].append(f"Claude is not configured ({self.llm_error or 'no API key'}); used the rule-based engine.")

        neutral = text
        for iso in e.countries:
            name = self.country_names.get(iso)
            if name:
                neutral = re.sub(re.escape(name), "this country", neutral, flags=re.IGNORECASE)
        for st in e.states:
            neutral = re.sub(r"\b" + re.escape(st) + r"\b", "this state", neutral, flags=re.IGNORECASE)
        intent, score, ranked = self.classifier.classify(text, neutral)
        intent, score, reasons = self._resolve_intent(text, e, intent, score)
        conf = self._confidence(text, intent, score, e, bool(reasons))
        conf["alternatives"] = [{"intent": i, "score": round(s, 3)} for i, s in ranked]
        conf["reasons"] = reasons
        base["confidence"] = conf
        base["intent"] = intent
        if intent == "UNCLEAR" or conf["overall"] < 0.35:
            return done(
                status="clarify",
                explanation="I couldn't map that to a query with enough confidence. Try naming a hazard, place, year or measure.",
                hint="Examples: " + " · ".join(EXAMPLES[:4]),
            )

        self.builder.singular = bool(re.search(r"\b(the|single)\s+(deadliest|costliest|most expensive|strongest|largest|biggest|worst|longest|most destructive)\b", tl))
        sql, explanation = self.builder.build(intent, e)
        try:
            sql = guard_sql(sql, max_limit=self.settings.max_result_rows)
            res = self.store.run(sql)
        except QueryTimeout as exc:
            return done(status="error", sql=sql, explanation=f"The query timed out ({exc}).")
        except (UnsafeSQL, StoreError) as exc:
            log.exception("rule-based SQL failed for %r", text)
            return done(status="error", sql=sql, explanation=f"Query failed: {exc}")
        empty = not res.rows or (len(res.rows) == 1 and res.columns == ["events"] and res.rows[0][0] == 0)
        if not empty and intent == "COMPARE" and e.wants_diff and "difference" in res.columns:
            top_period = res.rows[0][0]
            top_diff = res.rows[0][res.columns.index("difference")]
            diff_txt = f"{top_diff:,.0f}" if isinstance(top_diff, (int, float)) else str(top_diff)
            superlative = "smallest" if e.diff_dir == "ASC" else "largest"
            explanation = f"{explanation} {top_period} had the {superlative} difference ({diff_txt})."
        return done(
            status="empty" if empty else "ok",
            sql=sql,
            explanation=explanation if not empty else explanation + " No matching events were found.",
            columns=res.columns,
            rows=res.rows,
            row_count=len(res.rows),
            truncated=res.truncated,
            chart=suggest_chart(res.columns, res.rows),
            caveats=self._caveats(e, sql),
        )

    def run_sql(self, sql: str) -> dict:
        """Execute analyst-supplied SQL through the same guard and sandbox."""
        t0 = time.perf_counter()
        try:
            safe = guard_sql(sql, max_limit=self.settings.max_result_rows)
            res = self.store.run(safe)
        except UnsafeSQL as exc:
            return {"status": "rejected", "error": str(exc), "sql": sql}
        except QueryTimeout as exc:
            return {"status": "error", "error": f"timed out: {exc}", "sql": sql}
        except StoreError as exc:
            return {"status": "error", "error": str(exc), "sql": sql}
        return {
            "status": "ok", "sql": safe, "columns": res.columns, "rows": res.rows, "row_count": len(res.rows),
            "truncated": res.truncated, "chart": suggest_chart(res.columns, res.rows),
            "elapsed_ms": round((time.perf_counter() - t0) * 1000, 1),
        }
