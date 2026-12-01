import streamlit as st
import os
import time
import math as _math
import plotly.express as px
import plotly.graph_objects as go
import pandas as pd
import duckdb
import polars as pl
from nlq_engine import NLQEngine

# ─────────────────────────── PAGE CONFIG ────────────────────────────
st.set_page_config(
    page_title="BDA Disaster Intelligence Platform",
    page_icon="🌐",
    layout="wide",
    initial_sidebar_state="expanded"
)

# ─────────────────────────── GLOBAL CSS ─────────────────────────────
st.markdown("""
<style>
/* ── Hide default Streamlit chrome ── */
#MainMenu, footer, header { visibility: hidden; }
.block-container { padding-top: 1.2rem !important; padding-bottom: 0 !important; }

/* ── KPI cards ── */
.kpi-card {
    background: linear-gradient(135deg, #1a1f2e 0%, #16213e 100%);
    border-radius: 12px;
    padding: 18px 20px 14px;
    border: 1px solid #2d3748;
    position: relative;
    overflow: hidden;
    transition: transform .15s;
}
.kpi-card::before {
    content: '';
    position: absolute;
    top: 0; left: 0;
    width: 4px; height: 100%;
    background: var(--accent, #3182CE);
    border-radius: 12px 0 0 12px;
}
.kpi-label {
    font-size: 10px;
    text-transform: uppercase;
    letter-spacing: 1.2px;
    color: #718096;
    font-weight: 700;
    margin-bottom: 6px;
}
.kpi-value {
    font-size: 28px;
    font-weight: 900;
    color: #F7FAFC;
    line-height: 1;
}
.kpi-sub {
    font-size: 11px;
    color: #4A5568;
    margin-top: 6px;
}

/* ── Section pills ── */
.section-pill {
    display: inline-block;
    background: #1A202C;
    border: 1px solid #2D3748;
    border-radius: 20px;
    padding: 3px 12px;
    font-size: 11px;
    font-weight: 700;
    color: #CBD5E0;
    margin-bottom: 8px;
}

/* ── Dark scrollbar ── */
::-webkit-scrollbar { width: 6px; height: 6px; }
::-webkit-scrollbar-track { background: #0E1117; }
::-webkit-scrollbar-thumb { background: #2D3748; border-radius: 3px; }
::-webkit-scrollbar-thumb:hover { background: #4A5568; }

/* ── Info box ── */
.info-box {
    background: #1A202C;
    border-radius: 8px;
    padding: 12px 14px;
    border: 1px solid #2D3748;
    font-size: 12px;
    color: #E2E8F0;
    line-height: 1.7;
}

/* ── Highlight value ── */
.hl { font-weight: 800; }
</style>
""", unsafe_allow_html=True)

# ─────────────────────────── PATHS & ENGINES ────────────────────────
def _resolve_bda_path(rel_path):
    for base in ["BDA", "APPU BDA"]:
        p = os.path.abspath(os.path.join(base, rel_path))
        if os.path.exists(p):
            return p
    return os.path.abspath(os.path.join("BDA", rel_path))

DB_PATH      = _resolve_bda_path(r'database\natural_disasters_bda.db')
PARQUET_PATH = _resolve_bda_path(r'lakehouse\gold\disaster_events')
PARQUET_GLOB = os.path.join(PARQUET_PATH, '**', '*.parquet').replace('\\', '/')

@st.cache_resource
def get_duckdb_con():
    con = duckdb.connect()
    con.execute(f"""
        CREATE OR REPLACE VIEW disasters AS
        SELECT * EXCLUDE (rn) FROM (
            SELECT *, ROW_NUMBER() OVER (PARTITION BY event_id ORDER BY event_id) as rn
            FROM read_parquet('{PARQUET_GLOB}', hive_partitioning=True)
        ) WHERE rn = 1;
    """)
    con.execute(f"ATTACH '{DB_PATH}' AS sqlite_db (TYPE SQLITE);")
    return con

