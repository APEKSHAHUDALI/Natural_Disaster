import { useEffect, useMemo, useRef, useState } from "react";
import L from "leaflet";
import "leaflet/dist/leaflet.css";
import { Compass, Crosshair, Layers, MapPin } from "lucide-react";
import { api } from "../api/client";
import type { GeoGridCell, GeoPoint, GlobalFilters, SeverityTier } from "../types/api";
import {
  HAZARD_META,
  SEVERITY_META,
  formatNumber,
  formatUsd,
  hazardLabel,
} from "../utils/format";

interface GeoViewProps {
  filters: GlobalFilters;
  theme: "dark" | "light";
  onSelectEvent: (id: string) => void;
}

type LayerMode = "hybrid" | "grid" | "markers";
type ScaleMetric = "events" | "loss_usd" | "fatalities";

interface GeoBounds {
  lat_min: number;
  lat_max: number;
  lon_min: number;
  lon_max: number;
}

const THEATERS: {
  id: string;
  label: string;
  center: [number, number];
  zoom: number;
  bounds?: GeoBounds;
  unwrapPacific?: boolean;
}[] = [
  { id: "global", label: "Global", center: [20, 0], zoom: 2 },
  {
    id: "usa",
    label: "United States",
    center: [38.5, -96],
    zoom: 4,
    bounds: { lat_min: 24, lat_max: 50, lon_min: -126, lon_max: -66 },
  },
  {
    id: "pacific",
    label: "Ring of Fire",
    center: [12, 168],
    zoom: 3,
    bounds: { lat_min: -60, lat_max: 65, lon_min: 95, lon_max: -125 },
    unwrapPacific: true,
  },
  {
    id: "europe",
    label: "Europe & Med",
    center: [44, 16],
    zoom: 4,
    bounds: { lat_min: 28, lat_max: 65, lon_min: -15, lon_max: 45 },
  },
  {
    id: "americas",
    label: "South America",
    center: [-20, -60],
    zoom: 3,
    bounds: { lat_min: -58, lat_max: 14, lon_min: -84, lon_max: -32 },
  },
];

const TIER_ORDER: Record<SeverityTier, number> = {
  MINOR: 0,
  MODERATE: 1,
  SEVERE: 2,
  CATASTROPHIC: 3,
};

