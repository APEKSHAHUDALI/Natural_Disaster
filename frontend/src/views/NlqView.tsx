import { useMemo, useState } from "react";
import { MessageSquare, Play, Terminal } from "lucide-react";
import { EChart } from "../components/EChart";
import { api } from "../api/client";
import type { AskResponse, ChartHint, HealthResponse, SqlResponse } from "../types/api";
import { formatCompact, formatNumber } from "../utils/format";

interface NlqViewProps {
  health: HealthResponse | null;
  theme: "dark" | "light";
  onSelectEvent: (id: string) => void;
}

const STARTER_SQL = [
  {
    label: "Top 10 costliest events",
    sql: "SELECT event_id, disaster_type, event_name, state_province, year, total_economic_loss_usd FROM disasters ORDER BY total_economic_loss_usd DESC LIMIT 10",
  },
  {
    label: "Earthquakes M7.0+",
    sql: "SELECT event_id, country_name, magnitude, focal_depth_km, tsunami_flag, start_time_utc FROM earthquakes WHERE magnitude >= 7.0 ORDER BY magnitude DESC LIMIT 25",
  },
  {
    label: "Tornadoes by EF scale",
    sql: "SELECT tornado_f_scale, COUNT(*) AS events, SUM(fatalities_total) AS fatalities, SUM(total_economic_loss_usd) AS loss_usd FROM storms WHERE tornado_f_scale IS NOT NULL GROUP BY 1 ORDER BY 1",
  },
];

const SERIES_COLORS = ["#276EF1", "#FFC043", "#00C2B8", "#FF4D37", "#B85DF5", "#FF7D3B"];

function formatCellValue(val: unknown, colName: string): string {
  if (val === null || val === undefined) return "—";
  if (typeof val !== "number") return String(val);
  const lc = colName.toLowerCase();
  if (lc === "year" || lc === "month" || lc.endsWith("_year")) {
    return String(val);
  }
  if (Number.isInteger(val)) {
    return formatNumber(val);
  }
  return val.toLocaleString("en-US", { maximumFractionDigits: 3 });
}

function buildChartOption(hint: ChartHint | null, columns: string[], rows: unknown[][], theme: "dark" | "light") {
  if (!hint || !rows.length || (hint.type !== "bar" && hint.type !== "line")) return null;
  const xIdx = hint.x ? columns.indexOf(hint.x) : 0;
  const yCols = (hint.y ?? []).filter((c) => columns.includes(c));
  if (xIdx < 0 || !yCols.length) return null;

  const gridColor = theme === "dark" ? "rgba(237,237,237,0.07)" : "rgba(23,23,23,0.07)";

  if (hint.series && columns.includes(hint.series)) {
    const sIdx = columns.indexOf(hint.series);
    const yIdx = columns.indexOf(yCols[0]);
    const xCats = Array.from(new Set(rows.map((r) => String(r[xIdx] ?? ""))));
    const sNames = Array.from(new Set(rows.map((r) => String(r[sIdx] ?? ""))));
    const lookup = new Map<string, number>();
    for (const r of rows) {
      lookup.set(`${r[sIdx]}__${r[xIdx]}`, Number(r[yIdx] ?? 0));
    }
    return {
      tooltip: { trigger: "axis" },
      legend: { top: 0, textStyle: { fontSize: 11 } },
      grid: { left: 56, right: 20, top: 36, bottom: 30 },
      xAxis: { type: "category", data: xCats, axisLabel: { fontSize: 11 } },
      yAxis: {
        type: "value",
        axisLabel: { fontSize: 11, formatter: (v: number) => formatCompact(v) },
        splitLine: { lineStyle: { color: gridColor } },
      },
      series: sNames.map((name, i) => ({
        name: name.replace(/_/g, " "),
        type: hint.type,
        smooth: hint.type === "line" ? 0.25 : undefined,
        itemStyle: { color: SERIES_COLORS[i % SERIES_COLORS.length], borderRadius: [3, 3, 0, 0] },
        data: xCats.map((x) => lookup.get(`${name}__${x}`) ?? 0),
      })),
    };
  }

  const cats = rows.map((r) => String(r[xIdx] ?? ""));

  if (hint.horizontal) {
    const yIdx = columns.indexOf(yCols[0]);
    const vals = rows.map((r) => Number(r[yIdx] ?? 0));
    return {
      tooltip: { trigger: "axis" },
      grid: { left: 130, right: 24, top: 16, bottom: 26 },
      xAxis: {
        type: "value",
        axisLabel: { fontSize: 11, formatter: (v: number) => formatCompact(v) },
        splitLine: { lineStyle: { color: gridColor } },
      },
      yAxis: { type: "category", data: [...cats].reverse(), axisLabel: { fontSize: 11 } },
      series: [{ type: "bar", data: [...vals].reverse(), itemStyle: { color: SERIES_COLORS[0], borderRadius: [0, 3, 3, 0] } }],
    };
  }

  return {
    tooltip: { trigger: "axis" },
    legend: yCols.length > 1 ? { top: 0, textStyle: { fontSize: 11 } } : undefined,
    grid: { left: 56, right: 20, top: yCols.length > 1 ? 36 : 20, bottom: 32 },
    xAxis: { type: "category", data: cats, axisLabel: { fontSize: 11 } },
    yAxis: {
      type: "value",
      axisLabel: { fontSize: 11, formatter: (v: number) => formatCompact(v) },
      splitLine: { lineStyle: { color: gridColor } },
    },
    series: yCols.map((col, i) => {
      const yIdx = columns.indexOf(col);
      return {
        name: col.replace(/_/g, " "),
        type: hint.type,
        smooth: hint.type === "line" ? 0.25 : undefined,
        itemStyle: { color: SERIES_COLORS[i % SERIES_COLORS.length], borderRadius: [3, 3, 0, 0] },
        data: rows.map((r) => Number(r[yIdx] ?? 0)),
      };
    }),
  };
}