@st.cache_resource
def get_nlq_engine():
    return NLQEngine(db_path=DB_PATH, parquet_path=PARQUET_PATH)

duck_con   = get_duckdb_con()
nlq_engine = get_nlq_engine()

# ─────────────────────────── HELPERS ────────────────────────────────
def _safe_int(v):
    return 0 if (v is None or (isinstance(v, float) and _math.isnan(v))) else int(v)

def _safe_float(v):
    return 0.0 if (v is None or (isinstance(v, float) and _math.isnan(v))) else float(v)

def run_duckdb(sql):
    try:
        cur = duck_con.cursor()
        df = cur.execute(sql).df()
        return df if df is not None else pd.DataFrame()
    except Exception:
        return pd.DataFrame()

# ═══════════════════════════ SIDEBAR ════════════════════════════════
with st.sidebar:
    st.markdown("## 🌐 BDA Disaster")
    st.caption("Disaster Analytics Lakehouse")
    st.divider()

    st.markdown("### 🎛️ Global Filters")

    # Load country list dynamically from the lakehouse
    country_rows = duck_con.execute(
        "SELECT DISTINCT country_name FROM disasters WHERE country_name IS NOT NULL ORDER BY country_name"
    ).fetchall()
    all_countries = ["All Countries"] + [r[0] for r in country_rows]

    selected_country = st.selectbox(
        "Country / Region",
        options=all_countries,
        index=0,
        help="Filter top KPI metrics by country"
    )

    selected_hazards = st.multiselect(
        "Hazard Types",
        options=["FLOOD", "SEVERE_STORM", "HAIL", "TORNADO", "EARTHQUAKE", "LANDSLIDE"],
        default=["FLOOD", "TORNADO", "SEVERE_STORM", "EARTHQUAKE"]
    )

    selected_years = st.slider("Year Range", 2018, 2024, (2018, 2024))

    selected_severity = st.multiselect(
        "Severity Tier",
        options=["CATASTROPHIC", "SEVERE", "MODERATE", "MINOR"],
        default=["CATASTROPHIC", "SEVERE", "MODERATE"]
    )

    st.divider()
    st.markdown("### 🗄️ Architecture Stack")
    st.markdown("""
    <div style='font-size:12px; color:#718096; line-height:2;'>
    📦 SQLite 3 · Apache Parquet<br/>
    ⚡ DuckDB · Polars Arrow<br/>
    🧠 Sentence-Transformers (Local)<br/>
    🛡️ Multi-Signal Calibration Guard
    </div>
    """, unsafe_allow_html=True)
    st.divider()
    st.caption("246,611 verified records in lakehouse")

# ═══════════════════════════ HEADER ═════════════════════════════════
st.markdown("""
<div style='display:flex; align-items:center; gap:12px; margin-bottom:12px;'>
    <span style='font-size:32px;'>🌐</span>
    <div>
        <div style='font-size:24px; font-weight:900; color:#F7FAFC; line-height:1.1;'>
            Natural Disaster Analytics &amp; Intelligence Lakehouse
        </div>
        <div style='font-size:12px; color:#A0AEC0; margin-top:3px;'>
            Semantic Text-to-SQL • DuckDB Columnar Lakehouse • 246,611 Verified Records
        </div>
    </div>
</div>
""", unsafe_allow_html=True)

# ═══════════════════ KPI CARDS (country-filtered) ═══════════════════
_country_filter_sql = ""
if selected_country and selected_country != "All Countries":
    _safe_c = selected_country.replace("'", "''")
    _country_filter_sql = f"AND country_name = '{_safe_c}'"
    _scope_label = selected_country
else:
    _scope_label = "Global (All Countries)"

_haz_clause = f"AND disaster_type IN ({','.join([f"'{h}'" for h in selected_hazards])})" if selected_hazards else ""
_sev_clause = f"AND severity_tier IN ({','.join([f"'{s}'" for s in selected_severity])})" if selected_severity else ""

