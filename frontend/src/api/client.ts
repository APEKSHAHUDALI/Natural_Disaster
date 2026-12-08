import type {
  AskResponse,
  BenchmarkResponse,
  BreakdownResponse,
  DimensionKey,
  EventDetailResponse,
  EventsListResponse,
  GeoGridResponse,
  GeoPointsResponse,
  GlobalFilters,
  HealthResponse,
  KpisResponse,
  MetaResponse,
  MetricKey,
  QualityResponse,
  SchemaResponse,
  SeasonalityResponse,
  SeismicProfileResponse,
  SeverityMatrixResponse,
  SqlResponse,
  StormProfileResponse,
  TableSampleResponse,
  TimeseriesResponse,
  WildfireProfileResponse,
} from "../types/api";

export function buildFilterParams(
  filters: GlobalFilters,
  extra: Record<string, string | number | boolean | null | undefined> = {},
): URLSearchParams {
  const params = new URLSearchParams();
  filters.hazards.forEach((h) => params.append("hazards", h));
  filters.severity.forEach((s) => params.append("severity", s));
  if (filters.yearFrom !== null) params.set("year_from", String(filters.yearFrom));
  if (filters.yearTo !== null) params.set("year_to", String(filters.yearTo));
  filters.countries.forEach((c) => params.append("countries", c));
  filters.states.forEach((s) => params.append("states", s));
  if (filters.minFatalities !== null && filters.minFatalities > 0) {
    params.set("min_fatalities", String(filters.minFatalities));
  }
  if (filters.minLossUsd !== null && filters.minLossUsd > 0) {
    params.set("min_loss_usd", String(filters.minLossUsd));
  }
  if (!filters.includeMarine) {
    params.set("include_marine", "false");
  }
  if (filters.q.trim()) {
    params.set("q", filters.q.trim());
  }
  for (const [k, v] of Object.entries(extra)) {
    if (v !== undefined && v !== null && v !== "") {
      params.set(k, String(v));
    }
  }
  return params;
}

async function getJson<T>(path: string, signal?: AbortSignal): Promise<T> {
  const res = await fetch(path, { signal });
  if (!res.ok) {
    let detail = `${res.status} ${res.statusText}`;
    try {
      const body = await res.json();
      if (body?.detail) detail = typeof body.detail === "string" ? body.detail : JSON.stringify(body.detail);
    } catch {
      // ignore parse failure
    }
    throw new Error(detail);
  }
  return res.json() as Promise<T>;
}

async function postJson<T>(path: string, body: unknown, signal?: AbortSignal): Promise<T> {
  const res = await fetch(path, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
    signal,
  });
  if (!res.ok) {
    let detail = `${res.status} ${res.statusText}`;
    try {
      const parsed = await res.json();
      if (parsed?.detail) detail = typeof parsed.detail === "string" ? parsed.detail : JSON.stringify(parsed.detail);
    } catch {
      // ignore
    }
    throw new Error(detail);
  }
  return res.json() as Promise<T>;
}

export const api = {
  health: (signal?: AbortSignal) => getJson<HealthResponse>("/api/health", signal),
  meta: (signal?: AbortSignal) => getJson<MetaResponse>("/api/meta", signal),
  kpis: (filters: GlobalFilters, signal?: AbortSignal) =>
    getJson<KpisResponse>(`/api/kpis?${buildFilterParams(filters)}`, signal),
  timeseries: (
    filters: GlobalFilters,
    grain: "year" | "month",
    metric: MetricKey,
    signal?: AbortSignal,
  ) =>
    getJson<TimeseriesResponse>(
      `/api/timeseries?${buildFilterParams(filters, { grain, metric })}`,
      signal,
    ),
  breakdown: (
    filters: GlobalFilters,
    dim: DimensionKey,
    metric: MetricKey,
    limit = 15,
    signal?: AbortSignal,
  ) =>
    getJson<BreakdownResponse>(
      `/api/breakdown?${buildFilterParams(filters, { dim, metric, limit })}`,
      signal,
    ),
  seasonality: (filters: GlobalFilters, signal?: AbortSignal) =>
    getJson<SeasonalityResponse>(`/api/seasonality?${buildFilterParams(filters)}`, signal),
  severityMatrix: (filters: GlobalFilters, signal?: AbortSignal) =>
    getJson<SeverityMatrixResponse>(`/api/severity-matrix?${buildFilterParams(filters)}`, signal),
  geoGrid: (
    filters: GlobalFilters,
    cell = 1.5,
    bounds?: { lat_min: number; lat_max: number; lon_min: number; lon_max: number },
    signal?: AbortSignal,
  ) =>
    getJson<GeoGridResponse>(
      `/api/geo/grid?${buildFilterParams(filters, { cell, ...bounds })}`,
      signal,
    ),
  geoPoints: (
    filters: GlobalFilters,
    limit = 1500,
    bounds?: { lat_min: number; lat_max: number; lon_min: number; lon_max: number },
    signal?: AbortSignal,
  ) =>
    getJson<GeoPointsResponse>(
      `/api/geo/points?${buildFilterParams(filters, { limit, ...bounds })}`,
      signal,
    ),
  events: (
    filters: GlobalFilters,
    opts: { sort: string; order: "asc" | "desc"; page: number; pageSize: number },
    signal?: AbortSignal,
  ) =>
    getJson<EventsListResponse>(
      `/api/events?${buildFilterParams(filters, {
        sort: opts.sort,
        order: opts.order,
        page: opts.page,
        page_size: opts.pageSize,
      })}`,
      signal,
    ),
  eventsCsvUrl: (filters: GlobalFilters) => `/api/events.csv?${buildFilterParams(filters)}`,
  eventDetail: (eventId: string, signal?: AbortSignal) =>
    getJson<EventDetailResponse>(`/api/events/${encodeURIComponent(eventId)}`, signal),
  seismicProfile: (filters: GlobalFilters, signal?: AbortSignal) =>
    getJson<SeismicProfileResponse>(`/api/profiles/seismic?${buildFilterParams(filters)}`, signal),
  stormProfile: (filters: GlobalFilters, signal?: AbortSignal) =>
    getJson<StormProfileResponse>(`/api/profiles/storm?${buildFilterParams(filters)}`, signal),
  wildfireProfile: (filters: GlobalFilters, signal?: AbortSignal) =>
    getJson<WildfireProfileResponse>(`/api/profiles/wildfire?${buildFilterParams(filters)}`, signal),
  quality: (signal?: AbortSignal) => getJson<QualityResponse>("/api/quality", signal),
  schema: (signal?: AbortSignal) => getJson<SchemaResponse>("/api/schema", signal),
  tableSample: (table: string, limit = 25, signal?: AbortSignal) =>
    getJson<TableSampleResponse>(`/api/schema/${encodeURIComponent(table)}/sample?limit=${limit}`, signal),
  benchmark: (runs = 5, signal?: AbortSignal) =>
    postJson<BenchmarkResponse>(`/api/benchmark?runs=${runs}`, {}, signal),
  ask: (question: string, mode: "auto" | "rules" | "llm" = "auto", signal?: AbortSignal) =>
    postJson<AskResponse>("/api/ask", { question, mode }, signal),
  runSql: (sql: string, signal?: AbortSignal) => postJson<SqlResponse>("/api/sql", { sql }, signal),
};
