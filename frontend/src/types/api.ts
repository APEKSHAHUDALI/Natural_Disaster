export type HazardType =
  | "EARTHQUAKE"
  | "FLOOD"
  | "TORNADO"
  | "SEVERE_STORM"
  | "HAIL"
  | "LANDSLIDE"
  | "WILDFIRE";

export type SeverityTier = "MINOR" | "MODERATE" | "SEVERE" | "CATASTROPHIC";

export type MetricKey = "events" | "loss" | "fatalities" | "injuries";

export type DimensionKey =
  | "hazard"
  | "severity"
  | "state"
  | "country"
  | "subtype"
  | "month"
  | "year"
  | "source";

export interface GlobalFilters {
  hazards: HazardType[];
  severity: SeverityTier[];
  yearFrom: number | null;
  yearTo: number | null;
  countries: string[];
  states: string[];
  minFatalities: number | null;
  minLossUsd: number | null;
  includeMarine: boolean;
  q: string;
}

export interface HealthResponse {
  status: string;
  version: string;
  events: number;
  uptime_s: number;
  store_load_ms: number;
  nlq: {
    intent_backend: string;
    llm_available: boolean;
    llm_model: string | null;
    llm_error: string | null;
    examples: string[];
  };
}

export interface MetaResponse {
  total_events: number;
  hazards: { id: HazardType; events: number; year_min: number; year_max: number; source: string }[];
  severity_tiers: SeverityTier[];
  year_min: number;
  year_max: number;
  countries: { iso3: string; name: string; events: number }[];
  states: { name: string; events: number }[];
  sources: { id: string; events: number }[];
  manifest: Record<string, unknown> | null;
}

export interface KpisResponse {
  events: number;
  loss_usd: number;
  fatalities: number;
  injuries: number;
  catastrophic: number;
  high_severity: number;
  countries: number;
  us_states: number;
  events_with_impact: number;
  first_event: string | null;
  last_event: string | null;
  latest_year: { year: number; events: number; loss_usd: number } | null;
  previous_year: { year: number; events: number; loss_usd: number } | null;
}

export interface TimeseriesResponse {
  grain: "year" | "month";
  metric: MetricKey;
  periods: (string | number)[];
  series: { hazard: HazardType; values: number[] }[];
}

export interface BreakdownRow {
  key: string | number;
  value: number;
  events: number;
  loss_usd: number;
  fatalities: number;
}

export interface BreakdownResponse {
  dimension: DimensionKey;
  metric: MetricKey;
  rows: BreakdownRow[];
}

export interface SeasonalityResponse {
  months: number[];
  rows: { hazard: HazardType; values: number[] }[];
}

export interface SeverityMatrixResponse {
  tiers: SeverityTier[];
  rows: { hazard: HazardType; values: number[] }[];
}

export interface GeoGridCell {
  lat: number;
  lon: number;
  events: number;
  loss_usd: number;
  fatalities: number;
  top_hazard: HazardType;
  max_tier: SeverityTier;
}

export interface GeoGridResponse {
  cell_deg: number;
  cells: GeoGridCell[];
}

export interface GeoPoint {
  event_id: string;
  hazard: HazardType;
  event_name: string | null;
  lat: number;
  lon: number;
  severity_tier: SeverityTier;
  fatalities_total: number;
  loss_usd: number;
  date: string;
}

export interface GeoPointsResponse {
  points: GeoPoint[];
}

export interface DisasterEventRow {
  event_id: string;
  disaster_type: HazardType;
  disaster_subtype: string | null;
  event_name: string | null;
  country_iso3: string | null;
  country_name: string | null;
  state_province: string | null;
  location_desc: string | null;
  latitude: number;
  longitude: number;
  start_time_utc: string;
  duration_hours: number | null;
  fatalities_total: number;
  injuries_total: number;
  total_economic_loss_usd: number;
  severity_tier: SeverityTier;
  severity_drivers: string | null;
}

export interface EventsListResponse {
  total: number;
  page: number;
  page_size: number;
  rows: DisasterEventRow[];
}

export interface EventDetailResponse {
  event: Record<string, unknown>;
  earthquake: Record<string, unknown> | null;
  storm: Record<string, unknown> | null;
  wildfire: Record<string, unknown> | null;
  weather: Record<string, unknown> | null;
  nearby: {
    event_id: string;
    disaster_type: HazardType;
    event_name: string | null;
    severity_tier: SeverityTier;
    start: string;
    distance_km: number;
  }[];
}