export function GeoView({ filters, theme, onSelectEvent }: GeoViewProps) {
  const mapElRef = useRef<HTMLDivElement | null>(null);
  const mapRef = useRef<L.Map | null>(null);
  const tileRef = useRef<L.TileLayer | null>(null);
  const rendererRef = useRef<L.Canvas | null>(null);
  const gridLayerRef = useRef<L.LayerGroup | null>(null);
  const pointsLayerRef = useRef<L.LayerGroup | null>(null);
  const highlightLayerRef = useRef<L.LayerGroup | null>(null);

  const [cells, setCells] = useState<GeoGridCell[]>([]);
  const [points, setPoints] = useState<GeoPoint[]>([]);
  const [layerMode, setLayerMode] = useState<LayerMode>("hybrid");
  const [cellDeg, setCellDeg] = useState<number>(2.0);
  const [pointLimit, setPointLimit] = useState<number>(600);
  const [colorBy, setColorBy] = useState<ScaleMetric>("events");
  const [inspectorTab, setInspectorTab] = useState<"hotspots" | "events">("hotspots");
  const [selectedCell, setSelectedCell] = useState<GeoGridCell | null>(null);
  const [activeTheater, setActiveTheater] = useState<string>("global");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const hasGeoFilter = filters.countries.length > 0 || filters.states.length > 0;
  const theaterObj = useMemo(
    () => THEATERS.find((t) => t.id === activeTheater),
    [activeTheater],
  );
  const activeBounds = hasGeoFilter ? undefined : theaterObj?.bounds;
  const unwrapPacific = !hasGeoFilter && Boolean(theaterObj?.unwrapPacific);

  const displayLon = (lon: number) => (unwrapPacific && lon < 0 ? lon + 360 : lon);

  // Initialize Leaflet map with Canvas renderer for 60fps cell & marker performance
  useEffect(() => {
    const el = mapElRef.current;
    if (!el || mapRef.current) return;

    const canvasRenderer = L.canvas({ padding: 0.4 });
    rendererRef.current = canvasRenderer;

    const map = L.map(el, {
      center: [20, 0],
      zoom: 2,
      minZoom: 2,
      maxZoom: 13,
      worldCopyJump: true,
      preferCanvas: true,
    });
    mapRef.current = map;
    gridLayerRef.current = L.layerGroup().addTo(map);
    highlightLayerRef.current = L.layerGroup().addTo(map);
    pointsLayerRef.current = L.layerGroup().addTo(map);

    return () => {
      map.remove();
      mapRef.current = null;
      rendererRef.current = null;
    };
  }, []);

  // Swap Esri monochrome basemap when theme toggles
  useEffect(() => {
    const map = mapRef.current;
    if (!map) return;
    if (tileRef.current) tileRef.current.remove();

    const service =
      theme === "dark"
        ? "Canvas/World_Dark_Gray_Base"
        : "Canvas/World_Light_Gray_Base";
    tileRef.current = L.tileLayer(
      `https://server.arcgisonline.com/ArcGIS/rest/services/${service}/MapServer/tile/{z}/{y}/{x}`,
      {
        attribution: "Tiles &copy; Esri",
        maxZoom: 16,
      },
    ).addTo(map);
  }, [theme]);

  // Clear theater override if user chooses a country or state filter
  useEffect(() => {
    if (hasGeoFilter) setActiveTheater("global");
  }, [hasGeoFilter]);

  // Fetch spatial data when filters, theater, or resolution change
  useEffect(() => {
    const ac = new AbortController();
    setLoading(true);
    setError(null);
    setSelectedCell(null);
    Promise.all([
      api.geoGrid(filters, cellDeg, activeBounds, ac.signal),
      api.geoPoints(filters, pointLimit, activeBounds, ac.signal),
    ])
      .then(([g, p]) => {
        setCells(g.cells);
        setPoints(p.points);

        const map = mapRef.current;
        if (map && hasGeoFilter) {
          const coords: [number, number][] = p.points.length
            ? p.points.map((pt) => [pt.lat, pt.lon])
            : g.cells.map((c) => [c.lat, c.lon]);
          if (coords.length > 0) {
            const bounds = L.latLngBounds(coords);
            map.fitBounds(bounds, { padding: [36, 36], maxZoom: 7, animate: true });
          }
        }
      })
      .catch((err) => {
        if (!ac.signal.aborted) setError(err instanceof Error ? err.message : String(err));
      })
      .finally(() => {
        if (!ac.signal.aborted) setLoading(false);
      });
    return () => ac.abort();
  }, [filters, cellDeg, pointLimit, activeBounds, hasGeoFilter]);

  const sortedHotspots = useMemo(() => {
    return [...cells].sort((a, b) => b[colorBy] - a[colorBy]).slice(0, 15);
  }, [cells, colorBy]);

  const stats = useMemo(() => {
    const peakCell = sortedHotspots[0] ?? null;
    const catastrophicCount = points.filter((p) => p.severity_tier === "CATASTROPHIC").length;
    const totalMappedLoss = cells.reduce((s, c) => s + c.loss_usd, 0);
    return {
      cellCount: cells.length,
      peakCell,
      markerCount: points.length,
      catastrophicCount,
      totalMappedLoss,
    };
  }, [cells, points, sortedHotspots]);

  const maxMetricVal = useMemo(
    () => Math.max(...cells.map((c) => Math.max(c[colorBy], 1)), 1),
    [cells, colorBy],
  );

  // Render degree-square density cells
  useEffect(() => {
    const group = gridLayerRef.current;
    const renderer = rendererRef.current;
    if (!group || !renderer) return;
    group.clearLayers();
    if (layerMode === "markers" || !cells.length) return;

    const half = cellDeg / 2;
    const baseOpacity = layerMode === "hybrid" ? 0.42 : 0.72;

    for (const c of cells) {
      const val = c[colorBy];
      const norm = Math.sqrt(Math.max(val, 0) / maxMetricVal);
      const color = HAZARD_META[c.top_hazard]?.color ?? "#276EF1";
      const lon = displayLon(c.lon);

      const rect = L.rectangle(
        [
          [Math.max(-85, c.lat - half), lon - half],
          [Math.min(85, c.lat + half), lon + half],
        ],
        {
          renderer,
          color,
          weight: layerMode === "grid" ? 0.6 : 0.35,
          opacity: layerMode === "grid" ? 0.45 : 0.25,
          fillColor: color,
          fillOpacity: 0.1 + norm * baseOpacity,
        },
      );

      rect.bindTooltip(
        `<div style="font-size:12px">
          <strong>${hazardLabel(c.top_hazard)} cell</strong> (${c.lat.toFixed(1)}°, ${c.lon.toFixed(1)}°)<br/>
          Events: <b>${formatNumber(c.events)}</b> · Loss: <b>${formatUsd(c.loss_usd)}</b><br/>
          Fatalities: <b>${formatNumber(c.fatalities)}</b> · Max: <b>${c.max_tier}</b>
        </div>`,
        { sticky: true },
      );

      rect.on("click", () => {
        setSelectedCell(c);
      });

      rect.addTo(group);
    }
  }, [cells, layerMode, colorBy, cellDeg, maxMetricVal, unwrapPacific]);

  // Render highlight outline for selected cell
  useEffect(() => {
    const hl = highlightLayerRef.current;
    if (!hl) return;
    hl.clearLayers();
    if (!selectedCell) return;

    const half = cellDeg / 2;
    const lon = displayLon(selectedCell.lon);
    L.rectangle(
      [
        [Math.max(-85, selectedCell.lat - half), lon - half],
        [Math.min(85, selectedCell.lat + half), lon + half],
      ],
      {
        color: theme === "dark" ? "#FFFFFF" : "#171717",
        weight: 2,
        fillOpacity: 0.08,
        interactive: false,
      },
    ).addTo(hl);
  }, [selectedCell, cellDeg, theme, unwrapPacific]);

  // Render stratified event pins sorted Minor -> Catastrophic so highest severity sits on top
  useEffect(() => {
    const group = pointsLayerRef.current;
    const renderer = rendererRef.current;
    if (!group || !renderer) return;
    group.clearLayers();
    if (layerMode === "grid" || !points.length) return;

    const ordered = [...points].sort(
      (a, b) => (TIER_ORDER[a.severity_tier] ?? 0) - (TIER_ORDER[b.severity_tier] ?? 0),
    );

    for (const pt of ordered) {
      const hColor = HAZARD_META[pt.hazard]?.color ?? "#276EF1";
      const radius =
        pt.severity_tier === "CATASTROPHIC"
          ? 6.5
          : pt.severity_tier === "SEVERE"
            ? 5.0
            : pt.severity_tier === "MODERATE"
              ? 4.0
              : 3.4;

      const marker = L.circleMarker([pt.lat, displayLon(pt.lon)], {
        renderer,
        radius,
        color: theme === "dark" ? "#0B0B0C" : "#FFFFFF",
        weight: 1.1,
        fillColor: hColor,
        fillOpacity: 0.9,
      });

      const container = document.createElement("div");
      container.style.fontSize = "12px";
      container.style.minWidth = "190px";
      container.innerHTML = `
        <div style="font-weight:600;margin-bottom:4px">${pt.event_name || hazardLabel(pt.hazard)}</div>
        <div style="opacity:0.75;margin-bottom:6px">${pt.event_id} · ${pt.date}</div>
        <div>Hazard: <b>${hazardLabel(pt.hazard)}</b></div>
        <div>Severity: <b>${pt.severity_tier}</b></div>
        <div>Fatalities: <b>${formatNumber(pt.fatalities_total)}</b> · Loss: <b>${formatUsd(pt.loss_usd)}</b></div>
      `;
      const btn = document.createElement("button");
      btn.type = "button";
      btn.textContent = "Inspect telemetry";
      btn.className = "btn btn-primary";
      btn.style.marginTop = "8px";
      btn.style.width = "100%";
      btn.onclick = () => onSelectEvent(pt.event_id);
      container.appendChild(btn);

      marker.bindPopup(container);
      marker.addTo(group);
    }
  }, [points, layerMode, theme, onSelectEvent, unwrapPacific]);

  const flyToTheater = (t: (typeof THEATERS)[number]) => {
    setActiveTheater(t.id);
    mapRef.current?.flyTo(t.center, t.zoom, { duration: 0.6 });
  };

  const flyToCell = (c: GeoGridCell) => {
    setSelectedCell(c);
    mapRef.current?.flyTo([c.lat, displayLon(c.lon)], Math.max(mapRef.current.getZoom(), 6), {
      duration: 0.5,
    });
  };

  const flyToPoint = (pt: GeoPoint) => {
    mapRef.current?.flyTo([pt.lat, displayLon(pt.lon)], 7, { duration: 0.5 });
    onSelectEvent(pt.event_id);
  };

  const formatMetric = (c: GeoGridCell) =>
    colorBy === "loss_usd"
      ? formatUsd(c.loss_usd)
      : colorBy === "fatalities"
        ? `${formatNumber(c.fatalities)} dead`
        : `${formatNumber(c.events)} events`;

  return (
    <div className="content">
      {error && <div className="alert-banner danger">{error}</div>}

      {/* Spatial Telemetry KPI Strip */}
      <div className="kpi-grid">
        <div className="kpi-card">
          <div className="kpi-label">Active grid cells</div>
          <div className="kpi-value">{formatNumber(stats.cellCount)}</div>
          <div className="kpi-sub">Resolution {cellDeg.toFixed(1)}° × {cellDeg.toFixed(1)}°</div>
        </div>
        <div className="kpi-card">
          <div className="kpi-label">Peak cell ({colorBy.replace("_usd", "")})</div>
          <div className="kpi-value">
            {stats.peakCell ? formatMetric(stats.peakCell) : "—"}
          </div>
          <div className="kpi-sub">
            {stats.peakCell
              ? `${hazardLabel(stats.peakCell.top_hazard)} at ${stats.peakCell.lat.toFixed(1)}°, ${stats.peakCell.lon.toFixed(1)}°`
              : "No active cells"}
          </div>
        </div>
        <div className="kpi-card">
          <div className="kpi-label">Mapped severity markers</div>
          <div className="kpi-value">{formatNumber(stats.markerCount)}</div>
          <div className="kpi-sub">{formatNumber(stats.catastrophicCount)} catastrophic in slice</div>
        </div>
        <div className="kpi-card">
          <div className="kpi-label">Grid-total economic loss</div>
          <div className="kpi-value">{formatUsd(stats.totalMappedLoss)}</div>
          <div className="kpi-sub">{loading ? "Updating spatial layers" : "Across active coordinates"}</div>
        </div>
      </div>

      {/* Main Map + Spatial Inspector */}
      <div className="grid-21">
        <div className="card">
          <div className="geo-toolbar">
            <div className="geo-presets" role="group" aria-label="Region presets">
              <span style={{ display: "inline-flex", alignItems: "center", gap: 5, fontSize: 12, color: "var(--text-muted)", marginRight: 4 }}>
                <Compass size={14} strokeWidth={1.5} />
                Region
              </span>
              {THEATERS.map((t) => (
                <button
                  key={t.id}
                  type="button"
                  className={`chip ${activeTheater === t.id && !hasGeoFilter ? "active" : ""}`}
                  onClick={() => flyToTheater(t)}
                >
                  {t.label}
                </button>
              ))}
            </div>

            <div style={{ display: "flex", alignItems: "center", gap: 8, flexWrap: "wrap" }}>
              <div className="segmented" role="group" aria-label="Map layer mode">
                {(
                  [
                    ["hybrid", "Hybrid"],
                    ["grid", "Grid"],
                    ["markers", "Markers"],
                  ] as const
                ).map(([id, label]) => (
                  <button
                    key={id}
                    type="button"
                    className={layerMode === id ? "active" : ""}
                    onClick={() => setLayerMode(id)}
                  >
                    {label}
                  </button>
                ))}
              </div>

              <select
                className="select"
                aria-label="Grid resolution"
                value={cellDeg}
                onChange={(e) => setCellDeg(Number(e.target.value))}
              >
                <option value={0.5}>Cell: 0.5°</option>
                <option value={1}>Cell: 1.0°</option>
                <option value={2}>Cell: 2.0°</option>
                <option value={5}>Cell: 5.0°</option>
              </select>

              <select
                className="select"
                aria-label="Grid intensity metric"
                value={colorBy}
                onChange={(e) => setColorBy(e.target.value as ScaleMetric)}
              >
                <option value="events">Scale: Events</option>
                <option value="loss_usd">Scale: Economic loss</option>
                <option value="fatalities">Scale: Fatalities</option>
              </select>

              <select
                className="select"
                aria-label="Marker cap"
                value={pointLimit}
                onChange={(e) => setPointLimit(Number(e.target.value))}
              >
                <option value={300}>Pins: 300</option>
                <option value={600}>Pins: 600</option>
                <option value={1200}>Pins: 1,200</option>
              </select>
            </div>
          </div>

          <div className="geo-map-frame">
            <div ref={mapElRef} className="map-container" />

            <div className="geo-legend-overlay">
              <div style={{ display: "flex", alignItems: "center", gap: 6, fontWeight: 500 }}>
                <Layers size={12} strokeWidth={1.5} />
                <span>Hazard palette ({cellDeg.toFixed(1)}° grid &amp; stratified pins)</span>
              </div>
              <div style={{ display: "flex", gap: 10, flexWrap: "wrap" }}>
                {Object.entries(HAZARD_META).map(([k, v]) => (
                  <span key={k} style={{ display: "inline-flex", alignItems: "center", gap: 5 }}>
                    <span className="chip-dot" style={{ background: v.color }} />
                    <span>{v.label}</span>
                  </span>
                ))}
              </div>
            </div>
          </div>
        </div>

        {/* Spatial Hotspot & Top Events Inspector */}
        <aside className="card geo-inspector" aria-label="Spatial hotspot inspector">
          <div className="card-header">
            <div>
              <h2 className="card-title">Spatial inspector</h2>
              <div className="card-sub">
                {inspectorTab === "hotspots" ? "Click a cell to locate on map" : "Click an event to inspect telemetry"}
              </div>
            </div>
            <div className="segmented">
              <button
                type="button"
                className={inspectorTab === "hotspots" ? "active" : ""}
                onClick={() => setInspectorTab("hotspots")}
              >
                Hotspots
              </button>
              <button
                type="button"
                className={inspectorTab === "events" ? "active" : ""}
                onClick={() => setInspectorTab("events")}
              >
                Top pins
              </button>
            </div>
          </div>

          {selectedCell && (
            <div style={{ padding: "12px 12px 0" }}>
              <div className="kv-box" style={{ borderColor: "var(--accent)" }}>
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 6 }}>
                  <span style={{ fontWeight: 600, fontSize: 12 }}>
                    Selected cell · {selectedCell.lat.toFixed(1)}°, {selectedCell.lon.toFixed(1)}°
                  </span>
                  <button
                    type="button"
                    className="btn"
                    style={{ height: 24, padding: "0 8px", fontSize: 11 }}
                    onClick={() => setSelectedCell(null)}
                  >
                    Clear
                  </button>
                </div>
                <div className="mono" style={{ fontSize: 12, color: "var(--text-secondary)" }}>
                  {hazardLabel(selectedCell.top_hazard)} · {formatNumber(selectedCell.events)} events ·{" "}
                  {formatUsd(selectedCell.loss_usd)} · {formatNumber(selectedCell.fatalities)} dead
                </div>
              </div>
            </div>
          )}

          <div className="geo-inspector-list">
            {inspectorTab === "hotspots" ? (
              sortedHotspots.length ? (
                sortedHotspots.map((c, idx) => {
                  const pct = Math.max(3, (c[colorBy] / maxMetricVal) * 100);
                  const hMeta = HAZARD_META[c.top_hazard];
                  const isSelected =
                    selectedCell?.lat === c.lat && selectedCell?.lon === c.lon;
                  return (
                    <button
                      key={`${c.lat}_${c.lon}`}
                      type="button"
                      className={`hotspot-item ${isSelected ? "selected" : ""}`}
                      onClick={() => flyToCell(c)}
                    >
                      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 8 }}>
                        <span style={{ display: "inline-flex", alignItems: "center", gap: 6, fontWeight: 500, fontSize: 12 }}>
                          <span className="mono" style={{ color: "var(--text-muted)", fontSize: 11 }}>
                            #{idx + 1}
                          </span>
                          <span className="chip-dot" style={{ background: hMeta?.color }} />
                          <span>{hazardLabel(c.top_hazard)}</span>
                        </span>
                        <span className="mono" style={{ fontSize: 12, fontWeight: 600 }}>
                          {formatMetric(c)}
                        </span>
                      </div>
                      <div className="rank-track">
                        <div className="rank-fill" style={{ width: `${pct}%`, background: hMeta?.color ?? "var(--accent)" }} />
                      </div>
                      <div className="mono" style={{ display: "flex", justifyContent: "space-between", fontSize: 11, color: "var(--text-muted)" }}>
                        <span>
                          <Crosshair size={11} style={{ verticalAlign: -1, marginRight: 4 }} />
                          {c.lat.toFixed(1)}°, {c.lon.toFixed(1)}°
                        </span>
                        <span>Max: {c.max_tier}</span>
                      </div>
                    </button>
                  );
                })
              ) : (
                <div style={{ padding: 16, color: "var(--text-muted)", fontSize: 13 }}>
                  No grid cells match current filters
                </div>
              )
            ) : points.length ? (
              points.slice(0, 20).map((pt) => {
                const hMeta = HAZARD_META[pt.hazard];
                const sMeta = SEVERITY_META[pt.severity_tier];
                return (
                  <button
                    key={pt.event_id}
                    type="button"
                    className="hotspot-item"
                    onClick={() => flyToPoint(pt)}
                  >
                    <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 8 }}>
                      <span style={{ fontWeight: 500, fontSize: 12, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>
                        {pt.event_name || hazardLabel(pt.hazard)}
                      </span>
                      <span
                        className="badge"
                        style={{ color: sMeta?.color, background: sMeta?.bg, borderColor: sMeta?.border }}
                      >
                        {sMeta?.label ?? pt.severity_tier}
                      </span>
                    </div>
                    <div className="mono" style={{ display: "flex", justifyContent: "space-between", fontSize: 11, color: "var(--text-muted)" }}>
                      <span>
                        <MapPin size={11} style={{ verticalAlign: -1, marginRight: 4, color: hMeta?.color }} />
                        {pt.date}
                      </span>
                      <span>
                        {formatNumber(pt.fatalities_total)} dead · {formatUsd(pt.loss_usd)}
                      </span>
                    </div>
                  </button>
                );
              })
            ) : (
              <div style={{ padding: 16, color: "var(--text-muted)", fontSize: 13 }}>
                No mapped events match current filters
              </div>
            )}
          </div>
        </aside>
      </div>
    </div>
  );
}
