import {
  Activity,
  Database,
  Globe2,
  LayoutDashboard,
  MessageSquare,
  Moon,
  Sun,
  Table2,
} from "lucide-react";
import type { HealthResponse } from "../types/api";
import { formatNumber } from "../utils/format";

export type ViewId = "overview" | "geo" | "events" | "profiles" | "nlq" | "lakehouse";

interface SidebarProps {
  active: ViewId;
  onChange: (v: ViewId) => void;
  health: HealthResponse | null;
  theme: "dark" | "light";
  onToggleTheme: () => void;
}

const NAV_ITEMS: { id: ViewId; label: string; section: string; icon: typeof LayoutDashboard }[] = [
  { id: "overview", label: "Overview", section: "Telemetry", icon: LayoutDashboard },
  { id: "geo", label: "Geospatial map", section: "Telemetry", icon: Globe2 },
  { id: "events", label: "Events explorer", section: "Telemetry", icon: Table2 },
  { id: "profiles", label: "Hazard profiles", section: "Intelligence", icon: Activity },
  { id: "nlq", label: "NLQ & SQL console", section: "Intelligence", icon: MessageSquare },
  { id: "lakehouse", label: "Lakehouse & quality", section: "Platform", icon: Database },
];

export function Sidebar({ active, onChange, health, theme, onToggleTheme }: SidebarProps) {
  const sections = ["Telemetry", "Intelligence", "Platform"];

  return (
    <aside className="sidebar">
      <div className="sidebar-brand">
        <div className="brand-mark">
          <div className="brand-square">DI</div>
          <div>
            <div className="brand-title">Disaster Intel</div>
            <div className="brand-sub">v{health?.version ?? "2.0.0"} · Lakehouse</div>
          </div>
        </div>
        <button
          type="button"
          className="btn btn-icon"
          onClick={onToggleTheme}
          title={theme === "dark" ? "Switch to light theme" : "Switch to dark theme"}
          aria-label="Toggle color theme"
        >
          {theme === "dark" ? <Sun size={16} strokeWidth={1.5} /> : <Moon size={16} strokeWidth={1.5} />}
        </button>
      </div>

      <nav className="sidebar-nav" aria-label="Main navigation">
        {sections.map((sec) => (
          <div key={sec} className="nav-section">
            <div className="nav-section-label">{sec}</div>
            {NAV_ITEMS.filter((i) => i.section === sec).map((item) => {
              const Icon = item.icon;
              return (
                <button
                  key={item.id}
                  type="button"
                  className={`nav-item ${active === item.id ? "active" : ""}`}
                  aria-current={active === item.id ? "page" : undefined}
                  onClick={() => onChange(item.id)}
                >
                  <span className="nav-icon-box">
                    <Icon size={16} strokeWidth={1.5} />
                  </span>
                  <span>{item.label}</span>
                </button>
              );
            })}
          </div>
        ))}
      </nav>

      <div className="sidebar-footer">
        <div className="status-pill">
          <span className={`status-dot ${health?.status === "ok" ? "" : "offline"}`} />
          <div style={{ minWidth: 0 }}>
            <div style={{ color: "var(--text-primary)", fontWeight: 500 }}>
              {health ? `${formatNumber(health.events)} events` : "Connecting"}
            </div>
            <div>
              {health ? `DuckDB ${health.store_load_ms.toFixed(0)} ms` : "Waiting for API"}
            </div>
          </div>
        </div>
        <a
          href="/api/docs"
          target="_blank"
          rel="noreferrer"
          className="btn"
          style={{ width: "100%", justifyContent: "space-between" }}
        >
          <span>API docs</span>
          <span className="mono" style={{ fontSize: 11, color: "var(--text-muted)" }}>/api/docs</span>
        </a>
      </div>
    </aside>
  );
}
