"""Entity extraction for the rule-based engine.

Fixes over the legacy extractor:
* "us" no longer matches the United States ("tell us about floods");
  "South/Central/Latin America" no longer matches the US either.
* US states are matched longest-first with masking, and compared with ``=``
  rather than ``ILIKE '%Virginia%'`` (which also matched West Virginia).
* Countries resolve to ISO3 codes, so SQL never embeds free-form names.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from ..pipeline.geo import US_STATES
from .vocab import (
    COUNTRY_ALIASES,
    DISASTER_SYNONYMS,
    KNOWN_COUNTRIES,
    MONTHS,
    UNSUPPORTED_HAZARDS,
    WORD_NUMBERS,
)

_NUM = r"(?:\d+(?:\.\d+)?|" + "|".join(sorted(WORD_NUMBERS, key=len, reverse=True)) + r")"
_OP_MAP = {
    ">=": ">=", ">": ">", "<=": "<=", "<": "<", "=": "=",
    "greater than": ">", "more than": ">", "above": ">", "over": ">", "exceeding": ">", "exceed": ">",
    "below": "<", "under": "<", "less than": "<", "fewer than": "<", "shallower than": "<",
    "deeper than": ">", "at least": ">=", "at most": "<=", "no more than": "<=", "exactly": "=",
    "of": ">=", "larger than": ">", "bigger than": ">", "longer than": ">", "stronger than": ">",
    "smaller than": "<", "shorter than": "<", "weaker than": "<", "or more": ">=",
}
_OP = (
    r"(>=|>|<=|<|=|greater than|more than|larger than|bigger than|longer than|stronger than|above|over|"
    r"exceeding|exceed|below|under|less than|smaller than|shorter than|weaker than|fewer than|"
    r"shallower than|deeper than|at least|at most|no more than|exactly)"
)
_STATE_NAMES = sorted({v for v in US_STATES.values()}, key=len, reverse=True)


def parse_num(token: str) -> float | None:
    tok = token.strip().lower().replace(",", "")
    if tok in WORD_NUMBERS:
        return float(WORD_NUMBERS[tok])
    try:
        return float(tok)
    except ValueError:
        return None


def _money(value: str, unit: str | None) -> float:
    mult = {"b": 1e9, "billion": 1e9, "m": 1e6, "million": 1e6, "k": 1e3, "thousand": 1e3}.get(
        (unit or "").lower(), 1.0
    )
    return float(value) * mult


@dataclass
class Entities:
    disaster_types: list[str] = field(default_factory=list)
    unsupported_hazards: list[str] = field(default_factory=list)
    countries: list[str] = field(default_factory=list)  # ISO3 present in data
    unknown_countries: list[str] = field(default_factory=list)  # recognised, absent from data
    states: list[str] = field(default_factory=list)
    years: list[int] = field(default_factory=list)
    year_range: tuple[int, int] | None = None
    year_op: tuple[str, int] | None = None
    months: list[int] = field(default_factory=list)
    severity: list[str] = field(default_factory=list)
    limit: int | None = None
    magnitude_op: tuple[str, float] | None = None
    depth_op: tuple[str, float] | None = None
    tsunami_only: bool = False
    ef_scale: list[str] = field(default_factory=list)
    fatalities_op: tuple[str, int] | None = None
    loss_op: tuple[str, float] | None = None
    metric_ops: list[tuple[str, str, float]] = field(default_factory=list)  # (column, op, value)
    group_by: str | None = None  # dimension key
    having: dict | None = None
    distinct_target: str | None = None
    is_distinct_count: bool = False
    agg_col: str | None = None
    order_col: str | None = None
    order_dir: str = "DESC"
    wants_diff: bool = False
    diff_dir: str = "DESC"

    def count(self) -> int:
        signals = [
            self.disaster_types, self.countries, self.states, self.years or self.year_range or self.year_op,
            self.months, self.severity, self.limit, self.magnitude_op or self.depth_op or self.tsunami_only
            or self.ef_scale, self.fatalities_op or self.loss_op, self.group_by, self.having,
            self.distinct_target, self.agg_col, self.metric_ops, self.wants_diff,
        ]
        return sum(1 for s in signals if s)

    def to_dict(self) -> dict:
        return {k: v for k, v in self.__dict__.items() if v not in (None, [], False) or k == "order_dir"}


class EntityExtractor:
    def __init__(self, countries: dict[str, str]) -> None:
        """``countries`` maps ISO3 -> display name for countries present in the data."""
        self.present = countries
        lookup: dict[str, str] = {name.lower(): iso for iso, name in countries.items() if name}
        for alias, iso in {**KNOWN_COUNTRIES, **COUNTRY_ALIASES}.items():
            lookup.setdefault(alias, iso)
        # Never let a US state name act as a country alias (e.g. "Georgia" the state).
        for state in US_STATES.values():
            lookup.pop(state.lower(), None)
        self._country_patterns = [
            (re.compile(r"(?<![\w.])" + re.escape(alias) + r"(?![\w])"), iso)
            for alias, iso in sorted(lookup.items(), key=lambda kv: -len(kv[0]))
            if len(alias) >= 3
        ]

    def extract(self, text: str) -> Entities:
        t = " " + text.lower().strip() + " "
        e = Entities()

        # 1. Hazard types, longest synonym first, masking matches.
        masked = t
        for syn in sorted(DISASTER_SYNONYMS, key=len, reverse=True):
            pat = r"\b" + re.escape(syn) + r"(?:es|s)?\b"
            if re.search(pat, masked):
                canonical = DISASTER_SYNONYMS[syn]
                if canonical not in e.disaster_types:
                    e.disaster_types.append(canonical)
                masked = re.sub(pat, " ", masked)
        for syn, label in UNSUPPORTED_HAZARDS.items():
            if re.search(r"\b" + re.escape(syn) + r"s?\b", t) and label not in e.unsupported_hazards:
                e.unsupported_hazards.append(label)

        # 2. Years.
        rng = re.search(r"\b(?:between|from)\s+((?:19|20)\d{2})\s+(?:and|to|-|through|until)\s+((?:19|20)\d{2})\b", t)
        if rng:
            y1, y2 = int(rng.group(1)), int(rng.group(2))
            e.year_range = (min(y1, y2), max(y1, y2))
        elif m := re.search(r"\b((?:19|20)\d{2})\s*(?:-|to|through)\s*((?:19|20)\d{2})\b", t):
            y1, y2 = int(m.group(1)), int(m.group(2))
            e.year_range = (min(y1, y2), max(y1, y2))
        elif m := re.search(r"\b(since|after|from|before|until|prior to)\s+((?:19|20)\d{2})\b", t):
            kw, yr = m.group(1), int(m.group(2))
            e.year_op = (">=" if kw in ("since", "from") else ">" if kw == "after" else "<", yr)
        else:
            for m in re.finditer(r"\b((?:19|20)\d{2})\b", t):
                yr = int(m.group(1))
                if yr not in e.years:
                    e.years.append(yr)
        if re.search(r"\b(last|past)\s+year\b", t) and not (e.years or e.year_range or e.year_op):
            e.years = [2024]

        # 3. Months ("in june", "during july"). "may" only counts after in/during.
        for name, num in MONTHS.items():
            if name == "mar":
                continue  # too ambiguous ("mar" the verb); "march" is handled below
            pat = rf"\b(?:in|during|of)\s+{name}\b" if name in ("may", "march") else rf"\b{name}\b"
            if re.search(pat, t) and num not in e.months:
                e.months.append(num)

        # 4. Limits.
        if m := re.search(rf"\b(?:top|first|limit|show|best|worst|list)\s+({_NUM})\b", t):
            n = parse_num(m.group(1))
            if n and n >= 1 and not (1900 <= n <= 2100):
                e.limit = min(int(n), 500)
        elif m := re.search(rf"\b({_NUM})\s+(?:most|deadliest|worst|largest|biggest|costliest|strongest|recent|latest)\b", t):
            n = parse_num(m.group(1))
            if n and n >= 1:
                e.limit = min(int(n), 500)

        # 5. Hazard intensity thresholds.
        if m := re.search(rf"(?:magnitude|mag|\bm)\s*{_OP}?\s*(\d+(?:\.\d+)?)\s*(\+|or (?:more|higher|above|greater))?", t):
            op = _OP_MAP.get(m.group(1) or "", ">=") if m.group(1) else ">="
            val = float(m.group(2))
            if 0 < val < 10:
                e.magnitude_op = (op, val)
        if m := re.search(rf"(?:focal depth|depth)\s*(?:of|is)?\s*{_OP}\s*(\d+(?:\.\d+)?)", t):
            e.depth_op = (_OP_MAP.get(m.group(1), "<"), float(m.group(2)))
        elif re.search(r"\bdeep (earth)?quakes?\b", t):
            e.depth_op = (">=", 300.0)
        elif re.search(r"\bshallow (earth)?quakes?\b", t):
            e.depth_op = ("<", 70.0)
        if re.search(r"\btsunamis?\b", t):
            e.tsunami_only = True
        for m in re.finditer(r"\b(?:ef|f)[\s-]?([0-5])\b", t):
            scale = f"EF{m.group(1)}"
            if scale not in e.ef_scale:
                e.ef_scale.append(scale)
        if m := re.search(r"\b(?:ef|f)[\s-]?([0-5])\s*(?:\+|or (?:stronger|higher|greater|above))", t):
            e.ef_scale = [f"EF{i}" for i in range(int(m.group(1)), 6)]

        # 6. Impact thresholds.
        if m := re.search(rf"(?:fatalities|deaths|killed|dead)\s*{_OP}\s*({_NUM})", t) or re.search(
            rf"{_OP}\s*({_NUM})\s+(?:fatalities|deaths|people killed|dead)", t
        ):
            v = parse_num(m.group(2))
            if v is not None and not re.search(r"\b(countries|states)\s+(where|with|having)\b", t):
                e.fatalities_op = (_OP_MAP.get(m.group(1), ">="), int(v))
        elif re.search(r"\b(fatal|deadly)\b", t) and not re.search(r"\bdeadliest\b", t):
            e.fatalities_op = (">=", 1)
        if m := re.search(rf"(?:loss|losses|damage|cost)\s*(?:of|is|was)?\s*{_OP}\s*\$?(\d+(?:\.\d+)?)\s*(billion|million|thousand|b|m|k)?\b", t):
            e.loss_op = (_OP_MAP.get(m.group(1), ">="), _money(m.group(2), m.group(3)))

        if m := re.search(rf"\b(?:wind|gusts?)\s*(?:speeds?|gusts?)?\s*(?:of)?\s*{_OP}\s*(\d+(?:\.\d+)?)\s*(knots|kts?|mph)?", t):
            v = float(m.group(2)) * (0.868976 if (m.group(3) or "") == "mph" else 1.0)
            e.metric_ops.append(("wind_speed_gust_knots", _OP_MAP.get(m.group(1), ">="), round(v, 1)))
        if m := re.search(rf"\bhail(?:stones?)?\s*(?:size)?\s*(?:of)?\s*{_OP}\s*(\d+(?:\.\d+)?)\s*(?:inch|inches|in|\")?", t):
            e.metric_ops.append(("hail_size_inches", _OP_MAP.get(m.group(1), ">="), float(m.group(2))))
        if m := re.search(rf"\b(?:lasting|duration|lasted)\s*{_OP}\s*(\d+(?:\.\d+)?)\s*(?:hours?|hrs?|h)\b", t):
            e.metric_ops.append(("duration_hours", _OP_MAP.get(m.group(1), ">="), float(m.group(2))))

        # 7. Severity tiers.
        for tier in ("CATASTROPHIC", "SEVERE", "MODERATE", "MINOR"):
            if re.search(r"\b" + tier.lower() + r"\b", masked):
                e.severity.append(tier)

        # 8. US states (longest first, masked so "west virginia" doesn't also yield "virginia").
        smask = t
        for state in _STATE_NAMES:
            pat = r"\b" + re.escape(state.lower()) + r"\b"
            if re.search(pat, smask):
                if state.lower() == "georgia" and re.search(r"\b(country of georgia|georgia the country)\b", t):
                    continue
                e.states.append(state)
                smask = re.sub(pat, " ", smask)
        # Upper-case postal codes ("TX", "FL") — case-sensitive on the original text, skipping
        # codes that are also common English words when capitalised.
        for code in re.findall(r"\b([A-Z]{2})\b", text):
            if code in US_STATES and code not in {"OR", "IN", "ME", "OK", "HI", "DE", "PA", "LA", "MA", "ID"}:
                if US_STATES[code] not in e.states:
                    e.states.append(US_STATES[code])

        # 9. Countries.
        cmask = smask
        if re.search(r"\b(south|central|latin|north)\s+america\b", cmask):
            cmask = re.sub(r"\b(south|central|latin|north)\s+america\b", " ", cmask)
        for pat, iso in self._country_patterns:
            if pat.search(cmask):
                cmask = pat.sub(" ", cmask)
                target = e.countries if iso in self.present else e.unknown_countries
                if iso not in target:
                    target.append(iso)
        if "Georgia" in e.states and e.disaster_types == ["EARTHQUAKE"] and "GEO" in self.present:
            e.states.remove("Georgia")
            if "GEO" not in e.countries:
                e.countries.append("GEO")

        # 10. Grouping dimension.
        dims = [
            ("country", r"\b(?:by|per|each|across|which|what)\s+(?:the\s+)?(?:countries|country|nations?)\b|\bcountries\s+(?:where|with|having|that)\b"),
            ("state", r"\b(?:by|per|each|across|which|what)\s+(?:the\s+)?(?:states?|provinces?)\b|\bstates\s+(?:where|with|having|that)\b"),
            ("month", r"\b(?:by|per|each|which|what)\s+(?:the\s+)?months?\b|\bmonthly\b|\bseason\w*\b|\btime of (?:the )?year\b"),
            ("year", r"\b(?:by|per|each|which|what)\s+(?:the\s+)?years?\b|\byears\s+(?:where|with|having)\b|\b(?:annual|annually|yearly|year[- ]over[- ]year|over the years|over time)\b"),
            ("severity", r"\b(?:by|per|each)\s+(?:the\s+)?(?:severity|tiers?)\b"),
            ("source", r"\b(?:by|per|each)\s+(?:the\s+)?(?:data\s+)?sources?\b"),
            ("subtype", r"\b(?:by|per|each)\s+(?:the\s+)?sub-?types?\b"),
            ("hazard", r"\b(?:by|per|each)\s+(?:the\s+)?(?:disaster\s+types?|hazard\s+types?|hazards?|categor\w*|types?)\b"),
        ]
        for key, pat in dims:
            if re.search(pat, t):
                e.group_by = key
                break

        if re.search(r"\b(difference|gap|disparity|spread)\b", t):
            if re.search(r"\b(smallest|lowest|min(?:imum)?|least|narrowest|closest)\b", t):
                e.wants_diff = True
                e.diff_dir = "ASC"
            elif re.search(r"\b(largest|biggest|greatest|highest|widest|max(?:imum)?|most)\b", t):
                e.wants_diff = True
                e.diff_dir = "DESC"

        # 11. HAVING: "states with more than 500 tornadoes", "countries with at least 3 hazard types".
        if m := re.search(
            rf"{_OP}\s+({_NUM})\s+(?:different|distinct|unique)?\s*(disaster\s+types?|hazard\s+types?|types?\s+of\s+disasters?|kinds\s+of\s+disasters?)",
            t,
        ):
            v = parse_num(m.group(2))
            if v is not None:
                e.having = {"expr": "COUNT(DISTINCT disaster_type)", "alias": "hazard_types", "op": _OP_MAP.get(m.group(1), ">="), "val": int(v)}
        elif e.group_by and (m := re.search(
            rf"{_OP}\s+({_NUM})\s+(?:total\s+)?(?:events?|records?|incidents?|occurrences?|earthquakes?|quakes?|floods?|tornado(?:e)?s?|storms?|hailstorms?|hail events?|landslides?|disasters?)\b",
            t,
        )):
            v = parse_num(m.group(2))
            if v is not None:
                e.having = {"expr": "COUNT(*)", "alias": "events", "op": _OP_MAP.get(m.group(1), ">="), "val": int(v)}
        elif e.group_by and e.loss_op:
            op, val = e.loss_op
            e.having = {"expr": "SUM(total_economic_loss_usd)", "alias": "loss_usd", "op": op, "val": val}
            e.loss_op = None

        # 12. Distinct targets.
        if re.search(r"\b(how many|number of|count of)\s+(?:different|distinct|unique)\s+(countries|states|disaster types|hazard types|hazards|categories|years|subtypes)\b", t):
            e.is_distinct_count = True
        for pat, target in [
            (r"\b(?:distinct|different|unique|all|which|what)\s+countries\b", "country"),
            (r"\b(?:distinct|different|unique|all|which|what)\s+(?:us\s+)?states\b", "state"),
            (r"\b(?:distinct|different|unique|all)\s+severity\s+tiers?\b", "severity"),
            (r"\b(?:distinct|different|unique|all)\s+(?:data\s+)?sources?\b", "source"),
            (r"\b(?:distinct|different|unique|all)\s+sub-?types\b", "subtype"),
            (r"\b(?:distinct|different|unique|all|available|what)\s+(?:disaster\s+types?|hazard\s+types?|hazards|types\s+of\s+disasters?|kinds\s+of\s+disasters?|categor\w*)\b", "hazard"),
        ]:
            if re.search(pat, t):
                e.distinct_target = target
                break

        # 13. Aggregation target.
        agg_rules = [
            (r"property (?:damage|loss)", "property_damage_usd"),
            (r"crop (?:damage|loss)", "crop_damage_usd"),
            (r"economic|financial|damage|money|cost|losses|\bloss\b|dollars?", "total_economic_loss_usd"),
            (r"fatalit|deaths?|killed|\bdead\b|died|casualt", "fatalities_total"),
            (r"injur|hurt|wounded", "injuries_total"),
            (r"magnitude|\bmag\b", "magnitude"),
            (r"depth", "focal_depth_km"),
            (r"\bmmi\b|intensity", "mmi_intensity"),
            (r"duration|how long|hours", "duration_hours"),
            (r"hail ?size|hailstone size|size of hail", "hail_size_inches"),
            (r"wind (?:speed|gust)|gusts?", "wind_speed_gust_knots"),
            (r"path length|track length|tornado length", "tornado_length_miles"),
        ]
        for pat, col in agg_rules:
            if re.search(pat, t):
                e.agg_col = col
                break

        # 14. Ordering.
        if re.search(r"\b(lowest|smallest|least|minimum|fewest|weakest|shallowest|cheapest|earliest|oldest)\b", t) and not re.search(r"\bat\s+least\b", t):
            e.order_dir = "ASC"
        order_rules = [
            (r"deadliest|most deaths|most fatalities|killed the most|highest death|most fatal", "fatalities_total"),
            (r"most expensive|costliest|most damaging|highest loss|most destructive|economic loss|damage", "total_economic_loss_usd"),
            (r"most injur|injuries", "injuries_total"),
            (r"longest|duration", "duration_hours"),
            (r"recent|latest|newest|earliest|oldest|\blast\b", "start_time_utc"),
            (r"strongest|largest|biggest|highest magnitude|magnitude", "magnitude"),
        ]
        for pat, col in order_rules:
            if re.search(pat, t):
                e.order_col = col
                break
        if e.order_col == "magnitude" and (e.wants_diff or (e.disaster_types and e.disaster_types != ["EARTHQUAKE"])):
            e.order_col = None
        return e