kpi_res = run_duckdb(f"""
SELECT
    COUNT(*) as total_events,
    ROUND(COALESCE(SUM(total_economic_loss_usd),0)/1e9, 2) as total_loss_b,
    COALESCE(SUM(fatalities_direct), 0) as total_deaths,
    SUM(CASE WHEN severity_tier='CATASTROPHIC' THEN 1 ELSE 0 END) as catastrophic_count
FROM disasters
WHERE year BETWEEN {selected_years[0]} AND {selected_years[1]}
  {_haz_clause}
  {_sev_clause}
  {_country_filter_sql}
""")

if kpi_res is not None and not kpi_res.empty:
    _kpi_total  = _safe_int(kpi_res['total_events'][0]) if 'total_events' in kpi_res.columns else 0
    _kpi_loss   = _safe_float(kpi_res['total_loss_b'][0]) if 'total_loss_b' in kpi_res.columns else 0.0
    _kpi_deaths = _safe_int(kpi_res['total_deaths'][0]) if 'total_deaths' in kpi_res.columns else 0
    _kpi_cat    = _safe_int(kpi_res['catastrophic_count'][0]) if 'catastrophic_count' in kpi_res.columns else 0
else:
    _kpi_total, _kpi_loss, _kpi_deaths, _kpi_cat = 0, 0.0, 0, 0

if _kpi_total == 0 and selected_country != "All Countries":
    _sub_label = f"No matching records for {selected_country}"
else:
    _sub_label = _scope_label

k1, k2, k3, k4 = st.columns(4)
_kpi_defs = [
    (k1, "#3182CE", "Filtered Events",     f"{_kpi_total:,}",           _sub_label),
    (k2, "#E53E3E", "Total Economic Loss", f"${_kpi_loss:.2f} B",        _sub_label),
    (k3, "#DD6B20", "Direct Fatalities",   f"{_kpi_deaths:,}",           _sub_label),
    (k4, "#805AD5", "Catastrophic Events", f"{_kpi_cat:,}",              _sub_label),
]
for col, accent, label, value, sub in _kpi_defs:
    with col:
        st.markdown(f"""
        <div class="kpi-card" style="--accent:{accent};">
            <div class="kpi-label">{label}</div>
            <div class="kpi-value">{value}</div>
            <div class="kpi-sub">{sub}</div>
        </div>
        """, unsafe_allow_html=True)

st.markdown("<div style='height:16px'></div>", unsafe_allow_html=True)

# ═══════════════════════════ TABS ═══════════════════════════════════
tab1, tab2, tab3 = st.tabs([
    "💬  Ask AI (Semantic NLU & Text-to-SQL)",
    "⚡  Engine Speed Benchmark",
    "📋  Schema & Lakehouse Explorer"
])

