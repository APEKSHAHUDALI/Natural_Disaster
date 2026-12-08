import { useEffect, useState } from "react";
import { api } from "./api/client";
import { EventDrawer } from "./components/EventDrawer";
import { FilterBar } from "./components/FilterBar";
import { Sidebar, type ViewId } from "./components/Sidebar";
import type { GlobalFilters, HealthResponse, MetaResponse } from "./types/api";
import { EventsView } from "./views/EventsView";
import { GeoView } from "./views/GeoView";
import { LakehouseView } from "./views/LakehouseView";
import { NlqView } from "./views/NlqView";
import { OverviewView } from "./views/OverviewView";
import { ProfilesView } from "./views/ProfilesView";

const DEFAULT_FILTERS: GlobalFilters = {
  hazards: [],
  severity: [],
  yearFrom: null,
  yearTo: null,
  countries: [],
  states: [],
  minFatalities: null,
  minLossUsd: null,
  includeMarine: true,
  q: "",
};

const VIEW_HEADERS: Record<ViewId, { title: string; subtitle: string }> = {
  overview: {
    title: "Global Hazard Overview",
    subtitle: "Multi-hazard KPIs, temporal trends, seasonality & severity classification",
  },
  geo: {
    title: "Geospatial Telemetry",
    subtitle: "Interactive spatial grid & top-severity event distribution",
  },
  events: {
    title: "Events Explorer",
    subtitle: "Paginated event ledger with CSV export and spatio-temporal drilldown",
  },
  profiles: {
    title: "Hazard Profiles",
    subtitle: "USGS seismic, NOAA severe weather & NIFC/ERA5 wildfire risk & cascade telemetry",
  },
  nlq: {
    title: "NLQ & SQL Console",
    subtitle: "Natural-language question answering & AST-guarded DuckDB SQL",
  },
  lakehouse: {
    title: "Lakehouse & Quality",
    subtitle: "Automated integrity checks, multi-engine benchmark & Parquet schema",
  },
};

export function App() {
  const [view, setView] = useState<ViewId>("overview");
  const [theme, setTheme] = useState<"dark" | "light">("dark");
  const [filters, setFilters] = useState<GlobalFilters>(DEFAULT_FILTERS);
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [meta, setMeta] = useState<MetaResponse | null>(null);
  const [selectedEventId, setSelectedEventId] = useState<string | null>(null);

  useEffect(() => {
    document.documentElement.dataset.theme = theme;
  }, [theme]);

  useEffect(() => {
    const ac = new AbortController();
    Promise.all([api.health(ac.signal), api.meta(ac.signal)])
      .then(([h, m]) => {
        setHealth(h);
        setMeta(m);
      })
      .catch(() => {});
    return () => ac.abort();
  }, []);

  const showFilters = view === "overview" || view === "geo" || view === "events" || view === "profiles";
  const hdr = VIEW_HEADERS[view];

  return (
    <div className="app-shell">
      <Sidebar
        active={view}
        onChange={setView}
        health={health}
        theme={theme}
        onToggleTheme={() => setTheme((t) => (t === "dark" ? "light" : "dark"))}
      />

      <div className="main-col">
        <header className="topbar">
          <div className="topbar-title-group">
            <h1 className="topbar-title">{hdr.title}</h1>
            <span className="topbar-subtitle">{hdr.subtitle}</span>
          </div>
          <div className="topbar-actions">
            {meta && (
              <span className="mono" style={{ fontSize: 11, color: "var(--text-muted)" }}>
                {meta.year_min}–{meta.year_max} · USGS · NOAA · NIFC · GDACS · NASA
              </span>
            )}
          </div>
        </header>

        {showFilters && (
          <FilterBar
            filters={filters}
            meta={meta}
            onChange={setFilters}
            onReset={() => setFilters(DEFAULT_FILTERS)}
          />
        )}

        {view === "overview" && (
          <OverviewView
            filters={filters}
            theme={theme}
            onChangeFilters={setFilters}
            onResetFilters={() => setFilters(DEFAULT_FILTERS)}
          />
        )}
        {view === "geo" && (
          <GeoView filters={filters} theme={theme} onSelectEvent={setSelectedEventId} />
        )}
        {view === "events" && (
          <EventsView filters={filters} onSelectEvent={setSelectedEventId} />
        )}
        {view === "profiles" && (
          <ProfilesView filters={filters} theme={theme} onSelectEvent={setSelectedEventId} />
        )}
        {view === "nlq" && (
          <NlqView health={health} theme={theme} onSelectEvent={setSelectedEventId} />
        )}
        {view === "lakehouse" && <LakehouseView />}
      </div>

      <EventDrawer
        eventId={selectedEventId}
        onClose={() => setSelectedEventId(null)}
        onSelectEvent={setSelectedEventId}
      />
    </div>
  );
}