export interface SeismicProfileResponse {
  stats: {
    n: number;
    mean_mag: number;
    max_mag: number;
    median_depth_km: number;
    tsunami_flagged: number;
    pager_orange_red: number;
  };
  b_value: number | null;
  a_value: number | null;
  completeness_mag: number;
  magnitude_histogram: { magnitude: number; events: number; cumulative: number }[];
  depth_bands: { band: string; events: number; mean_mag: number }[];
  alert_levels: { alert: string; events: number }[];
  scatter: { magnitude: number; depth_km: number; event_name: string | null; event_id: string }[];
  strongest: {
    event_id: string;
    event_name: string | null;
    country_name: string | null;
    magnitude: number;
    depth_km: number;
    alert_level: string | null;
    tsunami_flag: number;
    date: string;
  }[];
}

export interface StormProfileResponse {
  ef_scale: {
    scale: string;
    events: number;
    fatalities: number;
    loss_usd: number;
    mean_length_mi: number | null;
  }[];
  hail_sizes: { size_in: number; events: number }[];
  wind_gusts: { gust_kt: number; events: number }[];
  flood_causes: {
    cause: string;
    subtype: string | null;
    events: number;
    loss_usd: number;
  }[];
}

export interface WildfireProfileResponse {
  stats: {
    n: number;
    total_acres: number;
    mean_acres: number;
    max_acres: number;
    total_cost_usd: number;
    total_loss_usd: number;
    fatalities: number;
    natural_count: number;
    human_count: number;
    weather_matched: number;
    mean_risk_score: number;
    high_extreme_risk: number;
  };
  causes: {
    cause: string;
    events: number;
    acres: number;
    loss_usd: number;
    fatalities: number;
  }[];
  risk_tiers: {
    tier: string;
    events: number;
    mean_acres: number | null;
    mean_temp_c: number | null;
    mean_rh_min: number | null;
    mean_wind_gust_kmh: number | null;
  }[];
  fuel_models: { fuel: string; events: number; acres: number }[];
  largest: {
    event_id: string;
    event_name: string | null;
    state: string | null;
    date: string;
    acres_burned: number | null;
    fire_cause: string | null;
    risk_score: number | null;
    risk_tier: string | null;
    fatalities: number;
    loss_usd: number;
  }[];
  monthly: {
    month: number;
    events: number;
    acres: number;
    mean_risk_score: number | null;
  }[];
  correlations: {
    state_cooccurrence: {
      state: string;
      wildfires: number;
      severe_storms: number;
      floods: number;
      landslides: number;
      earthquakes: number;
    }[];
    post_fire_cascades: {
      secondary_hazard: HazardType;
      events: number;
      linked_wildfires: number;
    }[];
    storm_preceded: {
      fire_cause: string;
      wildfires_preceded_by_storm: number;
    }[];
  };
}

export interface QualityCheck {
  name: string;
  category: string;
  passed: boolean;
  detail: string;
  value: number | null;
  severity: "error" | "warning";
  ms: number;
}

export interface QualityResponse {
  passed: boolean;
  summary: { total: number; failed: number; warnings: number };
  checks: QualityCheck[];
}

export interface SchemaTable {
  name: string;
  kind: "table" | "view";
  rows: number;
  columns: { name: string; type: string }[];
}

export interface SchemaResponse {
  tables: SchemaTable[];
  manifest: Record<string, unknown> | null;
}

export interface TableSampleResponse {
  columns: string[];
  rows: unknown[][];
}

export interface BenchmarkResponse {
  query: string;
  runs: number;
  rows_scanned: number;
  engines: {
    engine: string;
    storage: string;
    median_ms?: number;
    min_ms?: number;
    max_ms?: number;
    matches_reference?: boolean;
    relative?: number;
    error?: string;
  }[];
  consistent: boolean;
}

export interface ChartHint {
  type: "map" | "stat" | "line" | "bar";
  lat?: string;
  lon?: string;
  values?: string[];
  x?: string;
  y?: string[];
  series?: string | null;
  horizontal?: boolean;
}

export interface AskResponse {
  question: string;
  status: string;
  provider: string;
  intent: string | null;
  explanation: string;
  sql: string | null;
  columns: string[];
  rows: unknown[][];
  row_count: number;
  truncated: boolean;
  chart: ChartHint | null;
  confidence: {
    overall: number | null;
    label: string;
    reasons?: string[];
    model?: string;
  } | null;
  entities: Record<string, unknown>;
  caveats: string[];
  warnings: string[];
  hint: string | null;
  elapsed_ms: number;
}

export interface SqlResponse {
  status: "ok" | "rejected" | "error";
  sql: string;
  error?: string;
  columns?: string[];
  rows?: unknown[][];
  row_count?: number;
  truncated?: boolean;
  chart?: ChartHint | null;
  elapsed_ms?: number;
}
