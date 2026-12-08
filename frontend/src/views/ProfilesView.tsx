import { useEffect, useMemo, useState } from "react";
import { EChart } from "../components/EChart";
import { api } from "../api/client";
import type {
  GlobalFilters,
  SeismicProfileResponse,
  StormProfileResponse,
  WildfireProfileResponse,
} from "../types/api";
import { MONTH_LABELS, formatCompact, formatNumber, formatUsd, hazardLabel } from "../utils/format";

interface ProfilesViewProps {
  filters: GlobalFilters;
  theme: "dark" | "light";
  onSelectEvent: (id: string) => void;
}

export function ProfilesView({ filters, theme, onSelectEvent }: ProfilesViewProps) {
  const [tab, setTab] = useState<"seismic" | "storm" | "wildfire">("seismic");
  const [floodMetric, setFloodMetric] = useState<"events" | "loss_usd">("events");
  const [seismic, setSeismic] = useState<SeismicProfileResponse | null>(null);
  const [storm, setStorm] = useState<StormProfileResponse | null>(null);
  const [wildfire, setWildfire] = useState<WildfireProfileResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (filters.hazards.length === 0) return;
    const hasQuake = filters.hazards.includes("EARTHQUAKE");
    const hasWildfire = filters.hazards.includes("WILDFIRE");
    const hasStorm = filters.hazards.some((h) =>
      h === "TORNADO" || h === "SEVERE_STORM" || h === "HAIL" || h === "FLOOD",
    );
    if (hasWildfire && !hasQuake && !hasStorm) setTab("wildfire");
    else if (hasStorm && !hasQuake && !hasWildfire) setTab("storm");
    else if (hasQuake && !hasStorm && !hasWildfire) setTab("seismic");
  }, [filters.hazards]);

  useEffect(() => {
    const ac = new AbortController();
    setLoading(true);
    setError(null);
    Promise.all([
      api.seismicProfile(filters, ac.signal),
      api.stormProfile(filters, ac.signal),
      api.wildfireProfile(filters, ac.signal),
    ])
      .then(([eq, st, wf]) => {
        setSeismic(eq);
        setStorm(st);
        setWildfire(wf);
      })
      .catch((err) => {
        if (!ac.signal.aborted) setError(err instanceof Error ? err.message : String(err));
      })
      .finally(() => {
        if (!ac.signal.aborted) setLoading(false);
      });
    return () => ac.abort();
  }, [filters]);

  const noaaScope = useMemo(() => {
    const active = filters.hazards;
    if (active.length === 0) {
      return { wind: true, flood: true, hail: true, tornado: true };
    }
    return {
      wind: active.includes("SEVERE_STORM"),
      flood: active.includes("FLOOD"),
      hail: active.includes("HAIL"),
      tornado: active.includes("TORNADO"),
    };
  }, [filters.hazards]);

  const stormStats = useMemo(() => {
    if (!storm) return null;
    const windEvents = storm.wind_gusts.reduce((s, r) => s + r.events, 0);
    const maxWind = storm.wind_gusts.reduce((m, r) => Math.max(m, r.gust_kt), 0);
    const floodEvents = storm.flood_causes.reduce((s, r) => s + r.events, 0);
    const floodLoss = storm.flood_causes.reduce((s, r) => s + r.loss_usd, 0);
    const hailEvents = storm.hail_sizes.reduce((s, r) => s + r.events, 0);
    const maxHail = storm.hail_sizes.reduce((m, r) => Math.max(m, r.size_in), 0);
    const tornadoEvents = storm.ef_scale.reduce((s, r) => s + r.events, 0);
    const tornadoFatalities = storm.ef_scale.reduce((s, r) => s + r.fatalities, 0);
    return {
      windEvents,
      maxWind,
      floodEvents,
      floodLoss,
      hailEvents,
      maxHail,
      tornadoEvents,
      tornadoFatalities,
    };
  }, [storm]);

  const gridLineColor =
    theme === "dark" ? "rgba(237,237,237,0.07)" : "rgba(23,23,23,0.07)";

  const grOption = useMemo(() => {
    const hist = seismic?.magnitude_histogram ?? [];
    return {
      tooltip: { trigger: "axis" },
      legend: { top: 0, textStyle: { fontSize: 11 } },
      grid: { left: 52, right: 56, top: 36, bottom: 32 },
      xAxis: {
        type: "category",
        name: "Mw",
        data: hist.map((h) => h.magnitude.toFixed(1)),
        axisLabel: { fontSize: 11 },
      },
      yAxis: [
        {
          type: "value",
          name: "Count",
          axisLabel: { fontSize: 11 },
          splitLine: { lineStyle: { color: gridLineColor } },
        },
        {
          type: "log",
          name: "Cum. N(>=M)",
          min: 1,
          axisLabel: { fontSize: 11 },
          splitLine: { show: false },
        },
      ],
      series: [
        {
          name: "Bin Events",
          type: "bar",
          itemStyle: { color: "#FF4D37", borderRadius: [2, 2, 0, 0] },
          data: hist.map((h) => h.events),
        },
        {
          name: "Cumulative N(>=M)",
          type: "line",
          yAxisIndex: 1,
          showSymbol: false,
          lineStyle: { color: "#276EF1", width: 2 },
          itemStyle: { color: "#276EF1" },
          data: hist.map((h) => h.cumulative),
        },
      ],
    };
  }, [seismic, gridLineColor]);

  const scatterOption = useMemo(() => {
    const pts = seismic?.scatter ?? [];
    return {
      tooltip: {
        trigger: "item",
        formatter: (p: { data: [number, number, string, string] }) =>
          `<b>${p.data[2] || p.data[3]}</b><br/>Magnitude: <b>${p.data[0]}</b><br/>Depth: <b>${p.data[1]} km</b>`,
      },
      grid: { left: 54, right: 20, top: 20, bottom: 44 },
      xAxis: {
        type: "value",
        name: "Magnitude (Mw)",
        nameLocation: "middle",
        nameGap: 26,
        scale: true,
        axisLabel: { fontSize: 11 },
        splitLine: { lineStyle: { color: gridLineColor } },
      },
      yAxis: {
        type: "value",
        name: "Depth (km)",
        inverse: true,
        axisLabel: { fontSize: 11 },
        splitLine: { lineStyle: { color: gridLineColor } },
      },
      series: [
        {
          type: "scatter",
          symbolSize: (val: number[]) => Math.max(4, (val[0] - 4.5) * 4.5),
          itemStyle: { color: "rgba(255, 77, 55, 0.65)" },
          data: pts.map((s) => [s.magnitude, s.depth_km, s.event_name ?? "", s.event_id]),
        },
      ],
    };
  }, [seismic, gridLineColor]);

  const windOption = useMemo(() => {
    const wind = storm?.wind_gusts ?? [];
    return {
      tooltip: { trigger: "axis" },
      grid: { left: 54, right: 20, top: 18, bottom: 28 },
      xAxis: {
        type: "category",
        data: wind.map((w) => `${w.gust_kt} kt`),
        axisLabel: { fontSize: 10 },
      },
      yAxis: {
        type: "value",
        axisLabel: { fontSize: 11, formatter: (v: number) => formatCompact(v) },
        splitLine: { lineStyle: { color: gridLineColor } },
      },
      series: [
        {
          name: "Wind gusts",
          type: "bar",
          itemStyle: { color: "#FFC043", borderRadius: [2, 2, 0, 0] },
          data: wind.map((w) => w.events),
        },
      ],
    };
  }, [storm, gridLineColor]);

  const floodCauseAgg = useMemo(() => {
    const byCause = new Map<string, { cause: string; events: number; loss_usd: number }>();
    for (const r of storm?.flood_causes ?? []) {
      const cur = byCause.get(r.cause) ?? { cause: r.cause, events: 0, loss_usd: 0 };
      cur.events += r.events;
      cur.loss_usd += r.loss_usd;
      byCause.set(r.cause, cur);
    }
    return [...byCause.values()]
      .sort((a, b) => b[floodMetric] - a[floodMetric])
      .slice(0, 8);
  }, [storm, floodMetric]);

  const floodOption = useMemo(() => {
    const rows = [...floodCauseAgg].reverse();
    return {
      tooltip: {
        trigger: "axis",
        axisPointer: { type: "shadow" },
      },
      grid: { left: 170, right: 24, top: 12, bottom: 26 },
      xAxis: {
        type: "value",
        axisLabel: {
          fontSize: 11,
          formatter: (v: number) => (floodMetric === "loss_usd" ? formatUsd(v) : formatCompact(v)),
        },
        splitLine: { lineStyle: { color: gridLineColor } },
      },
      yAxis: {
        type: "category",
        data: rows.map((r) => r.cause),
        axisLabel: { fontSize: 11, width: 158, overflow: "truncate" },
      },
      series: [
        {
          type: "bar",
          itemStyle: { color: "#276EF1", borderRadius: [0, 3, 3, 0] },
          data: rows.map((r) => r[floodMetric]),
        },
      ],
    };
  }, [floodCauseAgg, floodMetric, gridLineColor]);

  const efOption = useMemo(() => {
    const ef = storm?.ef_scale ?? [];
    return {
      tooltip: { trigger: "axis" },
      legend: { top: 0, textStyle: { fontSize: 11 } },
      grid: { left: 52, right: 56, top: 36, bottom: 28 },
      xAxis: { type: "category", data: ef.map((r) => r.scale), axisLabel: { fontSize: 11 } },
      yAxis: [
        {
          type: "value",
          name: "Events",
          axisLabel: { fontSize: 11 },
          splitLine: { lineStyle: { color: gridLineColor } },
        },
        { type: "value", name: "Fatalities", axisLabel: { fontSize: 11 }, splitLine: { show: false } },
      ],
      series: [
        {
          name: "Tornadoes",
          type: "bar",
          itemStyle: { color: "#B85DF5", borderRadius: [3, 3, 0, 0] },
          data: ef.map((r) => r.events),
        },
        {
          name: "Fatalities",
          type: "line",
          yAxisIndex: 1,
          itemStyle: { color: "#FF4D37" },
          lineStyle: { width: 2.5 },
          data: ef.map((r) => r.fatalities),
        },
      ],
    };
  }, [storm, gridLineColor]);

  const hailOption = useMemo(() => {
    const hail = storm?.hail_sizes ?? [];
    return {
      tooltip: { trigger: "axis" },
      grid: { left: 52, right: 20, top: 18, bottom: 28 },
      xAxis: {
        type: "category",
        data: hail.map((h) => `${h.size_in}"`),
        axisLabel: { fontSize: 10 },
      },
      yAxis: {
        type: "value",
        axisLabel: { fontSize: 11, formatter: (v: number) => formatCompact(v) },
        splitLine: { lineStyle: { color: gridLineColor } },
      },
      series: [
        {
          name: "Hail reports",
          type: "bar",
          itemStyle: { color: "#00C2B8", borderRadius: [2, 2, 0, 0] },
          data: hail.map((h) => h.events),
        },
      ],
    };
  }, [storm, gridLineColor]);

  const wfMonthlyOption = useMemo(() => {
    const rows = wildfire?.monthly ?? [];
    return {
      tooltip: { trigger: "axis" },
      legend: { top: 0, textStyle: { fontSize: 11 } },
      grid: { left: 54, right: 56, top: 36, bottom: 28 },
      xAxis: {
        type: "category",
        data: rows.map((r) => MONTH_LABELS[r.month - 1] ?? String(r.month)),
        axisLabel: { fontSize: 11 },
      },
      yAxis: [
        {
          type: "value",
          name: "Wildfires",
          axisLabel: { fontSize: 11, formatter: (v: number) => formatCompact(v) },
          splitLine: { lineStyle: { color: gridLineColor } },
        },
        {
          type: "value",
          name: "Risk Score",
          min: 0,
          max: 100,
          axisLabel: { fontSize: 11 },
          splitLine: { show: false },
        },
      ],
      series: [
        {
          name: "Wildfire events",
          type: "bar",
          itemStyle: { color: "#FF2E63", borderRadius: [3, 3, 0, 0] },
          data: rows.map((r) => r.events),
        },
        {
          name: "Mean ERA5 risk (0–100)",
          type: "line",
          yAxisIndex: 1,
          smooth: 0.25,
          itemStyle: { color: "#FFC043" },
          lineStyle: { width: 2.5 },
          data: rows.map((r) => r.mean_risk_score),
        },
      ],
    };
  }, [wildfire, gridLineColor]);

  const wfRiskTierOption = useMemo(() => {
    const rows = (wildfire?.risk_tiers ?? []).filter((r) => r.tier !== "UNSCORED");
    const colorMap: Record<string, string> = {
      LOW: "#8E8E93",
      MODERATE: "#276EF1",
      HIGH: "#FFC043",
      EXTREME: "#FF2E63",
    };
    return {
      tooltip: { trigger: "axis" },
      legend: { top: 0, textStyle: { fontSize: 11 } },
      grid: { left: 56, right: 56, top: 36, bottom: 28 },
      xAxis: { type: "category", data: rows.map((r) => r.tier), axisLabel: { fontSize: 11 } },
      yAxis: [
        {
          type: "value",
          name: "Wildfires",
          axisLabel: { fontSize: 11, formatter: (v: number) => formatCompact(v) },
          splitLine: { lineStyle: { color: gridLineColor } },
        },
        {
          type: "value",
          name: "Mean Acres",
          axisLabel: { fontSize: 11, formatter: (v: number) => formatCompact(v) },
          splitLine: { show: false },
        },
      ],
      series: [
        {
          name: "Scored wildfires",
          type: "bar",
          data: rows.map((r) => ({
            value: r.events,
            itemStyle: { color: colorMap[r.tier] ?? "#276EF1", borderRadius: [3, 3, 0, 0] },
          })),
        },
        {
          name: "Mean acres burned",
          type: "line",
          yAxisIndex: 1,
          itemStyle: { color: "#FF7D3B" },
          lineStyle: { width: 2.5 },
          data: rows.map((r) => r.mean_acres ?? 0),
        },
      ],
    };
  }, [wildfire, gridLineColor]);

  return (
    <div className="content">
      {error && <div className="alert-banner danger">{error}</div>}

      <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", flexWrap: "wrap", gap: 12 }}>
        <div className="segmented" role="tablist" aria-label="Hazard profile tabs">
          <button
            type="button"
            id="tab-seismic"
            role="tab"
            aria-selected={tab === "seismic"}
            className={tab === "seismic" ? "active" : ""}
            onClick={() => setTab("seismic")}
          >
            Seismic Profile (USGS)
          </button>
          <button
            type="button"
            id="tab-storm"
            role="tab"
            aria-selected={tab === "storm"}
            className={tab === "storm" ? "active" : ""}
            onClick={() => setTab("storm")}
          >
            Storm &amp; Flood Profile (NOAA)
          </button>
          <button
            type="button"
            id="tab-wildfire"
            role="tab"
            aria-selected={tab === "wildfire"}
            className={tab === "wildfire" ? "active" : ""}
            onClick={() => setTab("wildfire")}
          >
            Wildfire &amp; Risk (NIFC / ERA5)
          </button>
        </div>
        {loading && <span className="mono" style={{ fontSize: 12, color: "var(--text-muted)" }}>Computing profile</span>}
      </div>

      {tab === "seismic" && seismic && (
        <>
          <div className="kpi-grid">
            <div className="kpi-card">
              <div className="kpi-label">Earthquakes</div>
              <div className="kpi-value">{formatNumber(seismic.stats.n)}</div>
              <div className="kpi-sub">Global M{seismic.completeness_mag.toFixed(1)}+ catalog</div>
            </div>
            <div className="kpi-card">
              <div className="kpi-label">Mean / Max Mag</div>
              <div className="kpi-value">
                {seismic.stats.mean_mag.toFixed(2)} / {seismic.stats.max_mag.toFixed(1)}
              </div>
              <div className="kpi-sub">Median depth {seismic.stats.median_depth_km.toFixed(1)} km</div>
            </div>
            <div className="kpi-card">
              <div className="kpi-label">Gutenberg-Richter b</div>
              <div className="kpi-value">{seismic.b_value ?? "—"}</div>
              <div className="kpi-sub">
                a-value {seismic.a_value ?? "—"} (Mc = {seismic.completeness_mag})
              </div>
            </div>
            <div className="kpi-card">
              <div className="kpi-label">Tsunami Messaging</div>
              <div className="kpi-value">{formatNumber(seismic.stats.tsunami_flagged)}</div>
              <div className="kpi-sub">{formatNumber(seismic.stats.pager_orange_red)} PAGER Orange/Red</div>
            </div>
          </div>

          <div className="grid-2">
            <div className="card">
              <div className="card-header">
                <div>
                  <h2 className="card-title">Gutenberg-Richter frequency-magnitude</h2>
                  <div className="card-sub">0.1 Mw bins vs. log₁₀ cumulative N(&ge;M)</div>
                </div>
              </div>
              <div className="card-body">
                <EChart option={grOption} height={300} theme={theme} />
              </div>
            </div>

            <div className="card">
              <div className="card-header">
                <div>
                  <h2 className="card-title">Hypocenter depth vs. magnitude</h2>
                  <div className="card-sub">Top 1,500 seismic events · click a point to inspect</div>
                </div>
              </div>
              <div className="card-body">
                <EChart
                  option={scatterOption}
                  height={300}
                  theme={theme}
                  onPointClick={(p) => {
                    const item = p as { data?: [number, number, string, string] };
                    if (item.data?.[3]) onSelectEvent(item.data[3]);
                  }}
                />
              </div>
            </div>
          </div>

          <div className="grid-2">
            <div className="card">
              <div className="card-header">
                <h2 className="card-title">Focal depth bands &amp; PAGER alerts</h2>
              </div>
              <div className="card-body" style={{ display: "flex", flexDirection: "column", gap: 14 }}>
                <table className="data-table compact">
                  <thead>
                    <tr>
                      <th>Depth Band</th>
                      <th className="num-col">Events</th>
                      <th className="num-col">Mean Mag</th>
                    </tr>
                  </thead>
                  <tbody>
                    {seismic.depth_bands.map((d) => (
                      <tr key={d.band}>
                        <td>{d.band}</td>
                        <td className="num-col">{formatNumber(d.events)}</td>
                        <td className="num-col">{d.mean_mag.toFixed(2)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>

                <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
                  {seismic.alert_levels.map((a) => (
                    <div key={a.alert} className="kv-box" style={{ flex: "1 1 110px" }}>
                      <div className="kv-k">PAGER: {a.alert}</div>
                      <div className="kv-v mono">{formatNumber(a.events)}</div>
                    </div>
                  ))}
                </div>
              </div>
            </div>

            <div className="card">
              <div className="card-header">
                <h2 className="card-title">Top 15 strongest earthquakes</h2>
              </div>
              <div className="table-wrap">
                <table className="data-table compact">
                  <thead>
                    <tr>
                      <th>Date</th>
                      <th>Location</th>
                      <th className="num-col">Mag</th>
                      <th className="num-col">Depth</th>
                    </tr>
                  </thead>
                  <tbody>
                    {seismic.strongest.map((q) => (
                      <tr key={q.event_id} className="clickable" onClick={() => onSelectEvent(q.event_id)}>
                        <td className="mono">{q.date}</td>
                        <td>{q.event_name || q.country_name || q.event_id}</td>
                        <td className="num-col" style={{ fontWeight: 600, color: "var(--danger)" }}>
                          {q.magnitude.toFixed(1)}
                        </td>
                        <td className="num-col">{q.depth_km.toFixed(0)} km</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          </div>
        </>
      )}

      {tab === "storm" && storm && stormStats && (
        <>
          <div className="kpi-grid">
            <div className="kpi-card">
              <div className="kpi-label">Severe storm gusts</div>
              <div className="kpi-value">{formatNumber(stormStats.windEvents)}</div>
              <div className="kpi-sub">
                {stormStats.maxWind ? `Peak gust ${stormStats.maxWind} kt` : "No gust measurements"}
              </div>
            </div>
            <div className="kpi-card">
              <div className="kpi-label">Flood events</div>
              <div className="kpi-value">{formatNumber(stormStats.floodEvents)}</div>
              <div className="kpi-sub">{formatUsd(stormStats.floodLoss)} recorded loss</div>
            </div>
            <div className="kpi-card">
              <div className="kpi-label">Hail reports</div>
              <div className="kpi-value">{formatNumber(stormStats.hailEvents)}</div>
              <div className="kpi-sub">
                {stormStats.maxHail ? `Max diameter ${stormStats.maxHail}"` : "No hail measurements"}
              </div>
            </div>
            <div className="kpi-card">
              <div className="kpi-label">Tornadoes (EF0–EF5)</div>
              <div className="kpi-value">{formatNumber(stormStats.tornadoEvents)}</div>
              <div className="kpi-sub">{formatNumber(stormStats.tornadoFatalities)} fatalities</div>
            </div>
          </div>

          {(noaaScope.wind || noaaScope.hail) && (
            <div className={noaaScope.wind && noaaScope.hail ? "grid-2" : undefined}>
              {noaaScope.wind && (
                <div className="card">
                  <div className="card-header">
                    <div>
                      <h2 className="card-title">Severe storm peak wind gusts (knots)</h2>
                      <div className="card-sub">5 kt bins across convective storm reports</div>
                    </div>
                  </div>
                  <div className="card-body">
                    {storm.wind_gusts.length ? (
                      <EChart option={windOption} height={280} theme={theme} />
                    ) : (
                      <div style={{ padding: 24, color: "var(--text-muted)", fontSize: 13 }}>
                        No wind gust measurements in the current filter slice
                      </div>
                    )}
                  </div>
                </div>
              )}

              {noaaScope.hail && (
                <div className="card">
                  <div className="card-header">
                    <div>
                      <h2 className="card-title">Hail diameter distribution (inches)</h2>
                      <div className="card-sub">0.25&quot; binned NOAA Storm Events</div>
                    </div>
                  </div>
                  <div className="card-body">
                    {storm.hail_sizes.length ? (
                      <EChart option={hailOption} height={280} theme={theme} />
                    ) : (
                      <div style={{ padding: 24, color: "var(--text-muted)", fontSize: 13 }}>
                        No hail diameter measurements in the current filter slice
                      </div>
                    )}
                  </div>
                </div>
              )}
            </div>
          )}

          {noaaScope.tornado && (
            <div className="grid-2">
              <div className="card">
                <div className="card-header">
                  <div>
                    <h2 className="card-title">Tornado Enhanced Fujita (EF) scale</h2>
                    <div className="card-sub">Event counts vs. fatalities across EF0–EF5</div>
                  </div>
                </div>
                <div className="card-body">
                  {storm.ef_scale.length ? (
                    <EChart option={efOption} height={280} theme={theme} />
                  ) : (
                    <div style={{ padding: 24, color: "var(--text-muted)", fontSize: 13 }}>
                      No tornado EF records in the current filter slice
                    </div>
                  )}
                </div>
              </div>

              <div className="card">
                <div className="card-header">
                  <div>
                    <h2 className="card-title">EF scale telemetry summary</h2>
                    <div className="card-sub">Mean track length and economic loss</div>
                  </div>
                </div>
                <div className="table-wrap">
                  <table className="data-table compact">
                    <thead>
                      <tr>
                        <th>Scale</th>
                        <th className="num-col">Events</th>
                        <th className="num-col">Fatalities</th>
                        <th className="num-col">Mean Track (mi)</th>
                        <th className="num-col">Loss (USD)</th>
                      </tr>
                    </thead>
                    <tbody>
                      {storm.ef_scale.map((r) => (
                        <tr key={r.scale}>
                          <td className="mono" style={{ fontWeight: 600 }}>{r.scale}</td>
                          <td className="num-col">{formatNumber(r.events)}</td>
                          <td className="num-col">{formatNumber(r.fatalities)}</td>
                          <td className="num-col">{r.mean_length_mi?.toFixed(2) ?? "—"}</td>
                          <td className="num-col">{formatUsd(r.loss_usd)}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            </div>
          )}

          {noaaScope.flood && (
            <div className="grid-2">
              <div className="card">
                <div className="card-header">
                  <div>
                    <h2 className="card-title">Flood causes &amp; impact</h2>
                    <div className="card-sub">Ranked by {floodMetric === "loss_usd" ? "economic loss" : "event count"}</div>
                  </div>
                  <div className="segmented">
                    <button
                      type="button"
                      className={floodMetric === "events" ? "active" : ""}
                      onClick={() => setFloodMetric("events")}
                    >
                      Events
                    </button>
                    <button
                      type="button"
                      className={floodMetric === "loss_usd" ? "active" : ""}
                      onClick={() => setFloodMetric("loss_usd")}
                    >
                      Loss (USD)
                    </button>
                  </div>
                </div>
                <div className="card-body">
                  {floodCauseAgg.length ? (
                    <EChart option={floodOption} height={280} theme={theme} />
                  ) : (
                    <div style={{ padding: 24, color: "var(--text-muted)", fontSize: 13 }}>
                      No flood records in the current filter slice
                    </div>
                  )}
                </div>
              </div>

              <div className="card">
                <div className="card-header">
                  <div>
                    <h2 className="card-title">Flood causes &amp; subtypes</h2>
                    <div className="card-sub">Flash flood vs. riverine flood breakdown</div>
                  </div>
                </div>
                <div className="table-wrap" style={{ maxHeight: 312 }}>
                  <table className="data-table compact">
                    <thead>
                      <tr>
                        <th>Flood Cause</th>
                        <th>Subtype</th>
                        <th className="num-col">Events</th>
                        <th className="num-col">Economic Loss</th>
                      </tr>
                    </thead>
                    <tbody>
                      {storm.flood_causes.map((f, i) => (
                        <tr key={i}>
                          <td style={{ fontWeight: 500 }}>{f.cause}</td>
                          <td>{f.subtype || "—"}</td>
                          <td className="num-col">{formatNumber(f.events)}</td>
                          <td className="num-col">{formatUsd(f.loss_usd)}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            </div>
          )}
        </>
      )}

      {tab === "wildfire" && wildfire && (
        <div role="tabpanel" aria-labelledby="tab-wildfire" style={{ display: "flex", flexDirection: "column", gap: 20 }}>
          <div className="kpi-grid">
            <div className="kpi-card">
              <div className="kpi-label">Wildfires in scope</div>
              <div className="kpi-value">{formatNumber(wildfire.stats.n)}</div>
              <div className="kpi-sub">
                {formatNumber(wildfire.stats.natural_count)} natural · {formatNumber(wildfire.stats.human_count)} human
              </div>
            </div>
            <div className="kpi-card">
              <div className="kpi-label">Total burned area</div>
              <div className="kpi-value">{formatCompact(wildfire.stats.total_acres)} ac</div>
              <div className="kpi-sub">Max single fire {formatCompact(wildfire.stats.max_acres)} ac</div>
            </div>
            <div className="kpi-card">
              <div className="kpi-label">Mean ERA5 risk score</div>
              <div className="kpi-value">{wildfire.stats.mean_risk_score || "—"} / 100</div>
              <div className="kpi-sub">
                {formatNumber(wildfire.stats.high_extreme_risk)} high/extreme · {formatNumber(wildfire.stats.weather_matched)} weather-matched
              </div>
            </div>
            <div className="kpi-card">
              <div className="kpi-label">Loss &amp; suppression</div>
              <div className="kpi-value">{formatUsd(wildfire.stats.total_loss_usd)}</div>
              <div className="kpi-sub">
                {formatNumber(wildfire.stats.fatalities)} fatalities · {formatUsd(wildfire.stats.total_cost_usd)} est. suppression
              </div>
            </div>
          </div>

          <div className="grid-2">
            <div className="card">
              <div className="card-header">
                <div>
                  <h2 className="card-title">Monthly wildfires vs. ERA5 fire-weather risk</h2>
                  <div className="card-sub">Event frequency against composite temp / RH / wind / rain risk</div>
                </div>
              </div>
              <div className="card-body">
                <EChart option={wfMonthlyOption} height={300} theme={theme} />
              </div>
            </div>

            <div className="card">
              <div className="card-header">
                <div>
                  <h2 className="card-title">Fire-weather risk tier vs. burned area</h2>
                  <div className="card-sub">ERA5 Hot-Dry-Windy composite tiers (LOW–EXTREME)</div>
                </div>
              </div>
              <div className="card-body">
                {wildfire.risk_tiers.some((r) => r.tier !== "UNSCORED") ? (
                  <EChart option={wfRiskTierOption} height={300} theme={theme} />
                ) : (
                  <div style={{ padding: 24, color: "var(--text-muted)", fontSize: 13 }}>
                    No ERA5 weather-matched wildfires in the current filter slice
                  </div>
                )}
              </div>
            </div>
          </div>

          <div className="grid-2">
            <div className="card">
              <div className="card-header">
                <div>
                  <h2 className="card-title">Cross-hazard wildfire correlations (US)</h2>
                  <div className="card-sub">Post-fire burn-scar cascades &amp; storm-preceded ignitions</div>
                </div>
              </div>
              <div className="card-body" style={{ display: "flex", flexDirection: "column", gap: 14 }}>
                <div className="nav-section-label" style={{ paddingLeft: 0 }}>
                  Post-wildfire flood &amp; landslide cascades (within 365 days &amp; ~55 km)
                </div>
                <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
                  {wildfire.correlations.post_fire_cascades.length ? (
                    wildfire.correlations.post_fire_cascades.map((c) => (
                      <div key={c.secondary_hazard} className="kv-box" style={{ flex: "1 1 160px" }}>
                        <div className="kv-k">Post-fire {hazardLabel(c.secondary_hazard)}</div>
                        <div className="kv-v mono">{formatNumber(c.events)} events</div>
                        <div style={{ fontSize: 11, color: "var(--text-muted)" }}>
                          Near {formatNumber(c.linked_wildfires)} prior wildfires
                        </div>
                      </div>
                    ))
                  ) : (
                    <div style={{ fontSize: 12, color: "var(--text-muted)" }}>No post-fire cascades in current scope</div>
                  )}
                </div>

                <div className="nav-section-label" style={{ paddingLeft: 0 }}>
                  Severe storms / tornadoes within 7 days before wildfire (~80 km)
                </div>
                <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
                  {wildfire.correlations.storm_preceded.length ? (
                    wildfire.correlations.storm_preceded.map((s) => (
                      <div key={s.fire_cause} className="kv-box" style={{ flex: "1 1 130px" }}>
                        <div className="kv-k">Cause: {s.fire_cause}</div>
                        <div className="kv-v mono">{formatNumber(s.wildfires_preceded_by_storm)} fires</div>
                      </div>
                    ))
                  ) : (
                    <div style={{ fontSize: 12, color: "var(--text-muted)" }}>No storm-preceded wildfires in current scope</div>
                  )}
                </div>

                <div className="nav-section-label" style={{ paddingLeft: 0 }}>
                  ERA5 weather averages by risk tier
                </div>
                <div className="table-wrap" tabIndex={0} role="region" aria-label="Wildfire risk tier weather averages">
                  <table className="data-table compact">
                    <thead>
                      <tr>
                        <th scope="col">Tier</th>
                        <th scope="col" className="num-col">Events</th>
                        <th scope="col" className="num-col">Max °C</th>
                        <th scope="col" className="num-col">Min RH%</th>
                        <th scope="col" className="num-col">Gust km/h</th>
                      </tr>
                    </thead>
                    <tbody>
                      {wildfire.risk_tiers.filter((r) => r.tier !== "UNSCORED").map((r) => (
                        <tr key={r.tier}>
                          <td className="mono" style={{ fontWeight: 600 }}>{r.tier}</td>
                          <td className="num-col">{formatNumber(r.events)}</td>
                          <td className="num-col">{r.mean_temp_c ?? "—"}</td>
                          <td className="num-col">{r.mean_rh_min ?? "—"}</td>
                          <td className="num-col">{r.mean_wind_gust_kmh ?? "—"}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            </div>

            <div className="card">
              <div className="card-header">
                <div>
                  <h2 className="card-title">State multi-hazard co-occurrence</h2>
                  <div className="card-sub">Top wildfire states vs. severe storms, floods &amp; landslides</div>
                </div>
              </div>
              <div className="table-wrap" tabIndex={0} role="region" aria-label="State multi-hazard co-occurrence">
                <table className="data-table compact">
                  <thead>
                    <tr>
                      <th scope="col">State</th>
                      <th scope="col" className="num-col">Wildfires</th>
                      <th scope="col" className="num-col">Storms</th>
                      <th scope="col" className="num-col">Floods</th>
                      <th scope="col" className="num-col">Landslides</th>
                    </tr>
                  </thead>
                  <tbody>
                    {wildfire.correlations.state_cooccurrence.map((s) => (
                      <tr key={s.state}>
                        <td style={{ fontWeight: 500 }}>{s.state}</td>
                        <td className="num-col" style={{ color: "#FF2E63", fontWeight: 600 }}>{formatNumber(s.wildfires)}</td>
                        <td className="num-col">{formatNumber(s.severe_storms)}</td>
                        <td className="num-col">{formatNumber(s.floods)}</td>
                        <td className="num-col">{formatNumber(s.landslides)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          </div>

          <div className="card">
            <div className="card-header">
              <div>
                <h2 className="card-title">Top 15 largest wildfires</h2>
                <div className="card-sub">Ranked by acres burned · click a row to inspect full telemetry</div>
              </div>
            </div>
            <div className="table-wrap" tabIndex={0} role="region" aria-label="Top 15 largest wildfires">
              <table className="data-table compact">
                <thead>
                  <tr>
                    <th scope="col">Date</th>
                    <th scope="col">Incident</th>
                    <th scope="col">State</th>
                    <th scope="col">Cause</th>
                    <th scope="col" className="num-col">Acres</th>
                    <th scope="col" className="num-col">Risk Score</th>
                    <th scope="col" className="num-col">Fatalities</th>
                    <th scope="col" className="num-col">Loss (USD)</th>
                  </tr>
                </thead>
                <tbody>
                  {wildfire.largest.map((w) => (
                    <tr key={w.event_id} className="clickable" onClick={() => onSelectEvent(w.event_id)}>
                      <td className="mono">{w.date}</td>
                      <td style={{ fontWeight: 500 }}>{w.event_name || w.event_id}</td>
                      <td>{w.state || "—"}</td>
                      <td>{w.fire_cause || "—"}</td>
                      <td className="num-col" style={{ fontWeight: 600 }}>{formatNumber(w.acres_burned)}</td>
                      <td className="num-col">{w.risk_score !== null ? `${w.risk_score} (${w.risk_tier})` : "—"}</td>
                      <td className="num-col">{formatNumber(w.fatalities)}</td>
                      <td className="num-col">{formatUsd(w.loss_usd)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