# ════════════════════════════════════════════════════════════════════
# TAB 1 — TEXT-TO-SQL (Semantic NLU v3 — Calibrated Confidence)
# ════════════════════════════════════════════════════════════════════
with tab1:
    st.markdown('<div class="section-pill">💬 Ask AI — Semantic NLU · Calibrated Confidence · DB Validation</div>', unsafe_allow_html=True)
    st.write("Ask anything about natural disasters in plain English. The engine uses "
             "**sentence-transformers** for semantic understanding, validates against the schema, "
             "and reports genuine calibrated confidence.")

    st.markdown("**Quick prompts:**")
    pc1 = st.columns(4)
    quick_query = None
    if pc1[0].button("🌊 Count floods in India",           use_container_width=True): quick_query = "How many floods occurred in India?"
    if pc1[1].button("🌪️ Top 5 deadliest tornadoes",       use_container_width=True): quick_query = "Top 5 deadliest tornadoes"
    if pc1[2].button("📊 All disaster types",               use_container_width=True): quick_query = "What are the different types of disasters available in the database?"
    if pc1[3].button("📈 Yearly trends",                    use_container_width=True): quick_query = "Show yearly disaster trends"

    pc2 = st.columns(4)
    if pc2[0].button("💰 Tornado economic loss",            use_container_width=True): quick_query = "What is the total economic loss from tornadoes?"
    if pc2[1].button("⚡ Compare floods vs earthquakes",    use_container_width=True): quick_query = "Compare floods and earthquakes"
    if pc2[2].button("🌍 Disasters by country",             use_container_width=True): quick_query = "Show disasters by country"
    if pc2[3].button("📋 Database summary",                 use_container_width=True): quick_query = "Give me a database summary"

    pc3 = st.columns(4)
    if pc3[0].button("🇮🇩 Indonesia earthquakes",           use_container_width=True): quick_query = "How many earthquakes occurred in Indonesia?"
    if pc3[1].button("🏔️ Avg earthquake magnitude",         use_container_width=True): quick_query = "What is the average earthquake magnitude?"
    if pc3[2].button("⛈️ Severe storms Texas 2022",          use_container_width=True): quick_query = "Severe storms in Texas in 2022"
    if pc3[3].button("💀 Deadliest landslides",              use_container_width=True): quick_query = "Top 10 deadliest landslides"

    user_prompt = st.text_input(
        "Your question:",
        value=quick_query or "",
        placeholder="e.g. How many floods occurred in India? or Total economic loss from tornadoes"
    )
    run_nlq = st.button("🚀 Run Query", type="primary")

    if run_nlq or quick_query:
        _prompt = quick_query or user_prompt
        if _prompt and _prompt.strip():
            with st.spinner("🧠 Analysing intent, extracting entities, validating DB…"):
                _parse_result      = nlq_engine.parse_full(_prompt)
                sql_query          = _parse_result["sql"]
                result_df, exec_ms = nlq_engine.execute_query(sql_query)

            _intent      = _parse_result.get("intent", "UNCLEAR")
            _conf_dict   = _parse_result.get("confidence", {})
            _overall     = _conf_dict.get("overall", 0)
            _nlp_conf    = _conf_dict.get("nlp_confidence", 0)
            _schema_conf = _conf_dict.get("schema_confidence", 0)
            _breakdown   = _conf_dict.get("breakdown", {})
            _label       = nlq_engine.calibrator.label(_overall)
            _db_warnings = _parse_result.get("db_warnings", [])
            _blocked     = _parse_result.get("blocked", False)
            _oos         = _parse_result.get("out_of_scope", False)
            _no_data     = _parse_result.get("no_data", False)

            if _blocked or _oos:
                st.error(_parse_result["explanation"])
            elif _intent == "UNCLEAR" or _overall < 0.35:
                st.warning(_parse_result["explanation"])
            else:
                _conf_pct = int(_overall * 100)
                _conf_color = (
                    "#48BB78" if _overall >= 0.75 else
                    "#68D391" if _overall >= 0.60 else
                    "#ECC94B" if _overall >= 0.45 else
                    "#FC8181"
                )
                st.markdown(f"""
                <div style="display:flex; flex-wrap:wrap; gap:10px; align-items:center; margin-bottom:14px;">
                    <span style="background:#2D3748; border-radius:6px; padding:5px 12px; font-size:13px;">
                        🎯 Intent: <b>{_intent}</b>
                    </span>
                    <span style="background:#2D3748; border-radius:6px; padding:5px 12px; font-size:13px;">
                        📊 Overall Confidence: <b style="color:{_conf_color};">{_conf_pct}% ({_label})</b>
                    </span>
                    <span style="background:#2D3748; border-radius:6px; padding:5px 12px; font-size:13px;">
                        🧠 NLP: <b>{int(_nlp_conf*100)}%</b>
                    </span>
                    <span style="background:#2D3748; border-radius:6px; padding:5px 12px; font-size:13px;">
                        🗄️ Schema: <b>{int(_schema_conf*100)}%</b>
                    </span>
                    <span style="background:#2D3748; border-radius:6px; padding:5px 12px; font-size:13px;">
                        ⚡ {exec_ms:.1f} ms
                    </span>
                </div>
                """, unsafe_allow_html=True)

                # Confidence breakdown expander
                with st.expander("🔍 Confidence Breakdown", expanded=False):
                    _b = _breakdown
                    _ent = _parse_result.get("entities", {})
                    cc1, cc2 = st.columns(2)
                    cc1.markdown(f"""
                    **NLU Signals**
                    - Intent similarity: `{_b.get('intent_similarity', 0):.2f}`
                    - Entity extraction: `{_b.get('entity_score', 0):.2f}`
                    - Ambiguity penalty: `-{_b.get('ambiguity_penalty', 0):.2f}`
                    - Entities found: `{_b.get('entities_found', 0)}`
                    """)
                    cc2.markdown(f"""
                    **Extracted Entities**
                    - Disaster types: `{_ent.get('disaster_types', []) or 'none'}`
                    - Countries: `{_ent.get('countries', []) or 'none'}`
                    - States: `{_ent.get('states', []) or 'none'}`
                    - Years: `{_ent.get('years', []) or 'none'}`
                    - Magnitude: `{_ent.get('magnitude_op') or 'none'}`
                    """)

                if _no_data:
                    _hint_html = (
                        f'<div style="font-size:12.5px; color:#CBD5E0; margin-top:10px;">ℹ️ {_parse_result["no_data_hint"]}</div>'
                        if _parse_result.get("no_data_hint") else ""
                    )
                    st.markdown(f"""
                    <div style="background:linear-gradient(135deg, #2D1515 0%, #1A1010 100%); border-left:4px solid #E53E3E; border-radius:10px; padding:20px 24px; margin:14px 0; border-top:1px solid #4A1D1D; border-right:1px solid #4A1D1D; border-bottom:1px solid #4A1D1D;">
                        <div style="font-size:20px; font-weight:900; color:#FC8181; margin-bottom:8px;">Data not available</div>
                        <div style="font-size:14px; color:#F7FAFC; line-height:1.7;">
                            {_parse_result.get('no_data_message', 'No matching records are available in the current dataset.')}
                        </div>
                        {_hint_html}
                    </div>
                    """, unsafe_allow_html=True)
                else:
                    st.success(f"✅ {_parse_result['explanation']}")

            with st.expander("💻 Generated SQL", expanded=(_intent not in ("UNCLEAR",) and not _no_data)):
                st.code(sql_query.strip(), language="sql")

            # ── Results ──
            if _no_data:
                # The 'Data not available' card is already displayed prominently above
                pass
            elif "error" in result_df.columns:
                st.error(f"❌ Query error: {result_df['error'].iloc[0]}")
            elif "message" in result_df.columns:
                st.info(result_df["message"].iloc[0])
            elif (len(result_df) == 1 and "event_count" in result_df.columns and result_df["event_count"].iloc[0] == 0):
                _ent2 = _parse_result.get("entities", {})
                _cntry = ", ".join(_ent2["countries"]) if _ent2.get("countries") else "The requested location"
                _dtyp = ", ".join(_ent2["disaster_types"]).lower() if _ent2.get("disaster_types") else "disaster"
                st.markdown(f"""
                <div style="background:linear-gradient(135deg, #2D1515 0%, #1A1010 100%); border-left:4px solid #E53E3E; border-radius:10px; padding:20px 24px; margin:14px 0; border:1px solid #4A1D1D;">
                    <div style="font-size:20px; font-weight:900; color:#FC8181; margin-bottom:8px;">Data not available</div>
                    <div style="font-size:14px; color:#F7FAFC; line-height:1.7;">
                        {_cntry} is not represented in the available records for this query. Therefore, we cannot provide a reliable {_dtyp} count for {_cntry} using the current dataset.
                    </div>
                </div>
                """, unsafe_allow_html=True)
            elif result_df.empty:
                _ent2 = _parse_result.get("entities", {})
                _cntry = ", ".join(_ent2["countries"]) if _ent2.get("countries") else "The requested location"
                _dtyp = ", ".join(_ent2["disaster_types"]).lower() if _ent2.get("disaster_types") else "disaster"
                st.markdown(f"""
                <div style="background:linear-gradient(135deg, #2D1515 0%, #1A1010 100%); border-left:4px solid #E53E3E; border-radius:10px; padding:20px 24px; margin:14px 0; border:1px solid #4A1D1D;">
                    <div style="font-size:20px; font-weight:900; color:#FC8181; margin-bottom:8px;">Data not available</div>
                    <div style="font-size:14px; color:#F7FAFC; line-height:1.7;">
                        {_cntry} is not represented in the available records for this query. Therefore, we cannot provide a reliable {_dtyp} count for {_cntry} using the current dataset.
                    </div>
                </div>
                """, unsafe_allow_html=True)
            else:
                st.markdown(f"**{len(result_df):,} rows returned:**")
                st.dataframe(result_df, use_container_width=True)

                # ── Auto-chart generation ──
                _cols = set(result_df.columns)
                _chart_drawn = False

                if "year" in _cols and ("event_count" in _cols or "loss_millions_usd" in _cols):
                    y_col   = "loss_millions_usd" if "loss_millions_usd" in _cols else "event_count"
                    y_label = "Economic Loss (M USD)" if y_col == "loss_millions_usd" else "Event Count"
                    fig_t   = px.bar(result_df, x="year", y=y_col,
                                     title=f"Yearly {y_label}", color=y_col,
                                     color_continuous_scale="Reds", template="plotly_dark")
                    fig_t.update_layout(paper_bgcolor="#0E1117", plot_bgcolor="#1A202F")
                    st.plotly_chart(fig_t, use_container_width=True)
                    _chart_drawn = True

                if not _chart_drawn and "disaster_type" in _cols and "total_events" in _cols:
                    fig_bar = px.bar(result_df, x="disaster_type", y="total_events",
                                     title="Events by Disaster Type", color="disaster_type",
                                     template="plotly_dark", text_auto=True)
                    fig_bar.update_layout(paper_bgcolor="#0E1117", plot_bgcolor="#1A202F", showlegend=False)
                    st.plotly_chart(fig_bar, use_container_width=True)
                    if "total_loss_millions" in _cols and result_df["total_loss_millions"].sum() > 0:
                        fig_p = px.pie(result_df, values="total_loss_millions", names="disaster_type",
                                       title="Economic Loss Distribution (%)", hole=0.35, template="plotly_dark")
                        fig_p.update_layout(paper_bgcolor="#0E1117")
                        st.plotly_chart(fig_p, use_container_width=True)
                    _chart_drawn = True

                if not _chart_drawn and "country_name" in _cols and "total_events" in _cols and "disaster_type" not in _cols:
                    fig_c = px.bar(result_df.head(20), x="total_events", y="country_name",
                                   orientation="h", title="Events by Country (Top 20)",
                                   color="total_events", color_continuous_scale="Blues",
                                   template="plotly_dark")
                    fig_c.update_layout(paper_bgcolor="#0E1117", plot_bgcolor="#1A202F",
                                        yaxis=dict(autorange="reversed"))
                    st.plotly_chart(fig_c, use_container_width=True)
                    _chart_drawn = True

                if not _chart_drawn and "country_name" in _cols and "disaster_type" in _cols and "total_events" in _cols:
                    fig_cmp = px.bar(result_df, x="country_name", y="total_events",
                                     color="disaster_type", barmode="group",
                                     title="Disaster Comparison by Country",
                                     template="plotly_dark", text_auto=True)
                    fig_cmp.update_layout(paper_bgcolor="#0E1117", plot_bgcolor="#1A202F")
                    st.plotly_chart(fig_cmp, use_container_width=True)
                    _chart_drawn = True
        else:
            st.warning("Please enter a question or click a quick prompt.")

