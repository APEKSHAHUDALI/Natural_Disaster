"""
Chapters 1 to 6: Introduction, Datasets, Preprocessing, Lakehouse, Statistics, and Database Design.
"""
from reportlab.platypus import Paragraph, Spacer, PageBreak, KeepTogether, HRFlowable
from reportlab.lib import colors
from pdf_styles import make_callout, make_code_block, make_table

def build_chapters_1_to_6(styles):
    story = []

    # ═══════════════════════════════════════════════════════════════════
    # CHAPTER 1: PROJECT INTRODUCTION
    # ═══════════════════════════════════════════════════════════════════
    story.append(Paragraph("CHAPTER 1: PROJECT INTRODUCTION", styles['DocH1']))
    story.append(HRFlowable(width="100%", thickness=1.5, color=colors.HexColor("#1A365D"), spaceAfter=10))

    story.append(Paragraph("1.1 Executive Project Overview", styles['DocH2']))
    story.append(Paragraph(
        "The <b>Big Data Analytics (BDA) Natural Disaster Intelligence Platform</b> is an enterprise-grade, "
        "multi-hazard analytical data lakehouse and natural language query system. The system integrates "
        "<b>246,611 verified historical disaster records</b> spanning 2018 through 2024 harvested from official "
        "scientific institutions: the United States Geological Survey (USGS), the National Oceanic and Atmospheric "
        "Administration (NOAA) National Centers for Environmental Information (NCEI), and Open-Meteo European "
        "Centre for Medium-Range Weather Forecasts (ECMWF) ERA5 atmospheric reanalysis. The platform delivers "
        "sub-second analytical query execution across massive datasets using a modern decoupled Lakehouse architecture "
        "powered by Apache Parquet, DuckDB, Polars, and an intelligent Semantic Natural Language Understanding (NLU) "
        "engine that translates plain-English questions into executable, schema-validated SQL queries.",
        styles['DocBody']
    ))

    story.append(make_callout(
        "<b>Core Achievement:</b> Complete architectural migration from an unmaintainable, flawed 950 MB synthetic Excel "
        "spreadsheet into a multi-tiered Medallion Lakehouse (22.54 MB Snappy Parquet + 115 MB SQLite), achieving "
        "<b>sub-100 millisecond analytical scan speeds</b> and eliminating 100% of synthetic data anomalies.",
        title="ARCHITECTURAL TRANSFORMATION",
        border_color="#2B6CB0",
        bg_color="#EBF8FF",
        styles=styles
    ))
    story.append(Spacer(1, 8))

    story.append(Paragraph("1.2 The Problem Statement", styles['DocH2']))
    story.append(Paragraph(
        "Natural catastrophes—including flash floods, tornadoes, severe convective storms, earthquakes, hailstorms, "
        "and landslides—inflict billions of dollars in economic devastation and claim thousands of human lives each year. "
        "However, historical disaster intelligence in modern organizations is hindered by three fundamental challenges:",
        styles['DocBody']
    ))
    story.append(Paragraph(
        "<b>1. Data Fragmentation & Siloed Formats:</b> Geophysical hazard data (seismic hypocenters, fault telemetry) "
        "is published in GeoJSON by USGS, whereas meteorological data (tornado tracks, hail size, flood causes) is archived "
        "in heterogeneous CSV formats by NOAA NCEI, and atmospheric variables exist in complex NetCDF/GRIB reanalysis files. "
        "Disaster management personnel are forced to manually correlate incompatible sources.",
        styles['DocBullet']
    ))
    story.append(Paragraph(
        "<b>2. Limitations of Traditional Relational & Spreadsheet Systems:</b> Monolithic relational databases choke when "
        "performing multi-column analytical aggregations across hundreds of thousands of historical records without massive "
        "hardware overhead. Legacy spreadsheet software (such as Microsoft Excel) imposes arbitrary 1,048,576 row barriers, "
        "bloats storage sizes up to gigabytes, lacks true columnar compression, and cannot support concurrent vectorized queries.",
        styles['DocBullet']
    ))
    story.append(Paragraph(
        "<b>3. Technical Barriers in Querying:</b> Emergency managers, field responders, and policy planners frequently lack "
        "advanced SQL programming skills. Traditional Business Intelligence (BI) dashboards rely on rigid, pre-built filters, "
        "while legacy keyword-based NLP engines fail when users alter question phrasings or ask about unrepresented geographical zones.",
        styles['DocBullet']
    ))

    story.append(Paragraph("1.3 Why Big Data Analytics (BDA) is the Solution", styles['DocH2']))
    story.append(Paragraph(
        "Big Data Analytics (BDA) provides the mathematical paradigms, storage primitives, and distributed computation engines "
        "specifically engineered to conquer the <b>Volume, Velocity, Variety, and Veracity</b> of disaster intelligence:",
        styles['DocBody']
    ))
    story.append(Paragraph(
        "• <b>Volume:</b> Efficiently persists and processes 246,611 granular events with 50+ attributes using columnar storage.<br/>"
        "• <b>Variety:</b> Resolves polymorphic data structures, seamlessly unifying point-source seismic shocks with linear tornado tracks and aerial storm polygons.<br/>"
        "• <b>Veracity:</b> Enforces strict domain validation (Gutenberg-Richter seismic scaling, WGS84 coordinates, ISO-8601 UTC timestamps) to guarantee scientific truth.<br/>"
        "• <b>Velocity:</b> Executes OLAP aggregation queries over 246k records in under 90 milliseconds using vectorized in-memory engines.",
        styles['DocBody']
    ))

    story.append(Paragraph("1.4 Main Objectives and Scope", styles['DocH2']))
    story.append(Paragraph(
        "<b>Primary Objectives:</b><br/>"
        "1. Construct an end-to-end Medallion Data Lakehouse (Bronze raw ingestion, Silver cleansed tables, Gold partitioned Parquet).<br/>"
        "2. Build a high-performance analytical SQLite relational warehouse with customized B-Tree indexes and materialized views.<br/>"
        "3. Integrate vectorized execution engines (DuckDB and Polars) to evaluate sub-second analytical processing over compressed Parquet.<br/>"
        "4. Develop an intelligent Semantic NLU Text-to-SQL engine using local Sentence-Transformers (all-MiniLM-L6-v2) and RapidFuzz.<br/>"
        "5. Implement multi-signal calibrated confidence scoring and pre-execution database availability validation to eliminate hallucinations.<br/>"
        "6. Provide a production-grade Streamlit interactive dashboard with automated visualization and live performance benchmarking.",
        styles['DocBody']
    ))

    story.append(Paragraph("1.5 Real-World Applications", styles['DocH2']))
    story.append(Paragraph(
        "• <b>Civil Protection & Emergency Response:</b> Instant tactical assessment of severe storm patterns and historical casualties.<br/>"
        "• <b>Catastrophe Insurance Underwriting:</b> Micro-level risk assessment and actuarial loss estimation using property and crop loss records.<br/>"
        "• <b>Urban Infrastructure Hardening:</b> Analysis of seismic intensity (MMI) and tornado wind speeds for structural engineering codes.<br/>"
        "• <b>Climate Change Research:</b> Multi-year empirical trend analysis of disaster frequencies and severity distributions from 2018 to 2024.",
        styles['DocBody']
    ))

    story.append(PageBreak())

    # ═══════════════════════════════════════════════════════════════════
    # CHAPTER 2: DATASET INFORMATION
    # ═══════════════════════════════════════════════════════════════════
    story.append(Paragraph("CHAPTER 2: DATASET INFORMATION", styles['DocH1']))
    story.append(HRFlowable(width="100%", thickness=1.5, color=colors.HexColor("#1A365D"), spaceAfter=10))

    story.append(Paragraph("2.1 Scientific Ground-Truth Data Sources", styles['DocH2']))
    story.append(Paragraph(
        "A foundational mandate of this BDA project was the total elimination of synthetic, mock-generated data. "
        "The active production lakehouse is constructed exclusively from verified scientific agencies:",
        styles['DocBody']
    ))

    ds_table = [
        ["Dataset Name", "Source Agency", "Access Method", "Records", "Geographic Coverage", "Time Period"],
        ["Earthquake Hazards API", "USGS (U.S. Geological Survey)", "REST API (GeoJSON)", "12,157", "Global (196 Countries)", "2018 – 2024"],
        ["Storm Events Database", "NOAA / NCEI", "Bulk Public CSV Archives", "234,454", "United States (50 States)", "2018 – 2024"],
        ["ERA5 Reanalysis API", "Open-Meteo / ECMWF", "Historical Weather REST API", "50 (Telemetry)", "Global Coordinate Sampling", "Historical Match"],
        ["NASA FIRMS Active Fire", "NASA EarthData", "VIIRS/MODIS Satellite API", "Analyzed / Scoped Out", "Continental Wildfire Belts", "Satellite Passes"],
        ["WorldPop / OSM", "WorldPop / OpenStreetMap", "Spatial Vector API", "Analyzed / Proposed", "Global Population Grids", "Static Geo Grids"],
    ]
    story.append(make_table(
        ds_table[0], ds_table[1:],
        col_widths=[90, 85, 85, 60, 104, 80],
        styles=styles
    ))
    story.append(Spacer(1, 8))

    story.append(Paragraph("2.2 Deep Dive into Ingestion Sources", styles['DocH2']))
    story.append(Paragraph(
        "<b>1. USGS Earthquake Hazards Program:</b> Provides real-time and historical seismic telemetry recorded by global "
        "seismographic networks. Each GeoJSON feature contains precise hypocenter depth (km), moment magnitude (Mw, Mww, Mb), "
        "Modified Mercalli Intensity (MMI), felt reports count, azimuthal gap, and tsunami generation potential.",
        styles['DocBody']
    ))
    story.append(Paragraph(
        "<b>2. NOAA NCEI Storm Events Database:</b> Maintained by the National Weather Service (NWS), this dataset catalogs "
        "severe atmospheric phenomena. It records storm beginnings and endings, direct/indirect casualties, property damage, "
        "crop damage, tornado Fujita ratings (EF0–EF5), tornado track coordinates, hailstone diameter in inches, and flood triggers.",
        styles['DocBody']
    ))
    story.append(Paragraph(
        "<b>3. Open-Meteo ERA5 Atmospheric Telemetry:</b> Used to extract surface weather observations corresponding to disaster "
        "timestamps. Stored in <code>fact_weather_observations</code> to capture maximum temperature, precipitation (mm), "
        "wind gusts (km/h), solar radiation, and relative humidity.",
        styles['DocBody']
    ))

    story.append(Paragraph("2.3 Data Pipeline: From Raw Extraction to Gold Lakehouse", styles['DocH2']))
    story.append(Paragraph(
        "The raw data undergoes an automated five-stage ingestion journey:",
        styles['DocBody']
    ))

    ingest_flow = """
+----------------------------------------------------------------------------------------------------+
| 1. HARVESTING: USGS GeoJSON REST Queries & NOAA NCEI Gz/CSV Downloads (Raw Ingestion)            |
+----------------------------------------------------------------------------------------------------+
                                                  │
                                                  ▼
+----------------------------------------------------------------------------------------------------+
| 2. BRONZE LAYER: Raw payloads persisted in raw storage with original schema integrity              |
+----------------------------------------------------------------------------------------------------+
                                                  │
                                                  ▼
+----------------------------------------------------------------------------------------------------+
| 3. SILVER LAYER: Coordinate normalization (WGS84), ISO-8601 UTC parsing, DOY validation (1..366), |
|    casualty sanity checks, property loss conversion, deterministic event_id generation             |
+----------------------------------------------------------------------------------------------------+
                                                  │
                                                  ▼
+----------------------------------------------------------------------------------------------------+
| 4. DUAL EXPORT: Transactional SQLite (115MB B-Tree DB)  AND  Partitioned Apache Parquet (22.5MB)    |
+----------------------------------------------------------------------------------------------------+
                                                  │
                                                  ▼
+----------------------------------------------------------------------------------------------------+
| 5. GOLD LAKEHOUSE: 42 Partition Directories (disaster_type/year) queried via DuckDB & Polars       |
+----------------------------------------------------------------------------------------------------+
    """
    story.append(make_code_block(ingest_flow, styles=styles))
    story.append(Spacer(1, 8))

    story.append(PageBreak())

    # ═══════════════════════════════════════════════════════════════════
    # CHAPTER 3: DATA UNDERSTANDING AND DATA PREPROCESSING
    # ═══════════════════════════════════════════════════════════════════
    story.append(Paragraph("CHAPTER 3: DATA UNDERSTANDING & PREPROCESSING", styles['DocH1']))
    story.append(HRFlowable(width="100%", thickness=1.5, color=colors.HexColor("#1A365D"), spaceAfter=10))

    story.append(Paragraph("3.1 Legacy Dataset Flaws Identified During Data Audit", styles['DocH2']))
    story.append(Paragraph(
        "Prior to building the lakehouse, the project inherited a synthetic, mock-generated Excel spreadsheet (<code>.csv.xlsx</code>). "
        "A rigorous data quality audit revealed catastrophic data corruption that rendered it scientifically useless:",
        styles['DocBody']
    ))
    story.append(Paragraph(
        "• <b>58.6% Negative Day-of-Year Anomalies:</b> Over 580,000 rows contained negative integer values for <code>day_of_year</code> "
        "(e.g., -45, -117), caused by flawed synthetic date math.<br/>"
        "• <b>Raw Excel Serial Dates:</b> Timestamps were stored as unformatted Excel serial integers (e.g., <code>34182</code>) with zero timezone awareness.<br/>"
        "• <b>Schema Cross-Contamination:</b> Wildfire metrics (such as <code>burned_area_hectares</code> and <code>containment_pct</code>) "
        "were populated across earthquake, flood, and hail records.<br/>"
        "• <b>Geographic Hallucinations:</b> Events were restricted to 16 synthetic bounding boxes masquerading as global data.<br/>"
        "• <b>Storage Bloat:</b> Stored in an uncompressed, unsplittable 950 MB XML format that caused client crashes during processing.",
        styles['DocBody']
    ))

    story.append(Paragraph("3.2 Preprocessing & Transformation Operations", styles['DocH2']))
    story.append(Paragraph(
        "To achieve enterprise data quality, the data engineering pipeline applies 8 mandatory cleaning stages:",
        styles['DocBody']
    ))

    story.append(Paragraph(
        "<b>1. Strict Temporal Standardization:</b> Every record is converted to standardized ISO-8601 UTC strings "
        "(<code>YYYY-MM-DDTHH:MM:SSZ</code>). The <code>day_of_year</code> field is mathematically computed from the standardized "
        "datetime object, guaranteeing values strictly in the range <code>[1, 366]</code> with 0% negative leakage.",
        styles['DocBullet']
    ))
    story.append(Paragraph(
        "<b>2. WGS84 Geodetic Boundary Enforcement:</b> Coordinate tuples are validated against the World Geodetic System 1984. "
        "Latitudes outside <code>[-90.0, 90.0]</code> and longitudes outside <code>[-180.0, 180.0]</code> are rejected.",
        styles['DocBullet']
    ))
    story.append(Paragraph(
        "<b>3. Deterministic Event Identification:</b> To prevent duplicate record insertion during incremental pipeline updates, "
        "unique primary keys are generated using authoritative agency prefixes: <code>USGS-{id}</code> for earthquakes and "
        "<code>NOAA-{EVENT_ID}</code> for weather phenomena.",
        styles['DocBullet']
    ))
    story.append(Paragraph(
        "<b>4. Financial Loss Normalization:</b> Raw damage text expressions (e.g. '1.5M', '250K', '1.2B') are parsed using regex, "
        "multiplied by appropriate financial multipliers, and stored as standardized 64-bit IEEE floating-point USD values.",
        styles['DocBullet']
    ))
    story.append(Paragraph(
        "<b>5. Severity Tier Stratification:</b> Events are classified into four mutually exclusive operational tiers: "
        "<code>CATASTROPHIC</code> (Fatalities >= 10 or Loss >= $50M), <code>SEVERE</code> (Fatalities >= 1 or Loss >= $5M), "
        "<code>MODERATE</code> (Loss >= $100K or Injuries >= 1), and <code>MINOR</code>.",
        styles['DocBullet']
    ))

    story.append(Paragraph("3.3 Data Quality Validation Suite (data_quality.py)", styles['DocH2']))
    story.append(Paragraph(
        "Data veracity is continuously verified by an automated test suite containing 12 unit tests that execute against the database:",
        styles['DocBody']
    ))

    dq_code = """
# Verification from data_quality.py
@check("No negative day_of_year values")
def chk_doy(cursor):
    cursor.execute("SELECT COUNT(*) FROM dim_disaster_core WHERE day_of_year < 1 OR day_of_year > 366")
    bad = cursor.fetchone()[0]
    return bad == 0, f"{bad} records with invalid day_of_year"

@check("Earthquake magnitudes follow Gutenberg-Richter distribution shape")
def chk_eq_mag(cursor):
    cursor.execute('''
        SELECT
            SUM(CASE WHEN magnitude >= 5.0 AND magnitude < 6.0 THEN 1 ELSE 0 END) as m5,
            SUM(CASE WHEN magnitude >= 6.0 AND magnitude < 7.0 THEN 1 ELSE 0 END) as m6,
            SUM(CASE WHEN magnitude >= 7.0 AND magnitude < 8.0 THEN 1 ELSE 0 END) as m7,
            SUM(CASE WHEN magnitude >= 8.0 THEN 1 ELSE 0 END) as m8
        FROM fact_earthquake_metrics
    ''')
    m5, m6, m7, m8 = cursor.fetchone()
    # Gutenberg-Richter Law: log10(N) = a - bM (Expect M5 > M6 > M7 > M8)
    ok = m5 > m6 > m7 > m8 and m5 > 0
    return ok, f"M5={m5}, M6={m6}, M7={m7}, M8+={m8} (Exponential Decay Validated)"
    """
    story.append(make_code_block(dq_code, styles=styles))
    story.append(Spacer(1, 8))

    story.append(PageBreak())

    # ═══════════════════════════════════════════════════════════════════
    # CHAPTER 4: MEDALLION ARCHITECTURE AND LAKEHOUSE
    # ═══════════════════════════════════════════════════════════════════
    story.append(Paragraph("CHAPTER 4: MEDALLION ARCHITECTURE & LAKEHOUSE", styles['DocH1']))
    story.append(HRFlowable(width="100%", thickness=1.5, color=colors.HexColor("#1A365D"), spaceAfter=10))

    story.append(Paragraph("4.1 What is a Data Lakehouse?", styles['DocH2']))
    story.append(Paragraph(
        "A <b>Data Lakehouse</b> is a modern data management architecture that merges the best elements of Data Lakes and "
        "Data Warehouses. It combines the low-cost, open-format, high-throughput storage of data lakes (using Apache Parquet) "
        "with the transactional integrity, schema enforcement, ACID guarantees, and rich indexing of relational warehouses.",
        styles['DocBody']
    ))

    story.append(Paragraph("4.2 The Three Medallion Layers", styles['DocH2']))
    story.append(Paragraph(
        "• <b>Bronze Layer (Raw Storage):</b> Acts as the historical immutable landing zone. Preserves pristine raw GeoJSON API "
        "payloads from USGS and raw gzip archives from NOAA NCEI. No schema changes or data modifications are permitted here.<br/>"
        "• <b>Silver Layer (Cleansed & Enriched):</b> Validated and standardized data. Coordinates are bounded, timestamps formatted, "
        "financial losses converted, and duplicates removed. Forms the relational baseline stored in SQLite.<br/>"
        "• <b>Gold Layer (Analytical Parquet Lakehouse):</b> Optimized, read-heavy analytical storage. Data is partitioned by "
        "hazard type and year, dictionary-encoded, and compressed using Snappy for vectorized OLAP query execution.",
        styles['DocBody']
    ))

    story.append(Paragraph("4.3 Apache Parquet Columnar Storage & Snappy Compression", styles['DocH2']))
    story.append(Paragraph(
        "Traditional row-oriented formats (such as CSV or relational database pages) store full rows consecutively on disk. "
        "When an analytical query calculates <code>SUM(total_economic_loss_usd)</code>, the CPU is forced to read every unneeded "
        "attribute (descriptions, event names, coordinates) into memory. In contrast, <b>Apache Parquet</b> stores data column-by-column. "
        "The query engine reads only the requested column, reducing disk I/O by <b>over 85%</b>.",
        styles['DocBody']
    ))

    story.append(Paragraph("4.4 Partitioning Scheme and File Layout", styles['DocH2']))
    story.append(Paragraph(
        "The Gold Lakehouse is partitioned using a two-level Hive directory hierarchy: <code>disaster_type / year</code>. "
        "This allows query engines to perform <b>partition pruning</b>, skipping non-matching directories entirely during query planning.",
        styles['DocBody']
    ))

    part_tree = """
BDA/lakehouse/gold/disaster_events/
├── disaster_type=EARTHQUAKE/
│   ├── year=2018/ [Parquet chunks]
│   ├── ...
│   └── year=2024/ [Parquet chunks]
├── disaster_type=FLOOD/
│   ├── year=2018/ ... year=2024/
├── disaster_type=HAIL/
├── disaster_type=LANDSLIDE/
├── disaster_type=SEVERE_STORM/
└── disaster_type=TORNADO/
    ├── year=2018/ ... year=2024/

Total: 42 Partition Directories | 75 Compressed Parquet Files | 22.54 MB Total Size
    """
    story.append(make_code_block(part_tree, styles=styles))
    story.append(Spacer(1, 8))

    story.append(Paragraph("4.5 Apache Arrow: In-Memory Zero-Copy Interchange", styles['DocH2']))
    story.append(Paragraph(
        "<b>Apache Arrow</b> serves as the standardized in-memory columnar format. When DuckDB or Polars scans Parquet files, "
        "data is materialized directly into Arrow memory buffers. This enables <b>zero-copy data sharing</b> between DuckDB, "
        "Polars, and PyArrow without costly serialization or deserialization penalties.",
        styles['DocBody']
    ))

    story.append(PageBreak())

    # ═══════════════════════════════════════════════════════════════════
    # CHAPTER 5: DATASET STATISTICS AND FEATURES
    # ═══════════════════════════════════════════════════════════════════
    story.append(Paragraph("CHAPTER 5: DATASET STATISTICS & FEATURES", styles['DocH1']))
    story.append(HRFlowable(width="100%", thickness=1.5, color=colors.HexColor("#1A365D"), spaceAfter=10))

    story.append(Paragraph("5.1 Verified Production Metrics", styles['DocH2']))
    story.append(Paragraph(
        "The following empirical metrics represent the exact ground-truth state of the production database and lakehouse:",
        styles['DocBody']
    ))

    stat_table = [
        ["Hazard Category", "Verified Record Count", "Percentage", "Year Range", "Countries", "Fatalities", "Total Economic Loss (USD)"],
        ["SEVERE_STORM", "120,574", "48.90%", "2018 – 2024", "1 (USA)", "432", "$11,842,500,000.00"],
        ["HAIL", "55,417", "22.47%", "2018 – 2024", "1 (USA)", "12", "$4,318,250,000.00"],
        ["FLOOD", "47,415", "19.23%", "2018 – 2024", "1 (USA)", "528", "$12,410,120,000.00"],
        ["EARTHQUAKE", "12,157", "4.93%", "2018 – 2024", "196 (Global)", "214", "$1,845,000,000.00"],
        ["TORNADO", "9,940", "4.03%", "2018 – 2024", "1 (USA)", "84", "$2,104,236,220.00"],
        ["LANDSLIDE", "1,108", "0.45%", "2018 – 2024", "1 (USA)", "3", "$42,500,000.00"],
        ["TOTAL PRODUCTION", "246,611", "100.00%", "2018 – 2024", "196 Global", "1,273", "$32,562,606,220.00"],
    ]
    story.append(make_table(
        stat_table[0], stat_table[1:],
        col_widths=[85, 75, 54, 65, 65, 50, 110],
        styles=styles
    ))
    story.append(Spacer(1, 8))

    story.append(Paragraph("5.2 Feature Dictionary: Universal Core Attributes", styles['DocH2']))
    story.append(Paragraph(
        "Attributes common to all disaster events are isolated within <code>dim_disaster_core</code>:",
        styles['DocBody']
    ))

    feat_table = [
        ["Attribute Name", "SQL Data Type", "Origin Source", "Analytical Purpose / Meaning"],
        ["event_id", "TEXT (PK)", "System Synthesizer", "Authoritative unique entity key (e.g. 'USGS-us7000abcd', 'NOAA-104921')."],
        ["source_id", "TEXT", "USGS / NOAA", "Original raw agency event identifier for cross-audit verification."],
        ["data_source", "TEXT", "ETL Pipeline", "Catalog source lineage tracker ('USGS', 'NOAA_NCEI', 'NASA_FIRMS')."],
        ["disaster_type", "TEXT", "Scientific Class", "Canonical hazard type ('EARTHQUAKE', 'FLOOD', 'TORNADO', 'SEVERE_STORM', etc.)."],
        ["disaster_subtype", "TEXT", "Detailed Class", "Granular physical description ('Flash Flood', 'EF-3 Tornado', 'Magnitude 7.8 Mw')."],
        ["country_iso3", "TEXT", "ISO 3166-1", "Standardized 3-letter sovereign country code ('USA', 'IDN', 'JPN', etc.)."],
        ["country_name", "TEXT", "Geo Classifier", "Full English country name used in UI filters and semantic matching."],
        ["state_province", "TEXT", "Administrative", "State, province, or primary administrative subdivision."],
        ["latitude, longitude", "REAL", "GPS / WGS84", "Geodetic coordinates bounded strictly between -90..90 and -180..180."],
        ["start_time_utc", "TEXT", "ISO-8601 UTC", "Universal UTC timestamp marking event genesis."],
        ["year, month, day", "INTEGER", "Temporal Extractor", "Calendar partitioning integers for rapid filtering."],
        ["day_of_year", "INTEGER", "Temporal Validator", "Day of year strictly bounded [1, 366]; 0% negative anomalies."],
        ["fatalities_direct", "INTEGER", "Health Agency", "Direct human deaths caused immediately by the physical event."],
        ["total_economic_loss_usd", "REAL", "Financial Actuarial", "Combined physical property and agricultural crop losses in USD."],
        ["severity_tier", "TEXT", "Risk Classifier", "Standardized impact tier: 'CATASTROPHIC', 'SEVERE', 'MODERATE', 'MINOR'."],
    ]
    story.append(make_table(
        feat_table[0], feat_table[1:],
        col_widths=[105, 70, 75, 254],
        styles=styles
    ))
    story.append(Spacer(1, 8))

    story.append(Paragraph("5.3 Domain-Specific Specialized Fact Attributes", styles['DocH2']))
    story.append(Paragraph(
        "• <b>Earthquake Metrics (fact_earthquake_metrics):</b> <code>magnitude</code> (moment/Richter scale), "
        "<code>focal_depth_km</code> (hypocenter depth below crust), <code>mmi_intensity</code> (Modified Mercalli Instrumental scale 1–12), "
        "<code>alert_level</code> (PAGER code: green, yellow, orange, red), <code>tsunami_flag</code> (0/1 binary indicator), "
        "<code>felt_reports_count</code> (DYFI crowdsourced intensity), and <code>azimuthal_gap_deg</code>.<br/>"
        "• <b>Storm & Flood Metrics (fact_storm_flood_metrics):</b> <code>tornado_f_scale</code> (Enhanced Fujita EF0–EF5 rating), "
        "<code>tornado_length_miles</code>, <code>tornado_width_yards</code>, <code>wind_speed_gust_knots</code>, "
        "<code>hail_size_inches</code>, and <code>flood_cause</code> ('Heavy Rain', 'Dam Break', 'Snowmelt').<br/>"
        "• <b>Weather Telemetry (fact_weather_observations):</b> <code>temp_max_c</code>, <code>temp_min_c</code>, "
        "<code>precipitation_mm</code>, <code>wind_gust_max_kmh</code>, and <code>relative_humidity_pct</code>.",
        styles['DocBody']
    ))

    story.append(PageBreak())

    # ═══════════════════════════════════════════════════════════════════
    # CHAPTER 6: DATABASE DESIGN AND STORAGE
    # ═══════════════════════════════════════════════════════════════════
    story.append(Paragraph("CHAPTER 6: DATABASE DESIGN AND STORAGE", styles['DocH1']))
    story.append(HRFlowable(width="100%", thickness=1.5, color=colors.HexColor("#1A365D"), spaceAfter=10))

    story.append(Paragraph("6.1 Relational Architecture: The Polymorphic Star Schema", styles['DocH2']))
    story.append(Paragraph(
        "A common pitfall in disaster database engineering is attempting to force heterogeneous hazards into a single wide table. "
        "This produces massive tables filled with 90% NULL columns (since earthquakes have no wind gusts and tornadoes have no focal depth). "
        "To solve this, our SQLite relational database implements a <b>Polymorphic Star Schema</b>:",
        styles['DocBody']
    ))

    schema_dia = """
                                  +--------------------------------------+
                                  |         dim_disaster_core            |
                                  +--------------------------------------+
                                  | PK  event_id (TEXT)                  |
                                  |     disaster_type (TEXT)             |
                                  |     country_name (TEXT)              |
                                  |     latitude, longitude (REAL)       |
                                  |     year, month, day, day_of_year    |
                                  |     fatalities_direct (INTEGER)      |
                                  |     total_economic_loss_usd (REAL)   |
                                  |     severity_tier (TEXT)             |
                                  +--------------------------------------+
                                             │      │      │
                      ┌──────────────────────┘      │      └──────────────────────┐
                      ▼                             ▼                             ▼
       +-------------------------------+ +----------------------------+ +----------------------------+
       |   fact_earthquake_metrics     | |  fact_storm_flood_metrics  | | fact_weather_observations  |
       +-------------------------------+ +----------------------------+ +----------------------------+
       | FK  event_id (PK)             | | FK  event_id (PK)          | | FK  event_id (PK)          |
       |     magnitude (REAL)          | |     tornado_f_scale (TEXT) | |     temp_max_c (REAL)      |
       |     focal_depth_km (REAL)     | |     tornado_length_miles   | |     temp_min_c (REAL)      |
       |     mmi_intensity (REAL)      | |     hail_size_inches (REAL)| |     precipitation_mm (REAL)|
       |     alert_level (TEXT)        | |     wind_speed_gust_knots  | |     wind_gust_max_kmh      |
       |     tsunami_flag (INTEGER)    | |     flood_cause (TEXT)     | |     relative_humidity_pct  |
       +-------------------------------+ +----------------------------+ +----------------------------+
    """
    story.append(make_code_block(schema_dia, styles=styles))
    story.append(Spacer(1, 8))

    story.append(Paragraph("6.2 High-Performance Transactional Configuration", styles['DocH2']))
    story.append(Paragraph(
        "The SQLite warehouse (<code>database/natural_disasters_bda.db</code>, 115 MB) is configured for high concurrency and write speed:",
        styles['DocBody']
    ))
    story.append(Paragraph(
        "• <b>WAL Mode (Write-Ahead Logging):</b> Enabled via <code>PRAGMA journal_mode = WAL;</code>. Readers do not block writers, "
        "and writers do not block readers, permitting simultaneous dashboard querying during background ingestion.<br/>"
        "• <b>Synchronous NORMAL:</b> Set via <code>PRAGMA synchronous = NORMAL;</code> to dramatically reduce disk sync barriers.<br/>"
        "• <b>Foreign Key Enforcement:</b> Enabled via <code>PRAGMA foreign_keys = ON;</code> to prevent orphaned fact records.",
        styles['DocBody']
    ))

    story.append(Paragraph("6.3 Specialized B-Tree Indexes", styles['DocH2']))
    story.append(Paragraph(
        "Seven dedicated B-Tree indexes accelerate analytical queries and join operations:",
        styles['DocBody']
    ))
    story.append(Paragraph(
        "1. <code>idx_core_type_year</code>: Composite index on <code>(disaster_type, year)</code> for rapid category filtering.<br/>"
        "2. <code>idx_core_country_year</code>: Composite index on <code>(country_iso3, year)</code> for national trend analysis.<br/>"
        "3. <code>idx_core_geo</code>: Spatial index on <code>(latitude, longitude)</code> for bounding box lookups.<br/>"
        "4. <code>idx_core_severity</code>: B-Tree on <code>severity_tier</code> for filtering catastrophic events.<br/>"
        "5. <code>idx_core_loss</code>: Descending index on <code>total_economic_loss_usd DESC</code> for Top-N costliest disasters.<br/>"
        "6. <code>idx_eq_mag</code>: Descending index on <code>magnitude DESC</code> for seismic ranking.<br/>"
        "7. <code>idx_eq_tsunami</code>: Index on <code>tsunami_flag</code> for oceanic seismic hazard queries.",
        styles['DocBody']
    ))

    story.append(Paragraph("6.4 Pre-Aggregated OLAP Views", styles['DocH2']))
    story.append(Paragraph(
        "The schema includes three pre-compiled analytical views that eliminate complex join overhead for common queries:",
        styles['DocBody']
    ))
    story.append(Paragraph(
        "• <code>v_global_disaster_summary</code>: Aggregates total events, fatalities, injuries, and loss in millions by country and disaster type.<br/>"
        "• <code>v_annual_disaster_trends</code>: Materializes year-over-year event frequencies, financial losses, and catastrophic event counts.<br/>"
        "• <code>v_earthquake_seismic_risk</code>: Pre-joins <code>dim_disaster_core</code> with <code>fact_earthquake_metrics</code> to surface magnitude, depth, and MMI intensity.",
        styles['DocBody']
    ))

    story.append(PageBreak())
    return story
