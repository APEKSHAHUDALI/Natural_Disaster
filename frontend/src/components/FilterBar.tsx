import { useEffect, useState } from "react";
import { RotateCcw, Search, X } from "lucide-react";
import type { GlobalFilters, HazardType, MetaResponse, SeverityTier } from "../types/api";
import { HAZARD_META, SEVERITY_META, formatCompact } from "../utils/format";

interface FilterBarProps {
  filters: GlobalFilters;
  meta: MetaResponse | null;
  onChange: (next: GlobalFilters) => void;
  onReset: () => void;
}

const HAZARD_ORDER: HazardType[] = [
  "SEVERE_STORM",
  "HAIL",
  "FLOOD",
  "EARTHQUAKE",
  "TORNADO",
  "WILDFIRE",
  "LANDSLIDE",
];

const TIER_ORDER: SeverityTier[] = ["MINOR", "MODERATE", "SEVERE", "CATASTROPHIC"];

export function FilterBar({ filters, meta, onChange, onReset }: FilterBarProps) {
  const [searchText, setSearchText] = useState(filters.q);

  useEffect(() => {
    if (filters.q === "" && searchText !== "") {
      setSearchText("");
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [filters.q]);

  useEffect(() => {
    if (searchText === filters.q) return;
    const timer = window.setTimeout(() => {
      onChange({ ...filters, q: searchText });
    }, 220);
    return () => window.clearTimeout(timer);
  }, [searchText, filters, onChange]);

  const apply = (patch: Partial<GlobalFilters>) => {
    onChange({ ...filters, q: searchText, ...patch });
  };

  const years: number[] = [];
  if (meta) {
    for (let y = meta.year_min; y <= meta.year_max; y++) years.push(y);
  }

  const toggleHazard = (h: HazardType) => {
    const exists = filters.hazards.includes(h);
    const hazards = exists ? filters.hazards.filter((x) => x !== h) : [...filters.hazards, h];
    apply({ hazards });
  };

  const toggleTier = (t: SeverityTier) => {
    const exists = filters.severity.includes(t);
    const severity = exists ? filters.severity.filter((x) => x !== t) : [...filters.severity, t];
    apply({ severity });
  };

  const showUsState =
    filters.countries.length === 0 || filters.countries.includes("USA");

  const activeCount =
    filters.hazards.length +
    filters.severity.length +
    (filters.yearFrom !== null ? 1 : 0) +
    (filters.yearTo !== null ? 1 : 0) +
    filters.countries.length +
    (showUsState ? filters.states.length : 0) +
    (!filters.includeMarine ? 1 : 0) +
    (searchText.trim() ? 1 : 0);

  return (
    <section className="filter-bar" aria-label="Global event filters">
      <div className="filter-row">
        <div className="filter-group" role="group" aria-label="Hazard type filter">
          <span className="filter-group-label">Hazards</span>
          <button
            type="button"
            className={`chip ${filters.hazards.length === 0 ? "active" : ""}`}
            aria-pressed={filters.hazards.length === 0}
            onClick={() => apply({ hazards: [] })}
          >
            All
          </button>
          {HAZARD_ORDER.map((h) => {
            const m = HAZARD_META[h];
            const active = filters.hazards.includes(h);
            const count = meta?.hazards.find((x) => x.id === h)?.events;
            return (
              <button
                key={h}
                type="button"
                className={`chip ${active ? "active" : ""}`}
                aria-pressed={active}
                onClick={() => toggleHazard(h)}
                style={active ? { background: m.color, borderColor: m.color, color: "#0B0B0C" } : undefined}
              >
                <span className="chip-dot" style={{ background: active ? "#0B0B0C" : m.color }} />
                <span>{m.label}</span>
                {count !== undefined && (
                  <span className="mono" style={{ fontSize: 11, opacity: 0.72 }}>
                    {formatCompact(count)}
                  </span>
                )}
              </button>
            );
          })}
        </div>
      </div>

      <div className="filter-row">
        <div className="filter-group" role="group" aria-label="Severity filter">
          <span className="filter-group-label">Severity</span>
          <button
            type="button"
            className={`chip ${filters.severity.length === 0 ? "active" : ""}`}
            aria-pressed={filters.severity.length === 0}
            onClick={() => apply({ severity: [] })}
          >
            All
          </button>
          {TIER_ORDER.map((t) => {
            const m = SEVERITY_META[t];
            const active = filters.severity.includes(t);
            return (
              <button
                key={t}
                type="button"
                className={`chip ${active ? "active" : ""}`}
                aria-pressed={active}
                onClick={() => toggleTier(t)}
                style={
                  active
                    ? { background: m.color, borderColor: m.color, color: "#0B0B0C" }
                    : undefined
                }
              >
                <span>{m.label}</span>
              </button>
            );
          })}
        </div>
      </div>

      <div className="filter-controls-row">
        <div className="search-box">
          <Search
            size={14}
            strokeWidth={1.5}
            style={{ position: "absolute", left: 10, color: "var(--text-muted)", pointerEvents: "none" }}
          />
          <input
            className="input"
            type="search"
            aria-label="Filter by event, place, or ID"
            placeholder="Filter by event, place, or ID"
            style={searchText.trim() ? { borderColor: "var(--accent)" } : undefined}
            value={searchText}
            onChange={(e) => setSearchText(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter") onChange({ ...filters, q: searchText });
            }}
          />
          {searchText && (
            <button
              type="button"
              className="search-clear"
              aria-label="Clear search"
              onClick={() => {
                setSearchText("");
                onChange({ ...filters, q: "" });
              }}
            >
              <X size={12} strokeWidth={1.5} />
            </button>
          )}
        </div>

        <div className="year-range-group" role="group" aria-label="Year range">
          <select
            className="select mono"
            aria-label="Start year"
            value={filters.yearFrom ?? ""}
            onChange={(e) => {
              const nextFrom = e.target.value ? Number(e.target.value) : null;
              const nextTo =
                nextFrom !== null && filters.yearTo !== null && nextFrom > filters.yearTo
                  ? nextFrom
                  : filters.yearTo;
              apply({ yearFrom: nextFrom, yearTo: nextTo });
            }}
          >
            <option value="">From: {meta?.year_min ?? "2018"}</option>
            {years.map((y) => (
              <option key={y} value={y}>
                {y}
              </option>
            ))}
          </select>
          <span className="year-range-sep">–</span>
          <select
            className="select mono"
            aria-label="End year"
            value={filters.yearTo ?? ""}
            onChange={(e) => {
              const nextTo = e.target.value ? Number(e.target.value) : null;
              const nextFrom =
                nextTo !== null && filters.yearFrom !== null && nextTo < filters.yearFrom
                  ? nextTo
                  : filters.yearFrom;
              apply({ yearFrom: nextFrom, yearTo: nextTo });
            }}
          >
            <option value="">To: {meta?.year_max ?? "2024"}</option>
            {years.map((y) => (
              <option key={y} value={y}>
                {y}
              </option>
            ))}
          </select>
        </div>

        <select
          className="select"
          aria-label="Country filter"
          style={{ maxWidth: 200 }}
          value={filters.countries[0] ?? ""}
          onChange={(e) => {
            const iso = e.target.value;
            const nextCountries = iso ? [iso] : [];
            const keepStates = !iso || iso === "USA";
            apply({
              countries: nextCountries,
              states: keepStates ? filters.states : [],
            });
          }}
        >
          <option value="">Country: All ({meta?.countries.length ?? "—"})</option>
          {meta?.countries.map((c) => (
            <option key={c.iso3} value={c.iso3}>
              {c.name} ({formatCompact(c.events)})
            </option>
          ))}
        </select>

        {showUsState && (
          <select
            className="select"
            aria-label="US state filter"
            style={{ maxWidth: 184 }}
            value={filters.states[0] ?? ""}
            onChange={(e) =>
              apply({ states: e.target.value ? [e.target.value] : [] })
            }
          >
            <option value="">US State: All</option>
            {meta?.states.map((s) => (
              <option key={s.name} value={s.name}>
                {s.name} ({formatCompact(s.events)})
              </option>
            ))}
          </select>
        )}

        <label className="switch-label">
          <input
            type="checkbox"
            checked={filters.includeMarine}
            onChange={(e) => apply({ includeMarine: e.target.checked })}
            {...({ switch: "" } as Record<string, string>)}
          />
          <span>Include marine</span>
        </label>

        {activeCount > 0 && (
          <button
            type="button"
            className="btn"
            onClick={() => {
              setSearchText("");
              onReset();
            }}
          >
            <RotateCcw size={13} strokeWidth={1.5} />
            <span>Clear ({activeCount})</span>
          </button>
        )}
      </div>
    </section>
  );
}