# ════════════════════════════════════════════════════════════════════
# TAB 2 — ENGINE BENCHMARK
# ════════════════════════════════════════════════════════════════════
with tab2:
    st.markdown('<div class="section-pill">⚡ Engine Speed Benchmark — DuckDB vs Polars vs SQLite</div>', unsafe_allow_html=True)
    st.write("Comparing vectorized columnar engines against row-oriented SQLite across **246,611 records**.")

    bench_sql = "SELECT disaster_type, COUNT(*), SUM(total_economic_loss_usd) FROM disasters GROUP BY disaster_type"
    st.code(f"-- Benchmark Query:\n{bench_sql}", language="sql")

    if st.button("🔥 Run Benchmark", type="primary"):
        t0 = time.time()
        duck_con.execute(f"SELECT disaster_type,COUNT(*),SUM(total_economic_loss_usd) FROM read_parquet('{PARQUET_GLOB}',hive_partitioning=True) GROUP BY disaster_type;").fetchall()
        t_duck = (time.time()-t0)*1000

        t0 = time.time()
        pl.scan_parquet(PARQUET_GLOB, hive_partitioning=True).group_by("disaster_type").agg(
            [pl.len().alias("count"), pl.col("total_economic_loss_usd").sum().alias("sum_loss")]
        ).collect()
        t_polars = (time.time()-t0)*1000

        t0 = time.time()
        duck_con.execute("SELECT disaster_type,COUNT(*),SUM(total_economic_loss_usd) FROM sqlite_db.dim_disaster_core GROUP BY disaster_type;").fetchall()
        t_sqlite = (time.time()-t0)*1000

        b1, b2, b3 = st.columns(3)
        b1.metric("DuckDB (Parquet)", f"{t_duck:.2f} ms",   "Vectorized SQL")
        b2.metric("Polars (Parquet)", f"{t_polars:.2f} ms", "Arrow Multi-thread")
        b3.metric("SQLite (B-Tree)",  f"{t_sqlite:.2f} ms", f"{t_sqlite/t_duck:.1f}× slower")

        fig_b = px.bar(
            pd.DataFrame({"Engine":["DuckDB","Polars","SQLite"],"ms":[t_duck,t_polars,t_sqlite]}),
            x="Engine", y="ms", color="Engine", text_auto=".1f",
            title="Query Latency (ms) — Lower is Better", template="plotly_dark"
        )
        fig_b.update_layout(paper_bgcolor="#0E1117", plot_bgcolor="#1A202F", showlegend=False)
        st.plotly_chart(fig_b, use_container_width=True)

