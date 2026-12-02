"""
Chapters 13 to 18: Streamlit Dashboard, Wildfire & Weather, Benchmark,
System Architecture, Technology Stack, and Implementation Flow.
"""
from reportlab.platypus import Paragraph, Spacer, PageBreak, KeepTogether, HRFlowable
from reportlab.lib import colors
from pdf_styles import make_callout, make_code_block, make_table

def build_chapters_13_to_18(styles):
    story = []

    # ═══════════════════════════════════════════════════════════════════
    # CHAPTER 13: STREAMLIT DASHBOARD
    # ═══════════════════════════════════════════════════════════════════
    story.append(Paragraph("CHAPTER 13: STREAMLIT DASHBOARD", styles['DocH1']))
    story.append(HRFlowable(width="100%", thickness=1.5, color=colors.HexColor("#1A365D"), spaceAfter=10))

    story.append(Paragraph("13.1 Production User Interface Architecture", styles['DocH2']))
    story.append(Paragraph(
        "The user-facing application (<code>app.py</code>) is implemented in Streamlit with an enterprise dark theme. "
        "It provides high-performance interactive querying across the 246,611 records in the lakehouse. "
        "The interface is organized into a persistent Global Filter Sidebar, top KPI Summary Cards, and three dedicated functional tabs.",
        styles['DocBody']
    ))

    story.append(Paragraph("13.2 Global Filter Sidebar & Dynamic KPI Summary Cards", styles['DocH2']))
    story.append(Paragraph(
        "• <b>Global Country Selector:</b> Dynamically populated from live lakehouse data via DuckDB: "
        "<code>SELECT DISTINCT country_name FROM disasters ...</code>.<br/>"
        "• <b>Hazard Multi-Select:</b> Allows filtering across the 6 supported types: FLOOD, SEVERE_STORM, HAIL, TORNADO, EARTHQUAKE, LANDSLIDE.<br/>"
        "• <b>Year Range Slider:</b> Covers 2018 to 2024.<br/>"
        "• <b>Severity Tier Filter:</b> Filters events by impact (CATASTROPHIC, SEVERE, MODERATE, MINOR).<br/>"
        "• <b>Top KPI Cards:</b> Four reactive summary cards display <i>Filtered Events</i>, <i>Total Economic Loss ($B)</i>, "
        "<i>Direct Fatalities</i>, and <i>Catastrophic Events</i>. All metrics dynamically update based on sidebar filter selections.",
        styles['DocBody']
    ))

    story.append(Paragraph("13.3 Tab 1: Ask AI (Semantic NLU & Text-to-SQL)", styles['DocH2']))
    story.append(Paragraph(
        "Tab 1 provides an intelligent conversational interface powered by <code>nlq_engine.py</code>. Features include:<br/>"
        "• <b>Quick Prompt Buttons:</b> Twelve one-click prompt pills for common analytical questions (e.g. 'Count floods in India', 'Top 5 deadliest tornadoes', 'Yearly trends').<br/>"
        "• <b>Natural Language Input:</b> Free-form question box supporting diverse phrasings and synonyms.<br/>"
        "• <b>Execution Metadata Bar:</b> Displays detected Intent, Calibrated Confidence (color-coded badge), NLP sub-score, Schema sub-score, and query latency in milliseconds.<br/>"
        "• <b>Confidence Breakdown Expander:</b> Shows intent similarity, entity extraction score, ambiguity penalty, and extracted entity slots.<br/>"
        "• <b>Generated SQL Expander:</b> Transparently exposes the generated DuckDB SQL query for auditability.<br/>"
        "• <b>Data Not Available Card:</b> If an unrepresented country (such as India) is queried, displays a prominent crimson card explaining data absence.<br/>"
        "• <b>Automated Plotly Visualizer:</b> Automatically renders interactive Plotly bar charts, yearly trend curves, or loss distribution pie charts based on returned result columns.",
        styles['DocBody']
    ))

    story.append(Paragraph("13.4 Tab 2: Engine Speed Benchmark", styles['DocH2']))
    story.append(Paragraph(
        "Tab 2 provides a live, interactive performance test comparing <b>DuckDB (Parquet)</b>, <b>Polars (Parquet)</b>, "
        "and <b>SQLite (Relational B-Tree)</b>. Clicking 'Run Benchmark' executes a standardized group-by aggregation across "
        "all 246,611 records and renders side-by-side latency metrics and a comparative bar chart.",
        styles['DocBody']
    ))

    story.append(Paragraph("13.5 Tab 3: Schema & Lakehouse Explorer", styles['DocH2']))
    story.append(Paragraph(
        "Tab 3 enables live data inspection of the underlying physical storage. Users can select any of the 4 database tables "
        "or 2 analytical views from a dropdown, preview live rows, and download sample CSV extracts.",
        styles['DocBody']
    ))

    story.append(make_callout(
        "<b>Scoped-Out Features:</b> Per explicit user instructions, the <i>Live Map (Folium)</i> and <i>Wildfire 72-Hour Forecast</i> "
        "tabs were cleanly removed from the UI to focus the platform strictly on Big Data Analytics query intelligence, "
        "columnar lakehouse performance, and calibrated Text-to-SQL processing.",
        title="UI SCOPE STREAMLINING",
        border_color="#DD6B20",
        bg_color="#FFFAF0",
        styles=styles
    ))

    story.append(PageBreak())

    # ═══════════════════════════════════════════════════════════════════
    # CHAPTER 14: WILDFIRE ANALYTICS AND WEATHER INTEGRATION
    # ═══════════════════════════════════════════════════════════════════
    story.append(Paragraph("CHAPTER 14: WILDFIRE ANALYTICS & WEATHER INTEGRATION", styles['DocH1']))
    story.append(HRFlowable(width="100%", thickness=1.5, color=colors.HexColor("#1A365D"), spaceAfter=10))

    story.append(Paragraph("14.1 Status: Analyzed & Prototyped Components", styles['DocH2']))
    story.append(Paragraph(
        "During early platform development, wildfire monitoring and weather forecasting engines were investigated. "
        "To maintain absolute fidelity with the code, the table below documents the verified implementation status:",
        styles['DocBody']
    ))

    wf_table = [
        ["Subsystem / Component", "Technology / Source", "Verified Implementation Status", "Technical Scope & Limitations"],
        ["Atmospheric Telemetry", "Open-Meteo ERA5 Reanalysis", "Implemented (50 Samples)", "Stored in fact_weather_observations (temp, precipitation, wind)."],
        ["Satellite Active Fire", "NASA FIRMS (MODIS / VIIRS)", "Analyzed / Scoped Out", "Satellite thermal anomaly detection evaluated; not in active schema."],
        ["Wildfire Spread Modeling", "Rothermel Fire Spread PDE", "Analyzed / Scoped Out", "Requires fine-grained fuel moisture grids; outside tabular lakehouse scope."],
        ["72-Hour Weather Forecast", "Open-Meteo Forecast API", "Prototyped / Removed from UI", "Removed per user request to streamline dashboard on BDA lakehouse."],
        ["Population Exposure Grids", "WorldPop / OSM Vectors", "Proposed Future Work", "Spatial vector buffer intersection evaluated as potential extension."],
    ]
    story.append(make_table(
        wf_table[0], wf_table[1:],
        col_widths=[104, 110, 110, 180],
        styles=styles
    ))
    story.append(Spacer(1, 8))

    story.append(Paragraph("14.2 The Spatial Challenge: Why Regional Centroids Fail", styles['DocH2']))
    story.append(Paragraph(
        "A critical scientific insight documented during prototyping is that <b>a single geographic coordinate centroid cannot "
        "represent disaster or wildfire risk across an entire nation or continent</b>. For example, sampling a single central coordinate "
        "for the United States (in Kansas) would falsely indicate zero wildfire risk while catastrophic wildfires burn simultaneously "
        "across California and Oregon. Accurate multi-hazard risk assessment requires distributed spatial sampling or localized polygon bounding.",
        styles['DocBody']
    ))

    story.append(PageBreak())

    # ═══════════════════════════════════════════════════════════════════
    # CHAPTER 15: ENGINE PERFORMANCE BENCHMARK
    # ═══════════════════════════════════════════════════════════════════
    story.append(Paragraph("CHAPTER 15: ENGINE PERFORMANCE BENCHMARK", styles['DocH1']))
    story.append(HRFlowable(width="100%", thickness=1.5, color=colors.HexColor("#1A365D"), spaceAfter=10))

    story.append(Paragraph("15.1 Benchmark Methodology & Test Query", styles['DocH2']))
    story.append(Paragraph(
        "To measure the practical query performance of columnar lakehouse processing versus traditional row-oriented relational "
        "storage, a standardized aggregation query was executed simultaneously across all three engines over the identical <b>246,611 records</b>:",
        styles['DocBody']
    ))

    b_sql = """
-- Standard Benchmark Query:
SELECT disaster_type, COUNT(*), SUM(total_economic_loss_usd)
FROM disasters
GROUP BY disaster_type;
    """
    story.append(make_code_block(b_sql, styles=styles))
    story.append(Spacer(1, 8))

    story.append(Paragraph("15.2 Empirical Execution Measurements", styles['DocH2']))
    story.append(Paragraph(
        "The following empirical measurements were recorded during benchmarking:",
        styles['DocBody']
    ))

    bench_res = [
        ["Engine Under Test", "Storage Format", "Execution Paradigm", "Latency (ms)", "Relative Speedup"],
        ["DuckDB", "Apache Parquet (Snappy)", "Vectorized C++ Execution (2048 vectors)", "82.70 ms", "1.00× (Baseline - Fastest)"],
        ["Polars", "Apache Parquet (Snappy)", "Rust Multi-Threaded Arrow SIMD", "122.86 ms", "1.48× slower than DuckDB"],
        ["SQLite 3", "Relational B-Tree (115MB DB)", "Row-Oriented Page Scans (WAL Mode)", "225.59 ms", "2.73× slower than DuckDB"],
    ]
    story.append(make_table(
        bench_res[0], bench_res[1:],
        col_widths=[90, 110, 150, 74, 80],
        styles=styles
    ))
    story.append(Spacer(1, 8))

    story.append(Paragraph("15.3 Architectural Analysis of Results", styles['DocH2']))
    story.append(Paragraph(
        "• <b>Why DuckDB Won (82.70 ms):</b> DuckDB's vectorized execution engine processes batches of 2,048 values within CPU L1/L2 caches. "
        "Because the query touches only two columns (<code>disaster_type</code> and <code>total_economic_loss_usd</code>), DuckDB skips all other "
        "26 columns on disk, transferring minimal bytes into RAM.<br/>"
        "• <b>Why Polars Was Fast (122.86 ms):</b> Polars parallelized the aggregation across CPU threads using Rayon and Apache Arrow arrays. "
        "The minor latency difference compared to DuckDB is attributed to lazy execution graph construction and memory allocation overhead.<br/>"
        "• <b>Why SQLite Was Slower (225.59 ms):</b> SQLite is row-oriented. To sum losses across 246,611 rows, it must scan every 4KB database "
        "page from disk into its page cache, reading unneeded coordinates, event names, and descriptions, resulting in ~2.7× higher latency.",
        styles['DocBody']
    ))

    story.append(PageBreak())

    # ═══════════════════════════════════════════════════════════════════
    # CHAPTER 16: COMPLETE END-TO-END SYSTEM ARCHITECTURE
    # ═══════════════════════════════════════════════════════════════════
    story.append(Paragraph("CHAPTER 16: COMPLETE END-TO-END SYSTEM ARCHITECTURE", styles['DocH1']))
    story.append(HRFlowable(width="100%", thickness=1.5, color=colors.HexColor("#1A365D"), spaceAfter=10))

    story.append(Paragraph("16.1 System Architectural Topology", styles['DocH2']))
    story.append(Paragraph(
        "The complete end-to-end architecture connects external scientific APIs, the Medallion Lakehouse, "
        "the dual query execution engines, the Semantic NLU engine, and the user interface:",
        styles['DocBody']
    ))

    sys_arch = """
  +───────────────────────────────────────────────────────────────────────────────────────────+
  |                                EXTERNAL SCIENTIFIC DATA SOURCES                           |
  |      USGS Earthquake Hazards API       NOAA NCEI Storm Events        Open-Meteo ERA5 API  |
  +───────────────────────────────────────────────────────────────────────────────────────────+
                                                │ (API Extraction & Gzip Download)
                                                ▼
  +───────────────────────────────────────────────────────────────────────────────────────────+
  |                              INGESTION, CLEANING & VALIDATION PIPELINE                    |
  |     • WGS84 Geodetic Bounding (-90..90, -180..180)    • ISO-8601 UTC Standardization      |
  |     • Day-of-Year Validation [1..366] (0% Negative)   • Deterministic event_id Generation |
  +───────────────────────────────────────────────────────────────────────────────────────────+
                                       │                        │
                      ┌────────────────┘                        └────────────────┐
                      ▼                                                          ▼
  +─────────────────────────────────────────────+            +────────────────────────────────────────+
  |         RELATIONAL STORAGE (SQLite)         |            |        GOLD LAKEHOUSE (Parquet)        |
  |      database/natural_disasters_bda.db      |            |    lakehouse/gold/disaster_events/     |
  | • dim_disaster_core (246,611 rows)          |            | • 42 Hive Partitions (type / year)     |
  | • fact_earthquake_metrics (12,157 rows)     |            | • 75 Parquet Files (Snappy Compressed) |
  | • fact_storm_flood_metrics (234,454 rows)   |            | • 22.54 MB Total Size on Disk          |
  | • fact_weather_observations (50 samples)    |            | • Deduplicated View: disasters (DuckDB)|
  | • 7 B-Tree Indexes & 3 OLAP Views           |            +────────────────────────────────────────+
  +─────────────────────────────────────────────+                                │
                      │                                                          │
                      └────────────────────────┐        ┌────────────────────────┘
                                               ▼        ▼
  +───────────────────────────────────────────────────────────────────────────────────────────+
  |                             DUAL VECTORIZED QUERY EXECUTION LAYER                         |
  |     • DuckDB In-Process Engine (Vectorized C++ OLAP Scans + SQLite ATTACH Federated Joins)|
  |     • Polars Multi-Threaded Arrow Engine (SIMD Parallel In-Memory DataFrame Analytics)    |
  +───────────────────────────────────────────────────────────────────────────────────────────+
                                                ▲
                                                │ (Validated SQL Queries)
  +───────────────────────────────────────────────────────────────────────────────────────────+
  |                           SEMANTIC NLU & TEXT-TO-SQL ENGINE (nlq_engine.py)               |
  |  • SemanticMatcher: Sentence-Transformers (all-MiniLM-L6-v2) 384-Dim Intent Embeddings    |
  |  • EntityExtractor: RapidFuzz + Word-Boundary Regex (Country, State, Year, Limits, Mag)  |
  |  • ConfidenceCalibrator: Multi-Signal Score (Intent Sim + Entity Bonus - Ambiguity)       |
  |  • DBAvailabilityChecker: Live DB Validation (Separates Missing Country vs 0 Records)     |
  |  • SQLBuilder: Read-Only Safety Filter + Schema-Validated Injection-Safe SQL Synthesis    |
  +───────────────────────────────────────────────────────────────────────────────────────────+
                                                ▲
                                                │ (User Queries / Filter Events)
  +───────────────────────────────────────────────────────────────────────────────────────────+
  |                               STREAMLIT ANALYTICS DASHBOARD (app.py)                      |
  |  • Global Filters & 4 Reactive KPI Cards (Filtered Events, Total Loss, Fatalities, Cat)   |
  |  • Tab 1: Ask AI (Semantic NLU, Calibrated Confidence Pill, SQL Code View, Plotly Charts) |
  |  • Tab 2: Engine Speed Benchmark (Live DuckDB vs Polars vs SQLite Performance Tests)      |
  |  • Tab 3: Schema & Lakehouse Explorer (Live Table Browsing & Sample CSV Exports)          |
  +───────────────────────────────────────────────────────────────────────────────────────────+
    """
    story.append(make_code_block(sys_arch, styles=styles))
    story.append(Spacer(1, 8))

    story.append(Paragraph("16.2 Complete End-to-End Query Walkthroughs", styles['DocH2']))
    story.append(Paragraph(
        "<b>Trace 1: Supported Analytical Query</b><br/>"
        "1. User enters: <i>'Which country recorded the highest number of floods?'</i><br/>"
        "2. <code>SemanticMatcher</code> classifies intent as <code>ORDER_RANK</code> (similarity: 0.88).<br/>"
        "3. <code>EntityExtractor</code> identifies <code>disaster_type = 'FLOOD'</code> and ordering direction <code>DESC</code>.<br/>"
        "4. <code>ConfidenceCalibrator</code> assigns 84% overall confidence (HIGH).<br/>"
        "5. <code>DBAvailabilityChecker</code> confirms <code>FLOOD</code> records exist in the lakehouse.<br/>"
        "6. <code>SQLBuilder</code> synthesizes: <code>SELECT country_name, COUNT(*) AS total_events ... FROM disasters d WHERE d.disaster_type IN ('FLOOD') GROUP BY country_name ORDER BY total_events DESC LIMIT 10</code>.<br/>"
        "7. DuckDB scans Parquet partition <code>disaster_type=FLOOD</code> in 18.4 ms.<br/>"
        "8. Result DataFrame returned to Streamlit; Plotly automatically renders an interactive horizontal bar chart.",
        styles['DocBody']
    ))
    story.append(Paragraph(
        "<b>Trace 2: Data Not Available Query (Missing Country Guard)</b><br/>"
        "1. User enters: <i>'How many floods occurred in India?'</i><br/>"
        "2. <code>SemanticMatcher</code> classifies intent as <code>COUNT</code>.<br/>"
        "3. <code>EntityExtractor</code> extracts <code>disaster_type = 'FLOOD'</code> and <code>country = 'India'</code>.<br/>"
        "4. <code>DBAvailabilityChecker</code> queries live database and finds India is NOT in the flood records (NOAA storm events cover US only).<br/>"
        "5. Engine halts SQL execution, sets <code>no_data = True</code>, and displays the exact verified message:<br/>"
        "<i>'Data not available: India is not represented in the available records for this query. Therefore, we cannot provide a reliable flood count for India using the current dataset.'</i>",
        styles['DocBody']
    ))

    story.append(PageBreak())

    # ═══════════════════════════════════════════════════════════════════
    # CHAPTER 17: TECHNOLOGY STACK AND SELECTION RATIONALE
    # ═══════════════════════════════════════════════════════════════════
    story.append(Paragraph("CHAPTER 17: TECHNOLOGY STACK MATRIX", styles['DocH1']))
    story.append(HRFlowable(width="100%", thickness=1.5, color=colors.HexColor("#1A365D"), spaceAfter=10))

    story.append(Paragraph("17.1 Comprehensive Technology Evaluation Matrix", styles['DocH2']))
    story.append(Paragraph(
        "Every technology in the platform was deliberately chosen based on performance, open-source pedigree, and local hardware feasibility:",
        styles['DocBody']
    ))

    tech_table = [
        ["Technology", "Functional Role", "Why Selected", "Where Applied", "Evaluated Alternatives"],
        ["Python 3.14", "Core Language", "Universal ecosystem for data science, ML, and BDA", "Entire Pipeline & UI", "Java, Scala, C++"],
        ["Apache Parquet", "Columnar Storage", "Columnar layout, Snappy compression, hive partitioning", "Gold Lakehouse", "CSV, JSON, HDF5, Avro"],
        ["DuckDB", "In-Process OLAP", "Vectorized C++, direct Parquet reads, zero-copy Arrow", "app.py, nlq_engine.py", "PostgreSQL, SQLite, Spark"],
        ["Polars", "DataFrame Engine", "Rust multi-threading, Arrow native, SIMD parallelism", "app.py (Benchmark)", "Pandas, Dask, Modin"],
        ["SQLite 3", "Relational Warehouse", "ACID transactional integrity, WAL mode, zero server setup", "database/natural_*.db", "MySQL, PostgreSQL"],
        ["Sentence-Transformers", "Semantic NLU", "384-dim dense vector embeddings, CPU-friendly (80MB)", "nlq_engine.py", "OpenAI API, BERT-Large"],
        ["RapidFuzz", "Entity Extraction", "C++ accelerated Levenshtein string matching", "nlq_engine.py", "FuzzyWuzzy, Spacy NER"],
        ["Streamlit", "Dashboard Framework", "Python-native reactive UI, real-time caching", "app.py", "Dash, Flask, React"],
        ["Plotly", "Visualization", "Interactive client-side WebGL charts and dark themes", "app.py", "Matplotlib, Seaborn"],
        ["ReportLab", "PDF Documentation", "Programmatic two-pass PDF layout engine", "Documentation Builder", "WeasyPrint, LaTeX"],
    ]
    story.append(make_table(
        tech_table[0], tech_table[1:],
        col_widths=[75, 80, 140, 95, 114],
        styles=styles
    ))
    story.append(Spacer(1, 8))

    story.append(PageBreak())

    # ═══════════════════════════════════════════════════════════════════
    # CHAPTER 18: PROJECT IMPLEMENTATION FLOW
    # ═══════════════════════════════════════════════════════════════════
    story.append(Paragraph("CHAPTER 18: PROJECT IMPLEMENTATION FLOW", styles['DocH1']))
    story.append(HRFlowable(width="100%", thickness=1.5, color=colors.HexColor("#1A365D"), spaceAfter=10))

    story.append(Paragraph("18.1 Chronological Development Lifecycle", styles['DocH2']))
    story.append(Paragraph(
        "The project progressed through six distinct engineering milestones:",
        styles['DocBody']
    ))
    story.append(Paragraph(
        "• <b>Phase 1: Legacy Audit & Discovery:</b> Discovered fatal flaws in synthetic Excel spreadsheet (58.6% negative DOY, serial dates).<br/>"
        "• <b>Phase 2: Scientific Data Harvesting:</b> Harvested 246,611 ground-truth events from USGS, NOAA NCEI, and Open-Meteo ERA5.<br/>"
        "• <b>Phase 3: Database & Lakehouse Construction:</b> Built SQLite polymorphic star schema and exported 42 partitioned Parquet directories.<br/>"
        "• <b>Phase 4: Dual Execution Integration:</b> Configured DuckDB and Polars for sub-100ms vectorized analytical queries.<br/>"
        "• <b>Phase 5: NLU Engine Evolution (v1 to v3):</b> Upgraded from rigid slot-filling to Sentence-Transformers semantic matching, "
        "multi-signal confidence calibration, and database availability validation.<br/>"
        "• <b>Phase 6: UI Hardening & Performance Verification:</b> Streamlined 3-tab Streamlit UI, conducted 30+ test case evaluations.",
        styles['DocBody']
    ))

    story.append(Paragraph("18.2 File Responsibility Matrix", styles['DocH2']))
    story.append(Paragraph(
        "The table below details every production source file in the repository:",
        styles['DocBody']
    ))

    file_table = [
        ["File Name", "Lines", "Primary Responsibility & Classes", "Key Dependent Components"],
        ["app.py", "549", "Streamlit UI, reactive filters, 4 KPI cards, Tab 1 Ask AI, Tab 2 Benchmark, Tab 3 Explorer", "nlq_engine.py, DuckDB, Polars, Plotly"],
        ["nlq_engine.py", "1,676", "SemanticMatcher, EntityExtractor, ConfidenceCalibrator, DBAvailabilityChecker, SQLBuilder", "all-MiniLM-L6-v2, DuckDB, RapidFuzz"],
        ["db_manager.py", "136", "DatabaseManager: SQLite connections, WAL mode, schema initialization, batch insertions", "SQLite, schema.sql"],
        ["parquet_lakehouse.py", "50", "ParquetLakehouseExporter: Arrow conversion, 2-level hive partitioning, Snappy export", "PyArrow, SQLite"],
        ["data_quality.py", "174", "12-check automated validation suite: DOY range, WGS84 bounds, Gutenberg-Richter law", "SQLite"],
        ["README.md", "107", "Project documentation, architecture overview, schema summary, benchmark commands", "System Reference"],
    ]
    story.append(make_table(
        file_table[0], file_table[1:],
        col_widths=[104, 40, 240, 120],
        styles=styles
    ))
    story.append(Spacer(1, 8))

    story.append(PageBreak())
    return story
