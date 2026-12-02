import { useEffect, useState } from "react";
import { ArrowDown, ArrowUp, ChevronLeft, ChevronRight, Download } from "lucide-react";
import { api } from "../api/client";
import type { EventsListResponse, GlobalFilters } from "../types/api";
import {
  HAZARD_META,
  SEVERITY_META,
  formatDateShort,
  formatNumber,
  formatUsd,
  hazardLabel,
} from "../utils/format";

interface EventsViewProps {
  filters: GlobalFilters;
  onSelectEvent: (id: string) => void;
}

const COLUMNS: { key: string; label: string; numeric?: boolean; sortable?: boolean }[] = [
  { key: "start_time_utc", label: "Date (UTC)", sortable: true },
  { key: "disaster_type", label: "Hazard", sortable: true },
  { key: "event_name", label: "Event / Subtype", sortable: false },
  { key: "country_name", label: "Location", sortable: true },
  { key: "severity_tier", label: "Severity", sortable: true },
  { key: "fatalities_total", label: "Fatalities", numeric: true, sortable: true },
  { key: "injuries_total", label: "Injuries", numeric: true, sortable: true },
  { key: "total_economic_loss_usd", label: "Economic loss", numeric: true, sortable: true },
];

export function EventsView({ filters, onSelectEvent }: EventsViewProps) {
  const [data, setData] = useState<EventsListResponse | null>(null);
  const [sort, setSort] = useState("start_time_utc");
  const [order, setOrder] = useState<"asc" | "desc">("desc");
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(50);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    setPage(1);
  }, [filters]);

  useEffect(() => {
    const ac = new AbortController();
    setLoading(true);
    setError(null);
    api
      .events(filters, { sort, order, page, pageSize }, ac.signal)
      .then((res) => setData(res))
      .catch((err) => {
        if (!ac.signal.aborted) setError(err instanceof Error ? err.message : String(err));
      })
      .finally(() => {
        if (!ac.signal.aborted) setLoading(false);
      });
    return () => ac.abort();
  }, [filters, sort, order, page, pageSize]);

  const toggleSort = (col: string) => {
    if (sort === col) {
      setOrder((o) => (o === "desc" ? "asc" : "desc"));
    } else {
      setSort(col);
      setOrder("desc");
    }
    setPage(1);
  };

  const totalPages = data ? Math.max(1, Math.ceil(data.total / data.page_size)) : 1;

  return (
    <div className="content">
      {error && <div className="alert-banner danger">{error}</div>}

      <div className="card">
        <div className="card-header">
          <div>
            <h2 id="events-ledger-title" className="card-title">
              Event ledger
            </h2>
            <div className="card-sub">
              {data
                ? `${formatNumber(data.total)} matching records · select any row to inspect telemetry`
                : "Querying lakehouse"}
            </div>
          </div>

          <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
            <select
              className="select"
              aria-label="Rows per page"
              value={pageSize}
              onChange={(e) => {
                setPageSize(Number(e.target.value));
                setPage(1);
              }}
            >
              <option value={25}>25 / page</option>
              <option value={50}>50 / page</option>
              <option value={100}>100 / page</option>
            </select>
            <a className="btn btn-primary" href={api.eventsCsvUrl(filters)}>
              <Download size={14} strokeWidth={1.5} />
              <span>Export CSV</span>
            </a>
          </div>
        </div>

        <div className="table-wrap" tabIndex={0} role="region" aria-labelledby="events-ledger-title">
          <table className="data-table">
            <caption className="sr-only">Filtered natural disaster events</caption>
            <thead>
              <tr>
                {COLUMNS.map((c) => {
                  const isActive = sort === c.key;
                  const ariaSort = isActive ? (order === "asc" ? "ascending" : "descending") : undefined;
                  return (
                    <th
                      key={c.key}
                      scope="col"
                      aria-sort={ariaSort}
                      className={`${c.sortable ? "has-sort-btn" : ""} ${c.numeric ? "num-col" : ""}`}
                    >
                      {c.sortable ? (
                        <button
                          type="button"
                          className={`sort-btn ${c.numeric ? "num" : ""}`}
                          aria-description="Sortable"
                          onClick={() => toggleSort(c.key)}
                        >
                          <span>{c.label}</span>
                          {isActive &&
                            (order === "desc" ? (
                              <ArrowDown size={12} strokeWidth={1.5} aria-hidden="true" />
                            ) : (
                              <ArrowUp size={12} strokeWidth={1.5} aria-hidden="true" />
                            ))}
                        </button>
                      ) : (
                        c.label
                      )}
                    </th>
                  );
                })}
              </tr>
            </thead>
            <tbody>
              {loading && !data ? (
                <tr>
                  <td colSpan={8} style={{ padding: 24, textAlign: "center", color: "var(--text-muted)" }}>
                    Querying DuckDB
                  </td>
                </tr>
              ) : data?.rows.length ? (
                data.rows.map((r) => {
                  const hMeta = HAZARD_META[r.disaster_type];
                  const sMeta = SEVERITY_META[r.severity_tier];
                  return (
                    <tr key={r.event_id} className="clickable" onClick={() => onSelectEvent(r.event_id)}>
                      <td className="mono" style={{ whiteSpace: "nowrap" }}>
                        {formatDateShort(r.start_time_utc)}
                      </td>
                      <td>
                        <span
                          className="badge"
                          style={{ color: hMeta?.color, background: hMeta?.bg, borderColor: hMeta?.color }}
                        >
                          {hazardLabel(r.disaster_type)}
                        </span>
                      </td>
                      <td style={{ maxWidth: 320 }}>
                        <div style={{ fontWeight: 500 }}>
                          {r.event_name || r.disaster_subtype || r.event_id}
                        </div>
                        <div className="mono" style={{ fontSize: 11, color: "var(--text-muted)" }}>
                          {r.event_id}
                          {r.disaster_subtype && r.event_name ? ` · ${r.disaster_subtype}` : ""}
                        </div>
                      </td>
                      <td>
                        {[r.state_province, r.country_name].filter(Boolean).join(", ") ||
                          r.location_desc ||
                          "Marine / Offshore"}
                      </td>
                      <td>
                        <span
                          className="badge"
                          style={{ color: sMeta?.color, background: sMeta?.bg, borderColor: sMeta?.border }}
                        >
                          {sMeta?.label ?? r.severity_tier}
                        </span>
                      </td>
                      <td className="num-col">{formatNumber(r.fatalities_total)}</td>
                      <td className="num-col">{formatNumber(r.injuries_total)}</td>
                      <td className="num-col">{formatUsd(r.total_economic_loss_usd)}</td>
                    </tr>
                  );
                })
              ) : (
                <tr>
                  <td colSpan={8} style={{ padding: 28, textAlign: "center", color: "var(--text-muted)" }}>
                    No events match the active filters — clear one or more filters above to restore results
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>

        <div
          style={{
            padding: "12px 16px",
            borderTop: "1px solid var(--border-subtle)",
            display: "flex",
            alignItems: "center",
            justifyContent: "space-between",
          }}
        >
          <div className="mono" style={{ fontSize: 12, color: "var(--text-secondary)" }}>
            Page {page} of {formatNumber(totalPages)}
          </div>
          <div style={{ display: "flex", gap: 8 }}>
            <button type="button" className="btn" disabled={page <= 1} onClick={() => setPage((p) => Math.max(1, p - 1))}>
              <ChevronLeft size={14} strokeWidth={1.5} />
              <span>Previous</span>
            </button>
            <button
              type="button"
              className="btn"
              disabled={page >= totalPages}
              onClick={() => setPage((p) => Math.min(totalPages, p + 1))}
            >
              <span>Next</span>
              <ChevronRight size={14} strokeWidth={1.5} />
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