# ════════════════════════════════════════════════════════════════════
# TAB 3 — SCHEMA EXPLORER
# ════════════════════════════════════════════════════════════════════
with tab3:
    st.markdown('<div class="section-pill">📋 Schema & Database Explorer</div>', unsafe_allow_html=True)
    st.caption("Browse live rows from each table in `natural_disasters_bda.db` and the Parquet lakehouse.")

    tbl_choice = st.selectbox("Table / View:", [
        "dim_disaster_core (Universal Base)",
        "fact_earthquake_metrics (Seismic Facts)",
        "fact_storm_flood_metrics (Storm Facts)",
        "fact_weather_observations (Atmospheric Facts)",
        "v_annual_disaster_trends",
        "v_global_disaster_summary"
    ])
    t_map = {
        "dim_disaster_core (Universal Base)":           "sqlite_db.dim_disaster_core",
        "fact_earthquake_metrics (Seismic Facts)":      "sqlite_db.fact_earthquake_metrics",
        "fact_storm_flood_metrics (Storm Facts)":       "sqlite_db.fact_storm_flood_metrics",
        "fact_weather_observations (Atmospheric Facts)":"sqlite_db.fact_weather_observations",
        "v_annual_disaster_trends":                     "sqlite_db.v_annual_disaster_trends",
        "v_global_disaster_summary":                    "sqlite_db.v_global_disaster_summary"
    }
    df_preview = duck_con.execute(f"SELECT * FROM {t_map[tbl_choice]} LIMIT 50").df()
    st.dataframe(df_preview, use_container_width=True)
    st.download_button(
        label=f"📥 Download {tbl_choice.split()[0]} (CSV)",
        data=df_preview.to_csv(index=False).encode('utf-8'),
        file_name=f"{tbl_choice.split()[0]}_sample.csv",
        mime="text/csv"
    )
