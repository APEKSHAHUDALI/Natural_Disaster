import { useEffect, useState } from "react";
import { CheckCircle2, Gauge, ShieldAlert, Table } from "lucide-react";
import { api } from "../api/client";
import type {
  BenchmarkResponse,
  QualityResponse,
  SchemaResponse,
  TableSampleResponse,
} from "../types/api";
import { formatNumber } from "../utils/format";

export function LakehouseView() {
  const [quality, setQuality] = useState<QualityResponse | null>(null);
  const [schema, setSchema] = useState<SchemaResponse | null>(null);
  const [selectedTable, setSelectedTable] = useState<string>("disasters");
  const [sample, setSample] = useState<TableSampleResponse | null>(null);
  const [bench, setBench] = useState<BenchmarkResponse | null>(null);
  const [benchLoading, setBenchLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const ac = new AbortController();
    Promise.all([api.quality(ac.signal), api.schema(ac.signal)])
      .then(([q, s]) => {
        setQuality(q);
        setSchema(s);
      })
      .catch((err) => {
        if (!ac.signal.aborted) setError(err instanceof Error ? err.message : String(err));
      });
    return () => ac.abort();
  }, []);

  useEffect(() => {
    const ac = new AbortController();
    api
      .tableSample(selectedTable, 12, ac.signal)
      .then((s) => setSample(s))
      .catch(() => {});
    return () => ac.abort();
  }, [selectedTable]);

  const runBench = async () => {
    setBenchLoading(true);
    setError(null);
    try {
      const res = await api.benchmark(5);
      setBench(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setBenchLoading(false);
    }
  };

  const activeTableMeta = schema?.tables.find((t) => t.name === selectedTable);

  return (
    <div className="content">
      {error && <div className="alert-banner danger">{error}</div>}

      <div className="grid-2">
        <div className="card">
          <div className="card-header">
            <div>
              <h2 className="card-title" style={{ display: "flex", alignItems: "center", gap: 8 }}>
                <CheckCircle2 size={16} strokeWidth={1.5} color="var(--success)" />
                <span>Gold lakehouse data quality</span>
              </h2>
              <div className="card-sub">
                {quality
                  ? `${quality.summary.total} checks · ${quality.summary.failed} failed · ${quality.summary.warnings} warnings`
                  : "Running validation suite"}
              </div>
            </div>
            {quality && (
              <span
                className="badge"
                style={{
                  color: quality.passed ? "var(--success)" : "var(--danger)",
                  background: quality.passed ? "var(--success-soft)" : "var(--danger-soft)",
                }}
              >
                {quality.passed ? "Integrity passed" : "Checks failed"}
              </span>
            )}
          </div>
          <div className="table-wrap" tabIndex={0} role="region" aria-label="Quality checks" style={{ maxHeight: 420 }}>
            <table className="data-table compact">
              <thead>
                <tr>
                  <th>Status</th>
                  <th>Check</th>
                  <th>Category</th>
                  <th className="num-col">Time</th>
                </tr>
              </thead>
              <tbody>
                {(quality?.checks ?? []).map((c) => (
                  <tr key={c.name}>
                    <td>
                      {c.passed ? (
                        <span className="badge" style={{ color: "var(--success)", background: "var(--success-soft)" }}>
                          Pass
                        </span>
                      ) : (
                        <span
                          className="badge"
                          style={{
                            color: c.severity === "warning" ? "var(--warning)" : "var(--danger)",
                            background: c.severity === "warning" ? "var(--warning-soft)" : "var(--danger-soft)",
                          }}
                        >
                          <ShieldAlert size={12} strokeWidth={1.5} />
                          {c.severity}
                        </span>
                      )}
                    </td>
                    <td>
                      <div style={{ fontWeight: 500 }}>{c.name}</div>
                      <div style={{ fontSize: 12, color: "var(--text-secondary)" }}>{c.detail}</div>
                    </td>
                    <td className="mono" style={{ fontSize: 12 }}>{c.category}</td>
                    <td className="num-col">{c.ms.toFixed(1)} ms</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>

        <div className="card">
          <div className="card-header">
            <div>
              <h2 className="card-title" style={{ display: "flex", alignItems: "center", gap: 8 }}>
                <Gauge size={16} strokeWidth={1.5} color="var(--accent-ink)" />
                <span>Multi-engine benchmark</span>
              </h2>
              <div className="card-sub">
                DuckDB (in-memory) vs. Parquet scan vs. Polars vs. SQLite
              </div>
            </div>
            <button type="button" className="btn btn-primary" onClick={runBench} disabled={benchLoading}>
              {benchLoading ? "Running" : "Run benchmark (5×)"}
            </button>
          </div>
          <div className="card-body" style={{ display: "flex", flexDirection: "column", gap: 12 }}>
            {!bench ? (
              <div style={{ padding: 24, textAlign: "center", color: "var(--text-muted)", fontSize: 13 }}>
                Run the benchmark to measure warm-cache query latency and verify cross-engine output equality across 246,611 events
              </div>
            ) : (
              <>
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: 8 }}>
                  <span className="mono" style={{ fontSize: 12, color: "var(--text-secondary)" }}>
                    Scanned {formatNumber(bench.rows_scanned)} rows · {bench.runs} warm runs
                  </span>
                  <span
                    className="badge"
                    style={{
                      color: bench.consistent ? "var(--success)" : "var(--danger)",
                      background: bench.consistent ? "var(--success-soft)" : "var(--danger-soft)",
                    }}
                  >
                    {bench.consistent ? "Cross-engine results identical" : "Mismatch detected"}
                  </span>
                </div>

                <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
                  {bench.engines.map((e) => (
                    <div key={e.engine} className="kv-box">
                      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 8 }}>
                        <div>
                          <div style={{ fontWeight: 500, fontSize: 13 }}>{e.engine}</div>
                          <div style={{ fontSize: 12, color: "var(--text-muted)" }}>{e.storage}</div>
                        </div>
                        {e.error ? (
                          <span className="mono" style={{ fontSize: 12, color: "var(--warning)" }}>
                            {e.error}
                          </span>
                        ) : (
                          <div style={{ textAlign: "right" }}>
                            <div className="mono" style={{ fontWeight: 600, fontSize: 14 }}>
                              {e.median_ms} ms
                            </div>
                            <div className="mono" style={{ fontSize: 11, color: "var(--text-muted)" }}>
                              {e.relative}× fastest · [{e.min_ms}–{e.max_ms} ms]
                            </div>
                          </div>
                        )}
                      </div>
                    </div>
                  ))}
                </div>
              </>
            )}
          </div>
        </div>
      </div>

      <div className="card">
        <div className="card-header">
          <div>
            <h2 className="card-title" style={{ display: "flex", alignItems: "center", gap: 8 }}>
              <Table size={16} strokeWidth={1.5} color="var(--accent-ink)" />
              <span>Lakehouse schema &amp; sample explorer</span>
            </h2>
            <div className="card-sub">
              {activeTableMeta
                ? `${activeTableMeta.name} (${activeTableMeta.kind}) · ${formatNumber(activeTableMeta.rows)} rows · ${activeTableMeta.columns.length} columns`
                : "Inspect Parquet-backed tables and views"}
            </div>
          </div>
          <div style={{ display: "flex", gap: 6, flexWrap: "wrap" }}>
            {(schema?.tables ?? []).map((t) => (
              <button
                key={t.name}
                type="button"
                className={`chip ${selectedTable === t.name ? "active" : ""}`}
                onClick={() => setSelectedTable(t.name)}
              >
                <span>{t.name}</span>
                <span className="mono" style={{ fontSize: 11, opacity: 0.72 }}>
                  {formatNumber(t.rows)}
                </span>
              </button>
            ))}
          </div>
        </div>

        <div className="card-body" style={{ display: "flex", flexDirection: "column", gap: 14 }}>
          {activeTableMeta && (
            <div style={{ display: "flex", gap: 6, flexWrap: "wrap" }}>
              {activeTableMeta.columns.map((c) => (
                <span
                  key={c.name}
                  className="badge"
                  style={{ background: "var(--bg-subtle)", borderColor: "var(--border-subtle)" }}
                >
                  <span style={{ fontWeight: 500 }}>{c.name}</span>
                  <span className="mono" style={{ fontSize: 11, color: "var(--text-muted)" }}>
                    {c.type}
                  </span>
                </span>
              ))}
            </div>
          )}

          {sample && (
            <div className="table-wrap" tabIndex={0} role="region" aria-label="Table sample rows">
              <table className="data-table">
                <thead>
                  <tr>
                    {sample.columns.map((c) => (
                      <th key={c}>{c}</th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {sample.rows.map((row, idx) => (
                    <tr key={idx}>
                      {row.map((val, cIdx) => (
                        <td
                          key={cIdx}
                          className={typeof val === "number" ? "num-col" : ""}
                          style={{ maxWidth: 220, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}
                        >
                          {val === null || val === undefined ? "—" : String(val)}
                        </td>
                      ))}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