export function NlqView({ health, theme, onSelectEvent }: NlqViewProps) {
  const [tab, setTab] = useState<"nlq" | "sql">("nlq");
  const [question, setQuestion] = useState("");
  const [mode, setMode] = useState<"auto" | "rules" | "llm">("auto");
  const [askRes, setAskRes] = useState<AskResponse | null>(null);
  const [askLoading, setAskLoading] = useState(false);
  const [showSql, setShowSql] = useState(true);

  const [sqlText, setSqlText] = useState(STARTER_SQL[0].sql);
  const [sqlRes, setSqlRes] = useState<SqlResponse | null>(null);
  const [sqlLoading, setSqlLoading] = useState(false);

  const examples = health?.nlq.examples ?? [];

  const submitAsk = async (qOverride?: string) => {
    const q = (qOverride ?? question).trim();
    if (!q) return;
    if (qOverride) setQuestion(qOverride);
    setAskLoading(true);
    try {
      const res = await api.ask(q, mode);
      setAskRes(res);
    } catch (err) {
      setAskRes({
        question: q,
        status: "error",
        provider: mode,
        intent: null,
        explanation: err instanceof Error ? err.message : String(err),
        sql: null,
        columns: [],
        rows: [],
        row_count: 0,
        truncated: false,
        chart: null,
        confidence: null,
        entities: {},
        caveats: [],
        warnings: [],
        hint: null,
        elapsed_ms: 0,
      });
    } finally {
      setAskLoading(false);
    }
  };

  const submitSql = async (override?: string) => {
    const stmt = override ?? sqlText;
    if (override) setSqlText(override);
    setSqlLoading(true);
    try {
      const res = await api.runSql(stmt);
      setSqlRes(res);
    } catch (err) {
      setSqlRes({
        status: "error",
        sql: stmt,
        error: err instanceof Error ? err.message : String(err),
      });
    } finally {
      setSqlLoading(false);
    }
  };

  const askChartOption = useMemo(
    () => (askRes ? buildChartOption(askRes.chart, askRes.columns, askRes.rows, theme) : null),
    [askRes, theme],
  );

  const sqlChartOption = useMemo(
    () =>
      sqlRes?.columns && sqlRes?.rows
        ? buildChartOption(sqlRes.chart ?? null, sqlRes.columns, sqlRes.rows, theme)
        : null,
    [sqlRes, theme],
  );

  const renderResultTable = (columns: string[], rows: unknown[][]) => {
    const eventIdCol = columns.indexOf("event_id");
    const isNumCol = columns.map((_, cIdx) => rows.some((r) => typeof r[cIdx] === "number"));

    return (
      <div className="table-wrap" tabIndex={0} role="region" aria-label="Query results" style={{ maxHeight: 420 }}>
        <table className="data-table">
          <thead>
            <tr>
              {columns.map((c, cIdx) => (
                <th key={c} className={isNumCol[cIdx] ? "num-col" : undefined}>
                  {c}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {rows.slice(0, 200).map((row, idx) => (
              <tr
                key={idx}
                className={eventIdCol >= 0 ? "clickable" : ""}
                onClick={() => {
                  if (eventIdCol >= 0 && row[eventIdCol]) {
                    onSelectEvent(String(row[eventIdCol]));
                  }
                }}
              >
                {row.map((val, cIdx) => (
                  <td key={cIdx} className={isNumCol[cIdx] ? "num-col" : undefined}>
                    {formatCellValue(val, columns[cIdx])}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    );
  };

  return (
    <div className="content">
      <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", flexWrap: "wrap", gap: 10 }}>
        <div className="segmented">
          <button type="button" className={tab === "nlq" ? "active" : ""} onClick={() => setTab("nlq")}>
            <MessageSquare size={13} strokeWidth={1.5} style={{ marginRight: 6, verticalAlign: -2 }} />
            Natural language query
          </button>
          <button type="button" className={tab === "sql" ? "active" : ""} onClick={() => setTab("sql")}>
            <Terminal size={13} strokeWidth={1.5} style={{ marginRight: 6, verticalAlign: -2 }} />
            DuckDB SQL console
          </button>
        </div>

        <div className="mono" style={{ fontSize: 12, color: "var(--text-muted)" }}>
          Intent: {health?.nlq.intent_backend ?? "tfidf"} · Provider:{" "}
          {health?.nlq.llm_available ? health.nlq.llm_model : "deterministic rules"}
        </div>
      </div>

      {tab === "nlq" && (
        <>
          <div className="card">
            <div className="card-body" style={{ display: "flex", flexDirection: "column", gap: 12 }}>
              <form
                onSubmit={(e) => {
                  e.preventDefault();
                  submitAsk();
                }}
                style={{ display: "flex", gap: 10, flexWrap: "wrap" }}
              >
                <input
                  className="input input-ask"
                  aria-label="Ask a question about disaster records"
                  style={{ flex: "1 1 320px" }}
                  placeholder="Ask a question about historical disaster records"
                  value={question}
                  onChange={(e) => setQuestion(e.target.value)}
                />
                <select
                  className="select"
                  style={{ height: 40, padding: "0 12px" }}
                  value={mode}
                  onChange={(e) => setMode(e.target.value as "auto" | "rules" | "llm")}
                  aria-label="NLQ mode"
                >
                  <option value="auto">Mode: Auto</option>
                  <option value="rules">Mode: Rules</option>
                  <option value="llm">Mode: LLM</option>
                </select>
                <button className="btn btn-primary btn-lg" type="submit" disabled={askLoading}>
                  {askLoading ? "Running query" : "Run query"}
                </button>
              </form>

              <div style={{ display: "flex", flexWrap: "wrap", gap: 8 }}>
                {examples.map((ex) => (
                  <button
                    key={ex}
                    type="button"
                    className="chip"
                    onClick={() => submitAsk(ex)}
                  >
                    {ex}
                  </button>
                ))}
              </div>
            </div>
          </div>

          {askRes && (
            <div className="card">
              <div className="card-header">
                <div>
                  <div style={{ display: "flex", alignItems: "center", gap: 8, flexWrap: "wrap" }}>
                    <span
                      className="badge"
                      style={{
                        color: askRes.status === "ok" ? "var(--success)" : "var(--warning)",
                        background: askRes.status === "ok" ? "var(--success-soft)" : "var(--warning-soft)",
                      }}
                    >
                      {askRes.status}
                    </span>
                    {askRes.intent && <span className="badge">{askRes.intent}</span>}
                    {askRes.confidence?.overall !== null && askRes.confidence?.overall !== undefined && (
                      <span className="mono" style={{ fontSize: 12, color: "var(--text-secondary)" }}>
                        Confidence {(askRes.confidence.overall * 100).toFixed(0)}% ({askRes.confidence.label})
                      </span>
                    )}
                    <span className="mono" style={{ fontSize: 12, color: "var(--text-muted)" }}>
                      {askRes.elapsed_ms} ms · {formatNumber(askRes.row_count)} rows
                    </span>
                  </div>
                  <div style={{ marginTop: 6, fontSize: 14, fontWeight: 500 }}>{askRes.explanation}</div>
                  {askRes.hint && (
                    <div style={{ marginTop: 4, fontSize: 12, color: "var(--text-secondary)" }}>{askRes.hint}</div>
                  )}
                </div>
                {askRes.sql && (
                  <button type="button" className="btn" onClick={() => setShowSql((s) => !s)}>
                    {showSql ? "Hide SQL" : "Show SQL"}
                  </button>
                )}
              </div>

              <div className="card-body" style={{ display: "flex", flexDirection: "column", gap: 14 }}>
                {askRes.warnings.map((w, i) => (
                  <div key={i} className="alert-banner warning">
                    {w}
                  </div>
                ))}
                {askRes.caveats.map((c, i) => (
                  <div key={i} className="alert-banner info">
                    {c}
                  </div>
                ))}

                {showSql && askRes.sql && <pre className="sql-box" style={{ margin: 0 }}>{askRes.sql}</pre>}

                {askRes.chart?.type === "stat" && askRes.rows.length === 1 && (
                  <div className="kpi-grid">
                    {askRes.columns.map((c, idx) => (
                      <div key={c} className="kpi-card">
                        <div className="kpi-label">{c.replace(/_/g, " ")}</div>
                        <div className="kpi-value">{formatCellValue(askRes.rows[0][idx], c)}</div>
                      </div>
                    ))}
                  </div>
                )}

                {askChartOption && <EChart option={askChartOption} height={280} theme={theme} />}

                {askRes.rows.length > 0 && renderResultTable(askRes.columns, askRes.rows)}
              </div>
            </div>
          )}
        </>
      )}

      {tab === "sql" && (
        <div className="card">
          <div className="card-header">
            <div>
              <h2 className="card-title">Sandboxed DuckDB SQL console</h2>
              <div className="card-sub">
                Read-only AST-guarded SQL · tables: disasters, earthquake_metrics, storm_metrics, weather_observations
              </div>
            </div>
            <button type="button" className="btn btn-primary" onClick={() => submitSql()} disabled={sqlLoading}>
              <Play size={13} strokeWidth={1.5} />
              <span>{sqlLoading ? "Running" : "Execute SQL"}</span>
            </button>
          </div>
          <div className="card-body" style={{ display: "flex", flexDirection: "column", gap: 12 }}>
            <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
              {STARTER_SQL.map((s) => (
                <button key={s.label} type="button" className="chip" onClick={() => submitSql(s.sql)}>
                  {s.label}
                </button>
              ))}
            </div>

            <textarea
              className="sql-editor"
              aria-label="Read-only SQL editor"
              value={sqlText}
              onChange={(e) => setSqlText(e.target.value)}
              spellCheck={false}
            />

            {sqlRes && sqlRes.status !== "ok" && (
              <div className="alert-banner danger">
                <strong>{sqlRes.status}:</strong> {sqlRes.error}
              </div>
            )}

            {sqlRes && sqlRes.status === "ok" && (
              <>
                <div className="mono" style={{ fontSize: 12, color: "var(--text-secondary)" }}>
                  Returned {formatNumber(sqlRes.row_count ?? 0)} rows in {sqlRes.elapsed_ms} ms
                  {sqlRes.truncated ? " (truncated at row cap)" : ""}
                </div>
                {sqlChartOption && <EChart option={sqlChartOption} height={260} theme={theme} />}
                {sqlRes.columns && sqlRes.rows && renderResultTable(sqlRes.columns, sqlRes.rows)}
              </>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
