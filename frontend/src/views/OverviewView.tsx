import { useEffect, useMemo, useState } from "react";
import { EChart } from "../components/EChart";
import { api } from "../api/client";
import type {
  BreakdownResponse,
  DimensionKey,
  GlobalFilters,
  KpisResponse,
  MetricKey,
  SeasonalityResponse,
  SeverityMatrixResponse,
  TimeseriesResponse,
} from "../types/api";
import {
  HAZARD_META,
  MONTH_LABELS,
  SEVERITY_META,
  formatCompact,
  formatNumber,
  formatUsd,
  hazardLabel,
} from "../utils/format";

interface OverviewViewProps {
  filters: GlobalFilters;
  theme: "dark" | "light";
  onChangeFilters: (next: GlobalFilters) => void;
  onResetFilters: () => void;
}

export function OverviewView({ filters, theme, onChangeFilters, onResetFilters }: OverviewViewProps) {
  const [kpis, setKpis] = useState<KpisResponse | null>(null);
  const [ts, setTs] = useState<TimeseriesResponse | null>(null);
  const [bd, setBd] = useState<BreakdownResponse | null>(null);
  const [season, setSeason] = useState<SeasonalityResponse | null>(null);
  const [matrix, setMatrix] = useState<SeverityMatrixResponse | null>(null);

  const [grain, setGrain] = useState<"year" | "month">("year");
  const [metric, setMetric] = useState<MetricKey>("events");
  const [chartType, setChartType] = useState<"bar" | "line">("bar");
  const [dim, setDim] = useState<DimensionKey>("state");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const isNonUsCountry =
    filters.countries.length > 0 && !filters.countries.includes("USA");

  useEffect(() => {
    if (isNonUsCountry && dim === "state") {
      setDim("subtype");
    }
  }, [isNonUsCountry, dim]);

  useEffect(() => {
    const ac = new AbortController();
    setLoading(true);
    setError(null);
    Promise.all([
      api.kpis(filters, ac.signal),
      api.timeseries(filters, grain, metric, ac.signal),
      api.breakdown(filters, dim, metric, 10, ac.signal),
      api.seasonality(filters, ac.signal),
      api.severityMatrix(filters, ac.signal),
    ])
      .then(([k, t, b, s, m]) => {
        setKpis(k);
        setTs(t);
        setBd(b);
        setSeason(s);
        setMatrix(m);
      })
      .catch((err) => {
        if (!ac.signal.aborted) setError(err instanceof Error ? err.message : String(err));
      })
      .finally(() => {
        if (!ac.signal.aborted) setLoading(false);
      });
    return () => ac.abort();
  }, [filters, grain, metric, dim]);

  const yoyEventsPct = useMemo(() => {
    if (!kpis?.latest_year || !kpis?.previous_year || !kpis.previous_year.events) return null;
    return ((kpis.latest_year.events - kpis.previous_year.events) / kpis.previous_year.events) * 100;
  }, [kpis]);

  const yoyLossPct = useMemo(() => {
    if (!kpis?.latest_year || !kpis?.previous_year || !kpis.previous_year.loss_usd) return null;
    return ((kpis.latest_year.loss_usd - kpis.previous_year.loss_usd) / kpis.previous_year.loss_usd) * 100;
  }, [kpis]);

  const formatMetricVal = (v: number) => (metric === "loss" ? formatUsd(v) : formatNumber(v));

  const tsOption = useMemo(() => {
    const periods = ts?.periods.map(String) ?? [];
    const series = (ts?.series ?? []).map((s) => ({
      name: hazardLabel(s.hazard),
      type: chartType,
      stack: chartType === "bar" ? "total" : undefined,
      smooth: chartType === "line" ? 0.25 : undefined,
      showSymbol: false,
      itemStyle: { color: HAZARD_META[s.hazard]?.color ?? "#276EF1" },
      lineStyle: { width: 2 },
      data: s.values,
    }));
    return {
      tooltip: { trigger: "axis", axisPointer: { type: "shadow" } },
      legend: { top: 0, textStyle: { fontSize: 11 } },
      grid: { left: 56, right: 16, top: 38, bottom: 28 },
      xAxis: {
        type: "category",
        data: periods,
        axisLabel: { fontSize: 11, fontFamily: "IBM Plex Mono, monospace" },
      },
      yAxis: {
        type: "value",
        axisLabel: {
          fontSize: 11,
          fontFamily: "IBM Plex Mono, monospace",
          formatter: (val: number) => (metric === "loss" ? formatUsd(val) : formatCompact(val)),
        },
        splitLine: { lineStyle: { color: theme === "dark" ? "rgba(237,237,237,0.07)" : "rgba(23,23,23,0.07)" } },
      },
      series,
    };
  }, [ts, chartType, metric, theme]);

  const maxBreakdown = useMemo(
    () => Math.max(...(bd?.rows.map((r) => r.value) ?? [1]), 1),
    [bd],
  );

  return (
    <div className="content">
      {error && <div className="alert-banner danger">{error}</div>}
      {!loading && kpis && kpis.events === 0 && (
        <div className="alert-banner warning" style={{ justifyContent: "space-between", flexWrap: "wrap" }}>
          <span>
            No events match this combination of filters
            {filters.q.trim() ? ` (search "${filters.q.trim()}" is active)` : ""}
          </span>
          <div style={{ display: "flex", gap: 8 }}>
            {filters.q.trim() && (
              <button
                type="button"
                className="btn"
                onClick={() => onChangeFilters({ ...filters, q: "" })}
              >
                Clear search &quot;{filters.q.trim()}&quot;
              </button>
            )}
            <button type="button" className="btn btn-primary" onClick={onResetFilters}>
              Reset all filters
            </button>
          </div>
        </div>
      )}

      {/* Asymmetric Telemetry Strip: Lead Count + 4 Secondary Metrics */}
      <div className="telemetry-strip">
        <div className="kpi-card lead">
          <div className="kpi-label">
            <span>Verified events in scope</span>
            {loading && <span className="mono">Sync</span>}
          </div>
          <div className="kpi-value">{kpis ? formatNumber(kpis.events) : "—"}</div>
          <div className="kpi-sub">
            {yoyEventsPct !== null && kpis?.latest_year && kpis?.previous_year ? (
              <>
                <span className={yoyEventsPct >= 0 ? "delta-up" : "delta-down"}>
                  {yoyEventsPct >= 0 ? "+" : ""}
                  {yoyEventsPct.toFixed(1)}%
                </span>
                <span>
                  {kpis.latest_year.year} vs {kpis.previous_year.year}
                </span>
              </>
            ) : (
              <span>{kpis ? `${formatNumber(kpis.events_with_impact)} with recorded impact` : "Loading"}</span>
            )}
          </div>
        </div>

        <div className="kpi-card">
          <div className="kpi-label">Economic loss</div>
          <div className="kpi-value">{kpis ? formatUsd(kpis.loss_usd) : "—"}</div>
          <div className="kpi-sub">
            {yoyLossPct !== null && kpis?.latest_year && kpis?.previous_year ? (
              <>
                <span className={yoyLossPct >= 0 ? "delta-up" : "delta-down"}>
                  {yoyLossPct >= 0 ? "+" : ""}
                  {yoyLossPct.toFixed(1)}%
                </span>
                <span>vs {kpis.previous_year.year}</span>
              </>
            ) : (
              <span>Property + crop damage</span>
            )}
          </div>
        </div>

        <div className="kpi-card">
          <div className="kpi-label">Fatalities</div>
          <div className="kpi-value">{kpis ? formatNumber(kpis.fatalities) : "—"}</div>
          <div className="kpi-sub">
            <span>{kpis ? `${formatNumber(kpis.injuries)} injuries` : "—"}</span>
          </div>
        </div>

        <div className="kpi-card">
          <div className="kpi-label">Severe &amp; catastrophic</div>
          <div className="kpi-value">{kpis ? formatNumber(kpis.high_severity) : "—"}</div>
          <div className="kpi-sub">
            <span style={{ color: "var(--danger)", fontWeight: 500 }}>
              {kpis ? formatNumber(kpis.catastrophic) : "—"} catastrophic
            </span>
            <span>
              {kpis && kpis.events ? `(${((kpis.high_severity / kpis.events) * 100).toFixed(1)}%)` : ""}
            </span>
          </div>
        </div>

        <div className="kpi-card">
          <div className="kpi-label">Coverage</div>
          <div className="kpi-value">{kpis ? `${kpis.countries} countries` : "—"}</div>
          <div className="kpi-sub">
            <span>{kpis ? `${kpis.us_states} US states` : "—"}</span>
          </div>
        </div>
      </div>

      {/* Primary 2/3 Chart + Ranked List */}
      <div className="grid-21">
        <div className="card">
          <div className="card-header">
            <div>
              <h2 className="card-title">Temporal distribution by hazard</h2>
              <div className="card-sub">
                {grain === "year" ? "Annual" : "Monthly"} cadence · {metric}
              </div>
            </div>
            <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
              <div className="segmented">
                {(["year", "month"] as const).map((g) => (
                  <button type="button" key={g} className={grain === g ? "active" : ""} onClick={() => setGrain(g)}>
                    {g === "year" ? "Yearly" : "Monthly"}
                  </button>
                ))}
              </div>
              <div className="segmented">
                {(["bar", "line"] as const).map((c) => (
                  <button type="button" key={c} className={chartType === c ? "active" : ""} onClick={() => setChartType(c)}>
                    {c === "bar" ? "Stacked" : "Lines"}
                  </button>
                ))}
              </div>
              <select
                className="select"
                aria-label="Timeseries metric"
                value={metric}
                onChange={(e) => setMetric(e.target.value as MetricKey)}
              >
                <option value="events">Events</option>
                <option value="loss">Economic loss</option>
                <option value="fatalities">Fatalities</option>
                <option value="injuries">Injuries</option>
              </select>
            </div>
          </div>
          <div className="card-body">
            <EChart option={tsOption} height={336} theme={theme} />
          </div>
        </div>

        <div className="card">
          <div className="card-header">
            <div>
              <h2 className="card-title">Top 10 segments</h2>
              <div className="card-sub">Ranked by {metric}</div>
            </div>
            <select
              className="select"
              aria-label="Breakdown dimension"
              value={dim}
              onChange={(e) => setDim(e.target.value as DimensionKey)}
            >
              {!isNonUsCountry && <option value="state">US State</option>}
              <option value="country">Country</option>
              <option value="hazard">Hazard type</option>
              <option value="subtype">Subtype</option>
              <option value="severity">Severity tier</option>
              <option value="source">Data source</option>
            </select>
          </div>
          <div className="card-body">
            {bd?.rows.length ? (
              <div className="rank-list">
                {bd.rows.map((r, idx) => {
                  const pct = Math.max(2, (r.value / maxBreakdown) * 100);
                  const barColor =
                    dim === "hazard"
                      ? HAZARD_META[r.key as keyof typeof HAZARD_META]?.color ?? "var(--accent)"
                      : dim === "severity"
                        ? SEVERITY_META[r.key as keyof typeof SEVERITY_META]?.color ?? "var(--accent)"
                        : idx === 0
                          ? "var(--accent)"
                          : "var(--text-muted)";
                  return (
                    <div key={String(r.key)} className="rank-row">
                      <div className="rank-meta">
                        <span style={{ fontWeight: idx === 0 ? 600 : 500, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>
                          {dim === "hazard" ? hazardLabel(String(r.key)) : String(r.key)}
                        </span>
                        <span className="mono" style={{ color: "var(--text-secondary)", flexShrink: 0 }}>
                          {formatMetricVal(r.value)}
                        </span>
                      </div>
                      <div className="rank-track">
                        <div className="rank-fill" style={{ width: `${pct}%`, background: barColor }} />
                      </div>
                    </div>
                  );
                })}
              </div>
            ) : (
              <div style={{ fontSize: 13, color: "var(--text-muted)" }}>
                No matching segments for current filters
              </div>
            )}
          </div>
        </div>
      </div>

      {/* Seasonality & Severity Matrix */}
      <div className="grid-2">
        <div className="card">
          <div className="card-header">
            <div>
              <h2 className="card-title">Monthly seasonality matrix</h2>
              <div className="card-sub">Row-normalized intra-year intensity (Jan–Dec)</div>
            </div>
          </div>
          <div className="card-body table-wrap" tabIndex={0} role="region" aria-label="Monthly seasonality matrix">
            <table className="matrix-table">
              <thead>
                <tr>
                  <th style={{ textAlign: "left" }}>Hazard</th>
                  {MONTH_LABELS.map((m) => (
                    <th key={m}>{m}</th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {(season?.rows ?? []).map((row) => {
                  const max = Math.max(...row.values, 1);
                  const color = HAZARD_META[row.hazard]?.color ?? "#276EF1";
                  return (
                    <tr key={row.hazard}>
                      <td style={{ fontWeight: 500, fontSize: 12, whiteSpace: "nowrap" }}>
                        {hazardLabel(row.hazard)}
                      </td>
                      {row.values.map((v, idx) => {
                        const alpha = 0.08 + (v / max) * 0.72;
                        return (
                          <td
                            key={idx}
                            className="matrix-cell"
                            title={`${hazardLabel(row.hazard)} · ${MONTH_LABELS[idx]}: ${formatNumber(v)}`}
                            style={{
                              backgroundColor: color,
                              opacity: v === 0 ? 0.12 : alpha,
                              color: v / max > 0.48 ? "#0B0B0C" : "var(--text-primary)",
                              fontWeight: v / max > 0.6 ? 600 : 400,
                            }}
                          >
                            {formatCompact(v)}
                          </td>
                        );
                      })}
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </div>

        <div className="card">
          <div className="card-header">
            <div>
              <h2 className="card-title">Hazard × Severity matrix</h2>
              <div className="card-sub">Hazard-aware tier share across active scope</div>
            </div>
          </div>
          <div className="card-body table-wrap" tabIndex={0} role="region" aria-label="Hazard severity matrix">
            <table className="matrix-table">
              <thead>
                <tr>
                  <th style={{ textAlign: "left" }}>Hazard</th>
                  {(matrix?.tiers ?? ["MINOR", "MODERATE", "SEVERE", "CATASTROPHIC"]).map((t) => (
                    <th key={t}>{SEVERITY_META[t]?.label ?? t}</th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {(matrix?.rows ?? []).map((row) => {
                  const total = row.values.reduce((a, b) => a + b, 0) || 1;
                  return (
                    <tr key={row.hazard}>
                      <td style={{ fontWeight: 500, fontSize: 12, whiteSpace: "nowrap" }}>
                        {hazardLabel(row.hazard)}
                      </td>
                      {row.values.map((v, idx) => {
                        const tier = matrix?.tiers[idx] ?? "MINOR";
                        const metaTier = SEVERITY_META[tier];
                        const pct = (v / total) * 100;
                        return (
                          <td
                            key={tier}
                            className="matrix-cell"
                            style={{
                              background: metaTier.bg,
                              border: `1px solid ${metaTier.border}`,
                              color: "var(--text-primary)",
                            }}
                          >
                            <div style={{ fontWeight: 600 }}>{formatNumber(v)}</div>
                            <div style={{ fontSize: 11, color: "var(--text-muted)" }}>{pct.toFixed(1)}%</div>
                          </td>
                        );
                      })}
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </div>
      </div>
    </div>
  );
}
