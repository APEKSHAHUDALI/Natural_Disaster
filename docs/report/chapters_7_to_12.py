"""
Chapters 7 to 12: DuckDB & Polars, Query Engine, NLP & Text-to-SQL,
Confidence Calibration, SQL Safety, and Duplicate Handling.
"""
from reportlab.platypus import Paragraph, Spacer, PageBreak, KeepTogether, HRFlowable
from reportlab.lib import colors
from pdf_styles import make_callout, make_code_block, make_table

def build_chapters_7_to_12(styles):
    story = []

    # ═══════════════════════════════════════════════════════════════════
    # CHAPTER 7: DUCKDB AND POLARS INTEGRATION
    # ═══════════════════════════════════════════════════════════════════
    story.append(Paragraph("CHAPTER 7: DUCKDB & POLARS INTEGRATION", styles['DocH1']))
    story.append(HRFlowable(width="100%", thickness=1.5, color=colors.HexColor("#1A365D"), spaceAfter=10))

    story.append(Paragraph("7.1 Vectorized Execution Engines in BDA", styles['DocH2']))
    story.append(Paragraph(
        "A critical milestone in modern Big Data Analytics is moving beyond traditional tuple-at-a-time execution "
        "(the classical Volcano iterator model used in older database engines). In tuple-at-a-time processing, every single "
        "row causes multiple virtual function dispatches, high CPU branch mispredictions, and poor cache locality. "
        "Our platform pairs two state-of-the-art columnar execution engines: <b>DuckDB</b> and <b>Polars</b>.",
        styles['DocBody']
    ))

    story.append(Paragraph("7.2 DuckDB: The In-Process Analytical SQL Engine", styles['DocH2']))
    story.append(Paragraph(
        "<b>DuckDB</b> is an embedded, columnar analytical database written in modern C++. It is widely acclaimed as the "
        "'SQLite for Analytics'. Key architectural characteristics utilized in our platform include:",
        styles['DocBody']
    ))
    story.append(Paragraph(
        "• <b>Vectorized Query Execution:</b> DuckDB processes data in vectors of 2,048 values at a time. This keeps intermediate "
        "data residing entirely inside ultra-fast L1/L2 CPU caches and exploits SIMD (Single Instruction, Multiple Data) parallelism.<br/>"
        "• <b>Direct Parquet Querying & Pushdown Filtering:</b> DuckDB reads partitioned Parquet files directly from disk without "
        "importing them into a proprietary format. It pushes SQL <code>WHERE</code> filters and column projections directly down to the "
        "Parquet decoders, avoiding reading unneeded columns or row groups.<br/>"
        "• <b>Hybrid Relational Attachment:</b> DuckDB attaches our SQLite database via <code>ATTACH 'database/natural_disasters_bda.db' AS sqlite_db (TYPE SQLITE);</code>, "
        "allowing seamless federated SQL joins between SQLite fact tables and Gold Parquet lakehouse files.",
        styles['DocBody']
    ))

    story.append(Paragraph("7.3 Polars: The Rust-Powered Multi-Threaded DataFrame Library", styles['DocH2']))
    story.append(Paragraph(
        "<b>Polars</b> is a blazing-fast DataFrame library written from scratch in Rust, built natively on the Apache Arrow "
        "columnar memory specification. Key features leveraged in our system include:",
        styles['DocBody']
    ))
    story.append(Paragraph(
        "• <b>Lock-Free Multi-Threading:</b> Polars splits data across all available CPU cores without Global Interpreter Lock (GIL) "
        "bottlenecks, executing aggregations in parallel.<br/>"
        "• <b>Lazy Evaluation (LazyFrames):</b> Through <code>pl.scan_parquet()</code>, Polars builds a symbolic query plan, runs a query "
        "optimizer (predicate pushdown, projection pushdown, slice pushdown), and compiles the plan before executing.<br/>"
        "• <b>Memory Efficiency:</b> Leverages Rust's strict memory ownership to eliminate garbage collection pauses.",
        styles['DocBody']
    ))

    story.append(Paragraph("7.4 Dual-Engine Synergy & Coexistence", styles['DocH2']))
    story.append(Paragraph(
        "Rather than being redundant, DuckDB and Polars fulfill complementary analytical roles in the platform:",
        styles['DocBody']
    ))

    dual_table = [
        ["Dimension", "DuckDB Role", "Polars Role", "Architectural Synergy"],
        ["Primary Interface", "Standard ANSI SQL Dialect", "Functional DataFrame Expressions", "Dual SQL & Python API support"],
        ["Execution Focus", "Complex Relational Joins & Views", "High-Throughput Parallel Transformations", "DuckDB joins Parquet+SQLite; Polars transforms"],
        ["Memory Model", "DuckDB Internal Columnar Vectors", "Native Apache Arrow Buffers", "Zero-copy interchange via Arrow pointers"],
        ["Benchmark Role", "Vectorized SQL Engine (82.7 ms)", "Multi-threaded DataFrame Engine (122.9 ms)", "Transparent multi-engine performance verification"],
    ]
    story.append(make_table(
        dual_table[0], dual_table[1:],
        col_widths=[84, 130, 140, 150],
        styles=styles
    ))
    story.append(Spacer(1, 8))

    story.append(PageBreak())

    # ═══════════════════════════════════════════════════════════════════
    # CHAPTER 8: QUERY ENGINE AND ANALYTICS
    # ═══════════════════════════════════════════════════════════════════
    story.append(Paragraph("CHAPTER 8: QUERY ENGINE AND ANALYTICS", styles['DocH1']))
    story.append(HRFlowable(width="100%", thickness=1.5, color=colors.HexColor("#1A365D"), spaceAfter=10))

    story.append(Paragraph("8.1 The Analytical Query Processing Architecture", styles['DocH2']))
    story.append(Paragraph(
        "A query engine is the computational subsystem that accepts high-level declarative queries, validates them against "
        "a physical schema, compiles them into optimized physical execution plans, scans persistent storage, and computes "
        "mathematical aggregations. The diagram below illustrates the complete analytical query pipeline:",
        styles['DocBody']
    ))

    q_flow = """
+----------------------------------------------------------------------------------------------------+
| 1. USER INTERACTION: Plain-English Question (Tab 1)  OR  Interactive Dashboard Filters (Sidebar)    |
+----------------------------------------------------------------------------------------------------+
                                                  │
                                                  ▼
+----------------------------------------------------------------------------------------------------+
| 2. NLU & SQL GENERATION: Intent Classification (Sentence-Transformers) + Entity Slot-Filling        |
|    Schema Whitelist Validation + Database Availability Guard (Checks Live Country & Disaster Type)  |
+----------------------------------------------------------------------------------------------------+
                                                  │
                                                  ▼
+----------------------------------------------------------------------------------------------------+
| 3. QUERY ROUTING:                                                                                  |
|    • OLAP Aggregations & Parquet Scans ─────────► DuckDB In-Process Engine (disasters Parquet View)|
|    • Complex Relational Seismic/Storm Joins ────► DuckDB Federated Join (sqlite_db.fact_* tables)  |
|    • Multi-Engine Benchmark Comparison ─────────► DuckDB vs Polars vs SQLite concurrent run       |
+----------------------------------------------------------------------------------------------------+
                                                  │
                                                  ▼
+----------------------------------------------------------------------------------------------------+
| 4. MATERIALIZATION & EXPLANATION: Result DataFrame + Natural Language Explanation + Plotly Charts  |
+----------------------------------------------------------------------------------------------------+
    """
    story.append(make_code_block(q_flow, styles=styles))
    story.append(Spacer(1, 8))

    story.append(Paragraph("8.2 Federated Querying Across Storage Subsystems", styles['DocH2']))
    story.append(Paragraph(
        "A major architectural feature is the federated link connecting DuckDB to SQLite. While the core 246,611 disaster "
        "events reside in partitioned Gold Parquet files, specialized factual extensions (such as seismic hypocenter depths "
        "and tornado track coordinates) reside in SQLite. DuckDB executes distributed cross-engine joins seamlessly:",
        styles['DocBody']
    ))

    fed_sql = """
-- Executed inside DuckDB: Joins Gold Parquet View with Relational SQLite Table
SELECT d.event_name, d.country_name, d.year,
       e.magnitude, e.focal_depth_km, e.mmi_intensity,
       COALESCE(d.fatalities_direct, 0) AS fatalities,
       ROUND(d.total_economic_loss_usd / 1e6, 2) AS loss_millions_usd
FROM disasters d
JOIN sqlite_db.fact_earthquake_metrics e ON d.event_id = e.event_id
WHERE e.magnitude >= 7.0
ORDER BY e.magnitude DESC
LIMIT 10;
    """
    story.append(make_code_block(fed_sql, styles=styles))
    story.append(Spacer(1, 8))

    story.append(PageBreak())

    # ═══════════════════════════════════════════════════════════════════
    # CHAPTER 9: NLP AND TEXT-TO-SQL INTEGRATION
    # ═══════════════════════════════════════════════════════════════════
    story.append(Paragraph("CHAPTER 9: NLP & TEXT-TO-SQL INTEGRATION", styles['DocH1']))
    story.append(HRFlowable(width="100%", thickness=1.5, color=colors.HexColor("#1A365D"), spaceAfter=10))

    story.append(Paragraph("9.1 The Need for Natural Language Understanding (NLU)", styles['DocH2']))
    story.append(Paragraph(
        "Emergency managers and public officials often cannot write structured SQL queries during crises. "
        "Traditional keyword-matching engines fail when users alter sentence syntax or use synonyms. "
        "Our <code>nlq_engine.py</code> implements a modular <b>Semantic NLU and Text-to-SQL</b> architecture:",
        styles['DocBody']
    ))

    story.append(Paragraph("9.2 Internal Component Pipeline", styles['DocH2']))
    story.append(Paragraph(
        "1. <b>SemanticMatcher:</b> Encodes user queries into dense 384-dimensional vector embeddings using the local "
        "<code>sentence-transformers/all-MiniLM-L6-v2</code> neural model. It computes cosine similarities against a pre-compiled "
        "template bank spanning 15 analytical intents. If the model is unavailable, it gracefully degrades to a keyword fallback.<br/>"
        "2. <b>EntityExtractor:</b> Extracts structured parameters using RapidFuzz fuzzy token matching and regex: canonical "
        "disaster synonyms, country names (from live DB), US state names, calendar years, Top-N limits, and numerical magnitude filters.<br/>"
        "3. <b>ConfidenceCalibrator:</b> Evaluates 4 distinct signals to calculate a genuine, calibrated confidence score.<br/>"
        "4. <b>DBAvailabilityChecker:</b> Queries the database pre-execution to verify if requested entities exist in the dataset.<br/>"
        "5. <b>SQLBuilder:</b> Synthesizes schema-validated, injection-safe SQL queries incorporating explicit NULL handling and limits.<br/>"
        "6. <b>NLQEngine:</b> Orchestrates execution, measures query latency in milliseconds, and returns formatted explanations.",
        styles['DocBody']
    ))

    story.append(Paragraph("9.3 Supported Analytical Intents (15 Categories)", styles['DocH2']))
    story.append(Paragraph(
        "The engine recognizes 15 specialized analytical operations:",
        styles['DocBody']
    ))

    intent_table = [
        ["Intent Code", "Analytical Operation", "User Query Example", "Generated SQL Pattern"],
        ["COUNT", "Frequency Count", "How many floods occurred in India?", "SELECT COUNT(*) FROM disasters WHERE ..."],
        ["SUM", "Aggregate Total", "What is the total economic loss from tornadoes?", "SELECT ROUND(SUM(total_economic_loss_usd)/1e6, 2) ..."],
        ["AVG", "Mean Calculation", "What is the average earthquake magnitude?", "SELECT ROUND(AVG(e.magnitude), 2) FROM disasters d JOIN ..."],
        ["MAX_MIN", "Extreme Value Ranking", "Which disaster had the highest magnitude?", "SELECT ... ORDER BY e.magnitude DESC LIMIT 10"],
        ["GROUP_BY", "Dimensional Aggregation", "Show disasters by country", "SELECT country_name, COUNT(*) ... GROUP BY country_name"],
        ["ORDER_RANK", "National Ranking", "Rank countries by disaster count", "SELECT country_name, COUNT(*) ... ORDER BY count DESC"],
        ["TOP_N", "Top Slice Filtering", "Top 5 deadliest tornadoes", "SELECT ... ORDER BY fatalities_direct DESC LIMIT 5"],
        ["FILTER", "Predicate Filtering", "Show earthquakes from 2022", "SELECT ... WHERE year = 2022"],
        ["COMPARE", "Multi-Entity Comparison", "Compare floods and earthquakes", "SELECT disaster_type, COUNT(*), SUM(loss) ... GROUP BY ..."],
        ["TREND", "Time-Series Evolution", "Show yearly disaster trends", "SELECT year, COUNT(*), SUM(loss) ... GROUP BY year ORDER BY year"],
        ["JOIN_EQ", "Seismic Deep Join", "Earthquakes with magnitude and depth", "SELECT d.*, e.magnitude, e.focal_depth_km FROM disasters d JOIN ..."],
        ["JOIN_STORM", "Severe Weather Join", "Tornadoes with F-scale details", "SELECT d.*, s.tornado_f_scale FROM disasters d JOIN ..."],
        ["DISTINCT", "Catalog Enumeration", "List all available disaster categories", "SELECT disaster_type, COUNT(*) FROM disasters GROUP BY ..."],
        ["SUMMARY", "High-Level Lakehouse KPIs", "Give me a database summary", "SELECT COUNT(*), COUNT(DISTINCT country_name) ..."],
        ["SUBTYPE", "Granular Classification", "What are the sub-types of floods?", "SELECT disaster_subtype, COUNT(*) FROM disasters WHERE ..."],
    ]
    story.append(make_table(
        intent_table[0], intent_table[1:],
        col_widths=[75, 105, 150, 174],
        styles=styles
    ))
    story.append(Spacer(1, 8))

    story.append(PageBreak())

    # ═══════════════════════════════════════════════════════════════════
    # CHAPTER 10: NLP IMPROVEMENTS AND CONFIDENCE LEVEL
    # ═══════════════════════════════════════════════════════════════════
    story.append(Paragraph("CHAPTER 10: NLP IMPROVEMENTS & CONFIDENCE CALIBRATION", styles['DocH1']))
    story.append(HRFlowable(width="100%", thickness=1.5, color=colors.HexColor("#1A365D"), spaceAfter=10))

    story.append(Paragraph("10.1 The Pitfall of Arbitrary Confidence Scoring", styles['DocH2']))
    story.append(Paragraph(
        "Many basic NLP prototypes hardcode an arbitrary confidence level (e.g. 90% or 100%) for every recognized query. "
        "This gives users a false sense of certainty and conceals ambiguity. Our platform introduces <b>Multi-Signal "
        "Confidence Calibration</b>, ensuring confidence dynamically mirrors genuine linguistic and schema certainty.",
        styles['DocBody']
    ))

    story.append(Paragraph("10.2 Mathematical Confidence Formulation", styles['DocH2']))
    story.append(Paragraph(
        "The overall confidence score C_overall in range [0.0, 1.0] is computed as a weighted combination of two distinct dimensions:",
        styles['DocBody']
    ))

    conf_math = """
Confidence Equation:
    C_overall = 0.60 * C_nlp + 0.40 * C_schema

Where:
    C_nlp = (0.55 * Intent_Similarity) + (0.45 * Entity_Score) - Ambiguity_Penalty
    
Sub-Score Definitions:
    • Intent_Similarity: Cosine similarity of user question against top-3 matching intent templates [0..1].
    • Entity_Score: Baseline 0.50 + bonuses (+0.15 for disaster type, +0.12 for country, +0.08 for year).
    • Ambiguity_Penalty: Deduction for short queries (-0.15 for <=2 words) or filter queries with zero entities.
    • C_schema: Static baseline reflecting schema query complexity (0.90 for simple aggregations, 0.78 for joins).

Operational Confidence Tiers:
    • HIGH (>= 80%): Direct query execution with high certainty.
    • MEDIUM (60% – 79%): Direct query execution with minor ambiguity.
    • LOW (40% – 59%): Permitted execution with warning annotation.
    • VERY LOW (< 40%) or UNCLEAR: Execution blocked; system politely asks user for clarification.
    """
    story.append(make_code_block(conf_math, styles=styles))
    story.append(Spacer(1, 8))

    story.append(Paragraph("10.3 Pretrained Hugging Face Model Integration", styles['DocH2']))
    story.append(Paragraph(
        "The platform integrates <code>sentence-transformers/all-MiniLM-L6-v2</code> from Hugging Face. "
        "Key model attributes include:<br/>"
        "• <b>Architecture:</b> 6-layer MiniLM transformer with 384 hidden dimensions and 12 attention heads.<br/>"
        "• <b>Parameter Footprint:</b> 22.7 Million parameters (only ~80 MB on disk).<br/>"
        "• <b>Execution Profile:</b> Runs 100% locally on standard laptop CPUs in under 15 milliseconds per query without GPU requirements.<br/>"
        "• <b>License:</b> Permissive Apache 2.0 license.",
        styles['DocBody']
    ))

    story.append(make_callout(
        "<b>Implementation Truth:</b> The Hugging Face <code>all-MiniLM-L6-v2</code> model is <b>actively implemented and operational</b> "
        "for semantic embedding matching and intent classification. Large generative Seq2Seq Text-to-SQL models (e.g. CodeLlama, Defog SQLCoder) "
        "were evaluated but scoped as future work to preserve lightweight local CPU performance.",
        title="VERIFIED IMPLEMENTATION STATUS",
        border_color="#38A169",
        bg_color="#F0FFF4",
        styles=styles
    ))

    story.append(PageBreak())

    # ═══════════════════════════════════════════════════════════════════
    # CHAPTER 11: SQL SAFETY AND DATA VALIDATION
    # ═══════════════════════════════════════════════════════════════════
    story.append(Paragraph("CHAPTER 11: SQL SAFETY AND DATA VALIDATION", styles['DocH1']))
    story.append(HRFlowable(width="100%", thickness=1.5, color=colors.HexColor("#1A365D"), spaceAfter=10))

    story.append(Paragraph("11.1 Read-Only Security Guardrails", styles['DocH2']))
    story.append(Paragraph(
        "To protect the database from malicious attacks or accidental mutation, the system enforces a strict two-stage "
        "security filter on both user inputs and generated SQL. Any occurrence of destructive database manipulation verbs "
        "(<code>INSERT</code>, <code>UPDATE</code>, <code>DELETE</code>, <code>DROP</code>, <code>ALTER</code>, <code>TRUNCATE</code>, "
        "<code>REPLACE</code>, <code>GRANT</code>, <code>REVOKE</code>, <code>EXEC</code>) is blocked instantly before execution.",
        styles['DocBody']
    ))

    story.append(Paragraph("11.2 Pre-Execution Database Availability Validation", styles['DocH2']))
    story.append(Paragraph(
        "A critical innovation in <code>nlq_engine.py</code> is the <code>DBAvailabilityChecker</code>. Before synthesizing SQL, "
        "the engine validates the requested entities against live database records. It rigorously separates six query scenarios:",
        styles['DocBody']
    ))

    story.append(Paragraph(
        "<b>1. Supported Query with Valid Data:</b> SQL generates and executes cleanly.<br/>"
        "<b>2. Country Absent from Dataset:</b> If a user asks about an unrepresented country (such as India for floods), "
        "the engine does NOT return zero. Instead, it displays the exact verified message:<br/>"
        "<i>'Data not available: India is not represented in the available records for this query. Therefore, we cannot provide a reliable flood count for India using the current dataset.'</i><br/>"
        "<b>3. Country Present but Hazard Absent:</b> Explains which hazard categories are actually available for that country.<br/>"
        "<b>4. Unsupported Disaster Type:</b> Explains that wildfires or droughts are not in the current database and lists supported types.<br/>"
        "<b>5. Out-of-Scope Questions:</b> Non-disaster queries (crypto, weather forecasts, sports, politics) are politely rejected.<br/>"
        "<b>6. Ambiguous Questions:</b> Vague inputs (e.g. 'Tell me something interesting') trigger a clarification request.",
        styles['DocBody']
    ))

    story.append(PageBreak())

    # ═══════════════════════════════════════════════════════════════════
    # CHAPTER 12: DUPLICATE RECORD HANDLING
    # ═══════════════════════════════════════════════════════════════════
    story.append(Paragraph("CHAPTER 12: DUPLICATE RECORD HANDLING", styles['DocH1']))
    story.append(HRFlowable(width="100%", thickness=1.5, color=colors.HexColor("#1A365D"), spaceAfter=10))

    story.append(Paragraph("12.1 The Duplicate Hazard in Data Lakehouses", styles['DocH2']))
    story.append(Paragraph(
        "In modern data lakehouses, duplicate records frequently arise from repeated export pipelines, backfilling operations, "
        "or multi-part Parquet file outputs. If a raw file is exported twice, naive wildcard reads "
        "(e.g., <code>read_parquet('**/*.parquet')</code>) will count every disaster event twice, inflating casualty numbers and "
        "economic damage estimates.",
        styles['DocBody']
    ))

    story.append(Paragraph("12.2 Lakehouse Deduplication View (ROW_NUMBER Window Function)", styles['DocH2']))
    story.append(Paragraph(
        "Both <code>app.py</code> and <code>nlq_engine.py</code> resolve this issue by constructing a dynamic deduplication view "
        "in DuckDB using SQL window functions:",
        styles['DocBody']
    ))

    dedup_sql = """
-- Deduplication view active in app.py and nlq_engine.py
CREATE OR REPLACE VIEW disasters AS
SELECT * EXCLUDE (rn) FROM (
    SELECT *, 
           ROW_NUMBER() OVER (PARTITION BY event_id ORDER BY event_id) AS rn
    FROM read_parquet('BDA/lakehouse/gold/disaster_events/**/*.parquet', hive_partitioning=True)
) WHERE rn = 1;
    """
    story.append(make_code_block(dedup_sql, styles=styles))
    story.append(Spacer(1, 8))

    story.append(Paragraph("12.3 Verification of Record Uniqueness", styles['DocH2']))
    story.append(Paragraph(
        "• <b>Primary Key Uniqueness:</b> The underlying SQLite table <code>dim_disaster_core</code> enforces a primary key constraint "
        "on <code>event_id</code>, guaranteeing 0 duplicate primary keys in relational storage.<br/>"
        "• <b>Lakehouse View Verification:</b> DuckDB's deduplication view guarantees that across all 75 Parquet files in the Gold "
        "Lakehouse, exactly <b>246,611 unique disaster events</b> are exposed to the analytical engine.",
        styles['DocBody']
    ))

    story.append(PageBreak())
    return story
