import { useEffect, useRef, useState } from "react";
import { MapPin, X } from "lucide-react";
import { api } from "../api/client";
import type { EventDetailResponse, HazardType, SeverityTier } from "../types/api";
import {
  HAZARD_META,
  SEVERITY_META,
  formatDateTimeUtc,
  formatNumber,
  formatUsd,
  hazardLabel,
} from "../utils/format";

interface EventDrawerProps {
  eventId: string | null;
  onClose: () => void;
  onSelectEvent: (id: string) => void;
}

export function EventDrawer({ eventId, onClose, onSelectEvent }: EventDrawerProps) {
  const dialogRef = useRef<HTMLDialogElement | null>(null);
  const [data, setData] = useState<EventDetailResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const dialog = dialogRef.current;
    if (!dialog) return;

    if (eventId) {
      if (!dialog.open) dialog.showModal();
    } else if (dialog.open) {
      dialog.close();
    }
  }, [eventId]);

  // Progressive enhancement fallback for browsers lacking <dialog closedby="any">
  useEffect(() => {
    const dialog = dialogRef.current;
    if (!dialog || "closedBy" in HTMLDialogElement.prototype) return;

    const outside = (e: PointerEvent) => {
      const r = dialog.getBoundingClientRect();
      return e.clientX < r.left || e.clientX > r.right || e.clientY < r.top || e.clientY > r.bottom;
    };

    let pressedOutside = false;
    const onDown = (e: PointerEvent) => {
      pressedOutside = outside(e);
    };
    const onUp = (e: PointerEvent) => {
      if (pressedOutside && outside(e)) dialog.close();
    };

    dialog.addEventListener("pointerdown", onDown);
    dialog.addEventListener("pointerup", onUp);
    return () => {
      dialog.removeEventListener("pointerdown", onDown);
      dialog.removeEventListener("pointerup", onUp);
    };
  }, []);

  useEffect(() => {
    if (!eventId) {
      setData(null);
      return;
    }
    const ac = new AbortController();
    setLoading(true);
    setError(null);
    api
      .eventDetail(eventId, ac.signal)
      .then((res) => setData(res))
      .catch((err) => {
        if (!ac.signal.aborted) setError(err instanceof Error ? err.message : String(err));
      })
      .finally(() => {
        if (!ac.signal.aborted) setLoading(false);
      });
    return () => ac.abort();
  }, [eventId]);

  const ev = data?.event;
  const hazard = (ev?.disaster_type as HazardType | undefined) ?? "EARTHQUAKE";
  const tier = (ev?.severity_tier as SeverityTier | undefined) ?? "MINOR";
  const hMeta = HAZARD_META[hazard];
  const sMeta = SEVERITY_META[tier];

  return (
    <dialog
      ref={dialogRef}
      className="drawer-dialog"
      aria-labelledby="drawer-event-title"
      onClose={() => {
        if (dialogRef.current) dialogRef.current.returnValue = "";
        onClose();
      }}
      {...({ closedby: "any" } as Record<string, string>)}
    >
      <div className="drawer-header">
        <div style={{ minWidth: 0 }}>
          <div style={{ display: "flex", alignItems: "center", gap: 8, marginBottom: 6, flexWrap: "wrap" }}>
            <span className="mono" style={{ fontSize: 12, color: "var(--text-muted)" }}>
              {eventId ?? ""}
            </span>
            {ev && (
              <>
                <span
                  className="badge"
                  style={{ color: hMeta?.color, background: hMeta?.bg, borderColor: hMeta?.color }}
                >
                  {hazardLabel(hazard)}
                </span>
                <span
                  className="badge"
                  style={{ color: sMeta?.color, background: sMeta?.bg, borderColor: sMeta?.border }}
                >
                  {sMeta?.label ?? tier}
                </span>
              </>
            )}
          </div>
          <h1 id="drawer-event-title" style={{ margin: 0, fontSize: 16, fontWeight: 600, letterSpacing: "-0.015em" }}>
            {(ev?.event_name as string) || (ev?.disaster_subtype as string) || "Event telemetry"}
          </h1>
        </div>
        <button
          type="button"
          className="btn btn-icon"
          onClick={() => dialogRef.current?.close()}
          aria-label="Close event telemetry"
        >
          <X size={16} strokeWidth={1.5} />
        </button>
      </div>

      <div className="drawer-body">
        {loading && <div className="skeleton" style={{ height: 180 }} />}
        {error && <div className="alert-banner danger">{error}</div>}

        {ev && !loading && (
          <>
            <div className="kv-grid">
              <div className="kv-box">
                <div className="kv-k">Start (UTC)</div>
                <div className="kv-v mono">{formatDateTimeUtc(ev.start_time_utc as string)}</div>
              </div>
              <div className="kv-box">
                <div className="kv-k">Location</div>
                <div className="kv-v">
                  {[ev.state_province, ev.country_name].filter(Boolean).join(", ") ||
                    (ev.location_desc as string) ||
                    "Marine / Offshore"}
                </div>
              </div>
              <div className="kv-box">
                <div className="kv-k">Coordinates</div>
                <div className="kv-v mono">
                  {Number(ev.latitude).toFixed(4)}, {Number(ev.longitude).toFixed(4)}
                </div>
              </div>
              <div className="kv-box">
                <div className="kv-k">Duration</div>
                <div className="kv-v mono">
                  {ev.duration_hours !== null && ev.duration_hours !== undefined
                    ? `${Number(ev.duration_hours).toFixed(1)} hrs`
                    : "Instantaneous"}
                </div>
              </div>
              <div className="kv-box">
                <div className="kv-k">Total economic loss</div>
                <div className="kv-v mono">{formatUsd(Number(ev.total_economic_loss_usd || 0), false)}</div>
              </div>
              <div className="kv-box">
                <div className="kv-k">Casualties</div>
                <div className="kv-v mono">
                  {formatNumber(Number(ev.fatalities_total || 0))} dead ·{" "}
                  {formatNumber(Number(ev.injuries_total || 0))} injured
                </div>
              </div>
            </div>

            {Boolean(ev.severity_drivers) && (
              <div className="kv-box">
                <div className="kv-k">Severity classification drivers</div>
                <div className="kv-v" style={{ fontSize: 12 }}>
                  {String(ev.severity_drivers)}
                </div>
              </div>
            )}

            {data?.earthquake && (
              <section>
                <div className="nav-section-label" style={{ paddingLeft: 0 }}>
                  USGS seismic extension
                </div>
                <div className="kv-grid">
                  {Object.entries(data.earthquake)
                    .filter(([, v]) => v !== null && v !== undefined)
                    .map(([k, v]) => (
                      <div key={k} className="kv-box">
                        <div className="kv-k">{k.replace(/_/g, " ")}</div>
                        <div className="kv-v mono">{String(v)}</div>
                      </div>
                    ))}
                </div>
              </section>
            )}

            {data?.storm && (
              <section>
                <div className="nav-section-label" style={{ paddingLeft: 0 }}>
                  NOAA storm / flood extension
                </div>
                <div className="kv-grid">
                  {Object.entries(data.storm)
                    .filter(([, v]) => v !== null && v !== undefined)
                    .map(([k, v]) => (
                      <div key={k} className="kv-box">
                        <div className="kv-k">{k.replace(/_/g, " ")}</div>
                        <div className="kv-v mono">{String(v)}</div>
                      </div>
                    ))}
                </div>
              </section>
            )}

            {data?.wildfire && (
              <section>
                <div className="nav-section-label" style={{ paddingLeft: 0 }}>
                  Wildfire telemetry &amp; fire-weather risk
                </div>
                <div className="kv-grid">
                  {Object.entries(data.wildfire)
                    .filter(([, v]) => v !== null && v !== undefined)
                    .map(([k, v]) => (
                      <div key={k} className="kv-box">
                        <div className="kv-k">{k.replace(/_/g, " ")}</div>
                        <div className="kv-v mono">{String(v)}</div>
                      </div>
                    ))}
                </div>
              </section>
            )}

            {data?.weather && (
              <section>
                <div className="nav-section-label" style={{ paddingLeft: 0 }}>
                  Open-Meteo ERA5 reanalysis
                </div>
                <div className="kv-grid">
                  {Object.entries(data.weather)
                    .filter(([, v]) => v !== null && v !== undefined)
                    .map(([k, v]) => (
                      <div key={k} className="kv-box">
                        <div className="kv-k">{k.replace(/_/g, " ")}</div>
                        <div className="kv-v mono">{String(v)}</div>
                      </div>
                    ))}
                </div>
              </section>
            )}

            <section>
              <div className="nav-section-label" style={{ paddingLeft: 0 }}>
                Spatio-temporal neighbors (within 150 km and 3 days)
              </div>
              {data?.nearby.length ? (
                <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
                  {data.nearby.map((n) => (
                    <button
                      key={n.event_id}
                      type="button"
                      className="kv-box"
                      style={{
                        textAlign: "left",
                        cursor: "pointer",
                        display: "flex",
                        alignItems: "center",
                        justifyContent: "space-between",
                        gap: 10,
                      }}
                      onClick={() => onSelectEvent(n.event_id)}
                    >
                      <div style={{ minWidth: 0 }}>
                        <div style={{ fontWeight: 500, fontSize: 13 }}>
                          {n.event_name || hazardLabel(n.disaster_type)}
                        </div>
                        <div className="mono" style={{ fontSize: 11, color: "var(--text-muted)" }}>
                          {n.event_id} · {n.start}
                        </div>
                      </div>
                      <div style={{ display: "flex", alignItems: "center", gap: 6, flexShrink: 0 }}>
                        <MapPin size={14} strokeWidth={1.5} color="var(--text-muted)" />
                        <span className="mono" style={{ fontSize: 12 }}>
                          {n.distance_km} km
                        </span>
                      </div>
                    </button>
                  ))}
                </div>
              ) : (
                <div style={{ fontSize: 12, color: "var(--text-muted)" }}>
                  No nearby events recorded within 150 km and 3 days
                </div>
              )}
            </section>
          </>
        )}
      </div>
    </dialog>
  );
}
