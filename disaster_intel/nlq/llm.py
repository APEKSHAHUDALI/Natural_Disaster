"""Optional Claude-backed text-to-SQL provider.

Enabled when ``ANTHROPIC_API_KEY`` (or another credential the SDK resolves)
is configured and ``DI_LLM_ENABLED`` is not false. The model receives the
gold-layer schema plus domain caveats and must answer in a strict JSON
schema; its SQL is then passed through :func:`guard_sql` and executed inside
the locked DuckDB sandbox, so a wrong or malicious answer can at worst
return the wrong rows. On any failure the engine falls back to the
deterministic rule-based builder.
"""
from __future__ import annotations

import json
import logging
from dataclasses import dataclass

log = logging.getLogger(__name__)

SCHEMA_PROMPT = """You translate questions about a natural-disaster lakehouse into a single DuckDB SQL query.

Tables (DuckDB, read-only):
- disasters d — one row per event (256,295 rows, 2018-2024).
  event_id, data_source ('USGS' | 'NOAA_NCEI' | 'NIFC_WFIGS'), disaster_type ('EARTHQUAKE','FLOOD','TORNADO','SEVERE_STORM','HAIL','LANDSLIDE','WILDFIRE'),
  disaster_subtype, event_name, country_iso3 (ISO 3166 alpha-3, NULL for marine events), country_name,
  state_province (US state name for US events, else NULL), county_district, region, location_desc, is_marine BOOLEAN,
  latitude, longitude, start_time_utc TIMESTAMPTZ, end_time_utc TIMESTAMPTZ, year SMALLINT, month, day, day_of_year,
  duration_hours, fatalities_direct, fatalities_indirect, fatalities_total, injuries_direct, injuries_indirect,
  injuries_total, property_damage_usd, crop_damage_usd, total_economic_loss_usd,
  severity_tier ('MINOR','MODERATE','SEVERE','CATASTROPHIC'), severity_drivers, severity_tier_source.
- earthquake_metrics e — event_id, magnitude, magnitude_type, focal_depth_km, mmi_intensity, felt_reports_count,
  cdi_intensity, alert_level ('green','yellow','orange','red' USGS PAGER), tsunami_flag (0/1), significance_score,
  azimuthal_gap_deg, dmin_deg, rms_seconds, horizontal_error_km, depth_error_km.
- storm_metrics s — event_id, tornado_f_scale ('EF0'..'EF5','EFU'), tornado_length_miles, tornado_width_yards,
  wind_speed_gust_knots, hail_size_inches, flood_cause, track_begin_lat, track_begin_lon, track_end_lat, track_end_lon.
- wildfire_metrics w — event_id, acres_burned, discovery_acres, fire_cause ('Natural','Human','Undetermined','Unknown'),
  fuel_model, fire_behavior, percent_contained, estimated_cost_usd, personnel_count, fire_weather_risk_score (0-100),
  risk_tier ('LOW','MODERATE','HIGH','EXTREME').
- weather_observations wo — ERA5 weather (~3,527 events): event_id, temp_max_c, temp_min_c, temp_mean_c,
  precipitation_mm, wind_speed_max_kmh, wind_gust_max_kmh, relative_humidity_max_pct, relative_humidity_min_pct.

Domain facts you must respect:
- Earthquakes come from USGS (M5.0+ worldwide) and carry NO loss or casualty data (all zeros) — say so rather than
  reporting zero deaths as a finding.
- Floods, severe storms, wildfires, and landslides cover 130 countries worldwide (NOAA/NIFC for US; GDACS, DFO,
  and NASA GLC internationally). Tornadoes cover the United States (NOAA) and Canada (NTP Canada).
  Hail covers the United States (NOAA) and Canada (Integrated Canadian Hail Database).
- tsunami_flag=1 means USGS issued tsunami messaging for an oceanic event, not that a tsunami occurred.
- Severity tier is the maximum of impact (fatalities/injuries/loss) and hazard intensity (PAGER, magnitude, EF scale, wildfire acres).
- Join facts with `JOIN earthquake_metrics e USING (event_id)` / `JOIN storm_metrics s USING (event_id)` / `JOIN wildfire_metrics w USING (event_id)`.

Rules: one SELECT (CTEs allowed), no DDL/DML, no file or table functions, always LIMIT row-level results to <= 200,
prefer readable column aliases, money in USD. If the question cannot be answered from these tables, set
answerable=false, explain why in `explanation`, and return `SELECT 1 AS unanswerable` as sql."""

OUTPUT_SCHEMA = {
    "type": "object",
    "properties": {
        "answerable": {"type": "boolean"},
        "sql": {"type": "string"},
        "explanation": {"type": "string", "description": "One or two sentences describing what the query returns."},
        "caveats": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["answerable", "sql", "explanation", "caveats"],
    "additionalProperties": False,
}


@dataclass
class LLMAnswer:
    answerable: bool
    sql: str
    explanation: str
    caveats: list[str]
    model: str


class LLMUnavailable(RuntimeError):
    pass


class ClaudeSQLProvider:
    def __init__(self, model: str) -> None:
        try:
            import anthropic
        except ImportError as exc:
            raise LLMUnavailable("the 'anthropic' package is not installed") from exc
        self._anthropic = anthropic
        self.client = anthropic.Anthropic(timeout=60.0, max_retries=2)
        self.model = model

    def generate(self, question: str) -> LLMAnswer:
        anthropic = self._anthropic
        try:
            response = self.client.beta.messages.create(
                model=self.model,
                max_tokens=16000,
                betas=["server-side-fallback-2026-07-01"],
                fallbacks="default",
                output_config={"effort": "medium", "format": {"type": "json_schema", "schema": OUTPUT_SCHEMA}},
                system=[{"type": "text", "text": SCHEMA_PROMPT, "cache_control": {"type": "ephemeral"}}],
                messages=[{"role": "user", "content": question}],
            )
        except anthropic.AuthenticationError as exc:
            raise LLMUnavailable("Anthropic credentials were rejected") from exc
        except anthropic.RateLimitError as exc:
            raise LLMUnavailable("Anthropic rate limit reached") from exc
        except anthropic.APIStatusError as exc:
            raise LLMUnavailable(f"Anthropic API error {exc.status_code}") from exc
        except anthropic.APIConnectionError as exc:
            raise LLMUnavailable("could not reach the Anthropic API") from exc

        if response.stop_reason == "refusal":
            raise LLMUnavailable("the model declined this request")
        if response.stop_reason == "max_tokens":
            raise LLMUnavailable("the model response was truncated")
        text = next((b.text for b in response.content if b.type == "text"), "")
        try:
            data = json.loads(text)
        except json.JSONDecodeError as exc:
            raise LLMUnavailable("the model returned malformed JSON") from exc
        return LLMAnswer(
            answerable=bool(data.get("answerable")),
            sql=str(data.get("sql", "")),
            explanation=str(data.get("explanation", "")),
            caveats=[str(c) for c in data.get("caveats", [])],
            model=response.model,
        )
