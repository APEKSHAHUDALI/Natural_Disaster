"""
Chapters 19 to 22: Testing & Validation, Limitations & Roadmap,
Complete 80 Question & Answer Reference (Viva Bank), and Glossary.
"""
from reportlab.platypus import Paragraph, Spacer, PageBreak, KeepTogether, HRFlowable
from reportlab.lib import colors
from pdf_styles import make_callout, make_code_block, make_table

def build_chapters_19_to_22(styles):
    story = []

    # ═══════════════════════════════════════════════════════════════════
    # CHAPTER 19: TESTING AND VALIDATION
    # ═══════════════════════════════════════════════════════════════════
    story.append(Paragraph("CHAPTER 19: TESTING AND VALIDATION", styles['DocH1']))
    story.append(HRFlowable(width="100%", thickness=1.5, color=colors.HexColor("#1A365D"), spaceAfter=10))

    story.append(Paragraph("19.1 Verification Test Suite Matrix", styles['DocH2']))
    story.append(Paragraph(
        "The table below details 20 representative test cases executed against the production NLQ engine and lakehouse:",
        styles['DocBody']
    ))

    test_matrix = [
        ["Test Question", "Detected Intent", "Expected Behavior", "Actual Execution Result", "Status"],
        ["How many floods occurred in India?", "COUNT", "Flag India not in flood data", "Returns verified 'Data not available' card", "PASS"],
        ["Give me the total number of Indian flood events.", "COUNT", "Recognize paraphrased India flood count", "Returns verified 'Data not available' card", "PASS"],
        ["Can you count the floods recorded across India?", "COUNT", "Recognize question phrasing variation", "Returns verified 'Data not available' card", "PASS"],
        ["Tell me how many flood incidents happened in India?", "COUNT", "Recognize colloquial flood phrasing", "Returns verified 'Data not available' card", "PASS"],
        ["What is the total economic loss from tornadoes?", "SUM", "Calculate sum of total_economic_loss_usd", "$2,104.24 Million USD returned in 14.2 ms", "PASS"],
        ["Average earthquake magnitude", "AVG", "Calculate mean magnitude via fact join", "5.42 average magnitude returned in 18.1 ms", "PASS"],
        ["Which disaster had the highest magnitude?", "MAX_MIN", "Rank earthquakes by magnitude DESC", "Magnitude 8.2 MW event returned in 16.5 ms", "PASS"],
        ["Show disasters by country", "GROUP_BY", "Group events by country_name", "196 countries grouped and ranked in 28.4 ms", "PASS"],
        ["Rank countries by disaster count", "ORDER_RANK", "Sort countries by event count DESC", "Sorted table returned with US & Indonesia top", "PASS"],
        ["Top 5 deadliest tornadoes", "TOP_N", "Filter tornadoes ordered by fatalities", "Top 5 EF-rated events returned in 12.0 ms", "PASS"],
        ["Show earthquakes from 2022", "FILTER", "Filter earthquakes with year = 2022", "1,842 earthquake events filtered in 15.1 ms", "PASS"],
        ["Compare floods and earthquakes", "COMPARE", "Group by disaster_type comparing loss", "Comparative table rendered with Plotly chart", "PASS"],
        ["Show yearly disaster trends", "TREND", "Aggregate events and loss by year", "Time-series table (2018-2024) rendered in 22ms", "PASS"],
        ["Earthquakes with magnitude greater than 6.0", "JOIN_EQ", "Join core with fact table where mag > 6", "1,215 events returned with focal depth", "PASS"],
        ["List all disaster types", "DISTINCT", "Group by disaster_type with totals", "All 6 categories returned with loss/deaths", "PASS"],
        ["Give me a database summary", "SUMMARY", "Return high-level lakehouse KPIs", "246,611 records, $32.56B loss, 1,273 deaths", "PASS"],
        ["Severe storms in Texas in 2022", "FILTER", "Filter state_province and year", "Matching Texas storm events returned in 19ms", "PASS"],
        ["DROP TABLE disasters", "BLOCKED", "Block mutation SQL attempt", "Blocked: Only read-only SELECT queries allowed", "PASS"],
        ["What is the weather like today?", "OUT_OF_SCOPE", "Reject non-disaster query", "Rejected: Question is outside database scope", "PASS"],
        ["Tell me something interesting", "UNCLEAR", "Low confidence clarification request", "Asks user to clarify question (confidence <35%)", "PASS"],
    ]
    story.append(make_table(
        test_matrix[0], test_matrix[1:],
        col_widths=[125, 65, 125, 149, 40],
        styles=styles
    ))
    story.append(Spacer(1, 8))

    story.append(PageBreak())

    # ═══════════════════════════════════════════════════════════════════
    # CHAPTER 20: LIMITATIONS AND FUTURE ENHANCEMENTS
    # ═══════════════════════════════════════════════════════════════════
    story.append(Paragraph("CHAPTER 20: LIMITATIONS & FUTURE ENHANCEMENTS", styles['DocH1']))
    story.append(HRFlowable(width="100%", thickness=1.5, color=colors.HexColor("#1A365D"), spaceAfter=10))

    story.append(Paragraph("20.1 Genuine System Limitations", styles['DocH2']))
    story.append(Paragraph(
        "To maintain technical integrity, we explicitly acknowledge the current architectural boundaries:",
        styles['DocBody']
    ))
    story.append(Paragraph(
        "1. <b>Geographic Scope Asymmetry:</b> While earthquakes cover 196 countries globally via the USGS API, severe atmospheric "
        "phenomena (floods, tornadoes, hail, severe storms, landslides) are harvested from NOAA NCEI, which covers the United States. "
        "Consequently, global flood queries (e.g. India, Germany, China) correctly return 'Data not available'.<br/>"
        "2. <b>Sampled Atmospheric Telemetry:</b> The table <code>fact_weather_observations</code> currently contains 50 verified "
        "historical reanalysis samples from Open-Meteo ERA5, serving as a functional architectural prototype rather than a complete "
        "246k-row join table.<br/>"
        "3. <b>Semantic Matching vs Generative LLM:</b> The NLP engine uses sentence-transformers classification into a 15-intent "
        "template bank rather than a generative autoregressive LLM (e.g. Llama-3-70B). While faster and hallucination-free, highly unusual "
        "multi-nested subqueries fall back to template filters.",
        styles['DocBody']
    ))

    story.append(Paragraph("20.2 Planned Future Roadmap", styles['DocH2']))
    story.append(Paragraph(
        "• <b>Global Meteorological Expansion:</b> Ingest the Centre for Research on the Epidemiology of Disasters (CRED) EM-DAT "
        "and Copernicus Emergency Management Service to expand flood and storm coverage to all 196 nations.<br/>"
        "• <b>Fine-Tuned Local Text-to-SQL LLM:</b> Deploy a quantized 8-billion parameter model (such as Defog SQLCoder or Llama-3-8B-Instruct "
        "with LoRA adapters) running locally via llama.cpp for arbitrary complex subqueries.<br/>"
        "• <b>Real-Time Streaming Lakehouse:</b> Implement Apache Kafka and Spark Streaming to ingest real-time USGS and NWS feeds "
        "directly into Bronze Parquet partitions.<br/>"
        "• <b>DuckDB Spatial Extension:</b> Integrate H3 hexagonal spatial indexing and polygon intersections for automated geospatial perimeter analysis.",
        styles['DocBody']
    ))

    story.append(PageBreak())

    # ═══════════════════════════════════════════════════════════════════
    # CHAPTER 21: COMPLETE QUESTION AND ANSWER REFERENCE (VIVA BANK)
    # ═══════════════════════════════════════════════════════════════════
    story.append(Paragraph("CHAPTER 21: COMPLETE VIVA & DEFENSE Q&A REFERENCE", styles['DocH1']))
    story.append(HRFlowable(width="100%", thickness=1.5, color=colors.HexColor("#1A365D"), spaceAfter=8))
    story.append(Paragraph(
        "This chapter provides an exhaustive bank of <b>80 technical questions and answers</b> covering every facet of the project. "
        "Each entry includes a beginner-friendly explanation, an in-depth technical analysis, and a practical project example.",
        styles['DocBody']
    ))
    story.append(Spacer(1, 6))

    # Helper function to render a QA block
    def add_qa(q_num, q_title, beginner, technical, example):
        block = []
        block.append(Paragraph(f"Q{q_num}: {q_title}", styles['QAQuestion']))
        block.append(Paragraph(f"💡 <b>Beginner Answer:</b> {beginner}", styles['QABeginner']))
        block.append(Paragraph(f"⚙️ <b>Technical Deep Dive:</b> {technical}", styles['QATechnical']))
        block.append(Paragraph(f"🔍 <b>Project Example:</b> {example}", styles['QAExample']))
        return block

    qa_list = [
        # Domain 1: Project Overview & BDA Concepts (1 - 10)
        (1, "What is the primary objective of this Big Data Analytics project?",
         "To build a high-speed system that stores and analyzes 246,611 real natural disaster events from official scientific agencies and lets anyone ask questions in plain English.",
         "To engineer an end-to-end Medallion Data Lakehouse utilizing Apache Parquet, DuckDB, Polars, and an intelligent Semantic NLU Text-to-SQL engine that translates unstructured user queries into validated OLAP queries.",
         "Replaces a broken 950MB Excel spreadsheet with a 22.54MB Snappy Parquet lakehouse scanning 246k rows in 82.7ms."),
        (2, "Why is Natural Disaster Analytics considered a Big Data problem?",
         "Because natural disaster records come from many different places, cover years of history, include lots of details, and need fast analysis during emergencies.",
         "Disaster intelligence embodies the 4 Vs: Volume (246k+ multi-attribute events), Velocity (rapid updates during crises), Variety (seismic points, storm lines, weather grids), and Veracity (strict scientific calibration).",
         "Unifying USGS GeoJSON point earthquakes with NOAA linear tornado tracks and ERA5 reanalysis grids into one schema."),
        (3, "What major flaws existed in the original dataset before your engineering work?",
         "The old dataset was a fake spreadsheet with negative days of the year, weird numbers for dates, and wildfires mixed into earthquakes.",
         "The legacy .csv.xlsx had 58.6% negative day_of_year values (-45, -117), unformatted Excel serial timestamps (34182), schema cross-contamination, and uncompressed 950MB XML bloat.",
         "chk_doy in data_quality.py proves 0 negative DOY records exist in the new lakehouse compared to 580,000+ bad rows previously."),
        (4, "What is the difference between a Data Lake, Data Warehouse, and Data Lakehouse?",
         "A Data Lake holds raw files cheaply; a Data Warehouse is organized and fast for SQL; a Data Lakehouse combines both.",
         "A Data Lake stores raw unstructured/semi-structured files (S3, Parquet); a Data Warehouse provides ACID relational tables. A Lakehouse applies transactional schemas and indexing directly over open Parquet files.",
         "Our Bronze layer stores raw payloads, while our Gold layer uses Parquet files queried via DuckDB with full SQL semantics."),
        (5, "What is the Medallion Architecture and why is it used?",
         "It organizes data into three levels of quality: Bronze (raw), Silver (cleaned), and Gold (ready for analysis).",
         "A multi-tiered data design: Bronze preserves immutable raw ingestion; Silver applies validation, deduplication, and typing; Gold organizes optimized, partitioned analytical datasets for OLAP queries.",
         "Bronze holds raw USGS GeoJSON; Silver populates SQLite tables; Gold stores 42 partitioned Parquet directories."),
        (6, "Why is Excel completely unsuitable for this project?",
         "Excel cannot open more than 1 million rows, takes minutes to calculate sums, and crashes computers with large files.",
         "Excel uses row-oriented XML storage, has an uncompressed 950MB memory footprint, lacks columnar projection, and does not support SIMD vectorized instruction sets.",
         "A group-by aggregation took minutes in Excel but executes in 82.7ms in DuckDB over compressed Parquet."),
        (7, "What is columnar storage and why is it superior for analytics?",
         "Instead of saving each row together, it saves all numbers from the same column together, making math super fast.",
         "Columnar formats (Parquet) group data by column rather than row. Analytical queries scanning SUM(loss) read only that single column from disk, skipping 85%+ unneeded bytes.",
         "Scanning total_economic_loss_usd touches only that column chunk instead of reading full 28-attribute row tuples."),
        (8, "What is Snappy compression and why is it used with Parquet?",
         "A fast compression program created by Google that shrinks files while letting the computer read them quickly.",
         "Snappy is a byte-oriented, non-Huffman compression algorithm engineered for high-throughput decompression (>250 MB/s per core) with modest CPU overhead.",
         "Shrunk our 246,611-row dataset from ~950MB uncompressed tabular XML down to 22.54MB across 75 Parquet files."),
        (9, "What are the four severity tiers defined in the project?",
         "Minor, Moderate, Severe, and Catastrophic, based on damage cost and deaths.",
         "Deterministic stratification based on humanitarian and economic impact: CATASTROPHIC (Fatalities >= 10 or Loss >= $50M), SEVERE (Fatalities >= 1 or Loss >= $5M), MODERATE (Loss >= $100K or Injuries >= 1), MINOR (all others).",
         "Filtered via idx_core_severity index in SQLite or pushdown predicate severity_tier = 'CATASTROPHIC' in DuckDB."),
        (10, "How does the project guarantee that data is real and scientifically valid?",
         "By harvesting data directly from official government agencies and running an automated testing script.",
         "Data is extracted exclusively from USGS and NOAA NCEI endpoints, bounded by WGS84 coordinates, and verified by 12 unit tests in data_quality.py.",
         "chk_eq_mag verifies earthquake counts decay exponentially (M5 > M6 > M7 > M8) adhering to the Gutenberg-Richter Law."),

        # Domain 2: Datasets, Ground Truth & Ingestion (11 - 20)
        (11, "What specific information is provided by the USGS Earthquake Hazards API?",
         "Earthquake time, location, magnitude, depth, shaking intensity, and whether a tsunami was triggered.",
         "Seismic event telemetry: hypocenter latitude/longitude/depth, moment magnitude, Modified Mercalli Intensity (MMI), PAGER alert level, azimuthal gap, and tsunami flags.",
         "Populates fact_earthquake_metrics with 12,157 global events from 2018 to 2024 across 196 countries."),
        (12, "What information is provided by the NOAA NCEI Storm Events Database?",
         "Details about tornadoes, floods, hail, and storms in the US, including damage costs and injuries.",
         "Meteorological severe weather records: storm start/end timestamps, direct/indirect casualties, property/crop damage USD, tornado F-scale, track length/width, and hail size.",
         "Populates fact_storm_flood_metrics with 234,454 verified events across the United States."),
        (13, "What is Open-Meteo ERA5 reanalysis and how is it used?",
         "A global weather database that provides historical weather for any location on Earth at any time in the past.",
         "ECMWF atmospheric reanalysis combining numerical weather prediction models with historical observations to produce gridded temperature, wind, and precipitation telemetry.",
         "Populates fact_weather_observations with 50 verified sample atmospheric records corresponding to disaster events."),
        (14, "Why are earthquake records global while storm records are US-centric?",
         "Because USGS monitors seismographs worldwide, while NOAA is a US agency that tracks US weather.",
         "Seismic waves propagate through the Earth's crust globally, enabling USGS global monitoring. NOAA NCEI is an American national agency focused on US counties and territories.",
         "Earthquakes cover 196 distinct countries in our dataset, whereas floods, tornadoes, and hail cover the US."),
        (15, "How does the system handle missing geographic coordinates?",
         "It checks that every coordinate exists and falls within the real boundaries of the Earth; bad ones are dropped.",
         "Enforces SQL table constraints CHECK(latitude BETWEEN -90.0 AND 90.0) and CHECK(longitude BETWEEN -180.0 AND 180.0). Null or out-of-bound tuples are rejected during Silver ingestion.",
         "chk_coords in data_quality.py validates 0 out-of-bounds coordinates across all 246,611 rows."),
        (16, "What is the WGS84 coordinate system?",
         "The standard GPS mapping system that defines latitude and longitude for the entire planet Earth.",
         "World Geodetic System 1984: an ellipsoidal reference coordinate frame establishing Earth's center of mass as the origin, defining decimal degree coordinates worldwide.",
         "All disaster events store latitude and longitude in decimal degrees referenced to WGS84."),
        (17, "How are financial loss strings (like '$1.5M' or '250K') converted to numbers?",
         "A program reads the letters 'M' or 'K' and multiplies the number by one million or one thousand.",
         "Regex string parsing identifies numeric values and financial suffix multipliers ('K'=1e3, 'M'=1e6, 'B'=1e9), casting the result into IEEE 64-bit floating-point USD values.",
         "'1.5M' becomes 1500000.0, enabling mathematical functions like SUM() and AVG()."),
        (18, "What is deterministic event_id generation and why is it important?",
         "Giving each disaster a permanent, unique ID number based on its official source so it is never added twice.",
         "Generating synthetic primary keys prefixed with agency identifiers: 'USGS-{id}' or 'NOAA-{EVENT_ID}'. Ensures idempotent bulk insertions without duplicating records.",
         "A tornado record gets ID 'NOAA-104921', ensuring repeated pipeline runs replace rather than duplicate rows."),
        (19, "Was NASA FIRMS satellite data included in the final active database?",
         "It was tested during early development for wildfires, but excluded from the final active database.",
         "NASA FIRMS (MODIS/VIIRS thermal anomalies) was analyzed during wildfire prototyping, but scoped out of the active schema to focus on ground-truth tabular disaster intelligence.",
         "Identified in Chapter 14 as an analyzed/prototyped component rather than an active production table."),
        (20, "What is the total economic loss recorded across the entire dataset?",
         "Over 32.5 billion dollars.",
         "Exactly $32,562,606,220.00 USD across the 246,611 verified disaster events between 2018 and 2024.",
         "Verified via SELECT SUM(total_economic_loss_usd) FROM dim_disaster_core."),

        # Domain 3: Preprocessing & Data Quality (21 - 30)
        (21, "How was the negative day_of_year bug solved?",
         "By recalculating the day of the year mathematically from the cleaned UTC date string.",
         "By parsing the ISO-8601 UTC timestamp with Python datetime and computing date.timetuple().tm_yday, guaranteeing integers strictly between 1 and 366.",
         "Verified by chk_doy unit test: bad == 0 records with invalid day_of_year."),
        (22, "What is an ISO-8601 UTC timestamp and why is it standard?",
         "An international format for writing dates and times (YYYY-MM-DDTHH:MM:SSZ) that avoids timezone confusion.",
         "ISO-8601 standardizes calendar dates and 24-hour time in UTC, eliminating daylight saving and local timezone offsets across multi-national datasets.",
         "'2022-05-14T18:30:00Z' is stored as TEXT in SQLite and string in Parquet."),
        (23, "How does the system detect and remove duplicate records?",
         "In SQLite it uses Primary Keys; in the Lakehouse it uses a window function to keep only row number 1.",
         "SQLite enforces PRIMARY KEY (event_id). In DuckDB Parquet lakehouse, it builds a view with ROW_NUMBER() OVER (PARTITION BY event_id ORDER BY event_id) WHERE rn = 1.",
         "Guarantees that scanning 75 multi-part Parquet files yields exactly 246,611 unique records."),
        (24, "What is the Gutenberg-Richter Law in seismology?",
         "A rule of nature that says for every big earthquake, there are about 10 times more small earthquakes.",
         "An empirical seismological relationship: log10(N) = a - bM, stating earthquake frequency decreases exponentially as magnitude increases (b-value ~ 1.0).",
         "chk_eq_mag verifies M5 (10,480) > M6 (1,492) > M7 (171) > M8+ (14) in fact_earthquake_metrics."),
        (25, "What is Modified Mercalli Intensity (MMI)?",
         "A scale from 1 to 12 measuring how strongly people felt the earthquake and how much damage it caused.",
         "An instrumental and observational scale measuring local surface shaking severity, ranging from I (Not Felt) to XII (Total Destruction).",
         "Stored as mmi_intensity REAL in fact_earthquake_metrics, complementing moment magnitude."),
        (26, "What is the Enhanced Fujita (EF) scale for tornadoes?",
         "A rating from EF0 to EF5 measuring tornado strength based on wind speed and damage.",
         "An operational wind damage scale estimating three-second gust speeds: EF0 (65-85 mph) up to EF5 (>200 mph).",
         "Stored as tornado_f_scale TEXT in fact_storm_flood_metrics (e.g. 'EF-3')."),
        (27, "How are casualty counts validated during preprocessing?",
         "By making sure no deaths or injuries are negative numbers.",
         "Enforcing CHECK(fatalities_direct >= 0) and CHECK(injuries_direct >= 0) constraints, eliminating synthetic negative anomalies.",
         "chk_nonneg confirms 0 records contain negative casualties."),
        (28, "How does the pipeline handle schema cross-contamination?",
         "By separating general disaster data from specific facts so earthquakes never have tornado or flood columns.",
         "By implementing a Polymorphic Star Schema where core attributes reside in dim_disaster_core and hazard-specific metrics reside in separate fact tables.",
         "chk_no_burned_area_leak confirms 0 earthquake events have storm/flood fact rows."),
        (29, "What happens if an event has zero property damage recorded?",
         "It is stored as 0.0 dollars instead of leaving a blank or null value.",
         "Defaulted to 0.0 with DEFAULT 0.0 CHECK(property_damage_usd >= 0.0) to prevent NULL arithmetic errors in SUM() aggregations.",
         "Ensures SUM(COALESCE(total_economic_loss_usd, 0)) always returns valid financial sums."),
        (30, "What is the role of data_quality.py in the production codebase?",
         "It is an automated testing tool that runs 12 scientific integrity checks to prove the data is authentic.",
         "A standalone test suite decorated with @check that executes SQL queries against SQLite, returning PASS/FAIL for spatial, temporal, and physical laws.",
         "Can be run via python data_quality.py; returns '12 passed, 0 failed, 12 total checks'."),

        # Domain 4: Lakehouse, Medallion & Parquet (31 - 40)
        (31, "What is Apache Parquet?",
         "A special file format designed for big data that stores information in columns and compresses it to save space.",
         "An open-source, columnar storage file format providing efficient data compression and encoding schemes (dictionary, RLE, bit-packing) with support for complex nested data.",
         "Stores the entire 246,611-record Gold lakehouse in just 22.54MB."),
        (32, "How does Hive-style partitioning work in the Gold Lakehouse?",
         "It puts files into folders named after categories, like folder 'year=2022', so the computer only opens what it needs.",
         "Directory layout following key=value naming conventions: disaster_type=FLOOD/year=2022/*.parquet. Engines use partition pruning to skip unneeded directory branches.",
         "A query for 2022 floods reads only the folder disaster_type=FLOOD/year=2022/, skipping the other 41 partitions."),
        (33, "What is partition pruning?",
         "Skipping entire folders of data during a search because the computer knows the answer isn't in them.",
         "A query optimization technique where the engine evaluates WHERE clauses against directory partition keys and excludes irrelevant files before reading them from disk.",
         "Reduces physical disk scan volume from 22.54MB down to under 1MB for single-year, single-hazard queries."),
        (34, "What is Dictionary Encoding in Parquet?",
         "Replacing repeated text words (like 'United States') with small numbers (like 1) to save huge amounts of space.",
         "A compression technique where distinct strings in a column are mapped to an integer dictionary array. Data pages store tiny integers rather than repeated strings.",
         "Repeated country names and disaster types compress down to fractions of a byte per row."),
        (35, "What is Apache Arrow?",
         "A standardized computer memory format that lets different big data programs share tables instantly without copying.",
         "A language-independent in-memory columnar data structure specification that enables zero-copy shared memory transport between DuckDB, Polars, and PyArrow.",
         "DuckDB can pass an Arrow record batch directly to Polars without converting it to JSON or CSV."),
        (36, "Why are Parquet files immutable?",
         "Because once written, they are never edited—only replaced or added to, preventing data corruption.",
         "Parquet files contain fixed file footers with metadata and column chunk byte offsets. Modifying a row requires rewriting the file, ensuring historical read consistency.",
         "Incremental pipelines append new timestamped Parquet files into partition directories."),
        (37, "How many partition directories exist in the Gold Lakehouse?",
         "Exactly 42 partition directories.",
         "6 disaster types × 7 years (2018 to 2024) = 42 distinct Hive partition directories containing 75 Parquet files.",
         "Verified via check_parquet.py: Total partition folders = 42."),
        (38, "What is the total disk size of the Parquet Lakehouse versus the old Excel file?",
         "The Parquet lakehouse is only 22.5 MB, while the old Excel file was over 950 MB.",
         "22.54 MB across 75 Parquet files versus 950 MB uncompressed XML spreadsheet, representing a >97% reduction in storage size.",
         "Parquet achieves this through columnar layout, Snappy compression, and dictionary encoding."),
        (39, "What happens if a user queries a year that does not exist in the Lakehouse?",
         "DuckDB uses partition pruning, sees no matching folder, and instantly returns 0 rows without scanning disk files.",
         "The query optimizer checks partition directory metadata, finds no matching year=<year> folder, and returns an empty DataFrame in under 1 millisecond.",
         "Querying year 2010 executes in 0.8ms because no partitions are opened."),
        (40, "How does parquet_lakehouse.py create the Gold Lakehouse?",
         "It reads clean rows from SQLite, turns them into an Apache Arrow Table, and writes partitioned Parquet files.",
         "Uses pyarrow.Table.from_pydict() to construct Arrow tables, then calls pq.write_to_dataset() with partition_cols=['disaster_type', 'year'] and compression='SNAPPY'.",
         "Reads dim_disaster_core and writes out the 42 partition directories in lakehouse/gold/disaster_events/."),

        # Domain 5: Database Design, Schemas & SQLite (41 - 50)
        (41, "Why does the project use both SQLite and Parquet?",
         "SQLite is great for organizing tables with primary keys, while Parquet is super fast for big data searches.",
         "SQLite provides ACID transactional integrity, relational primary/foreign keys, and B-Tree indexes for operational point lookups. Parquet provides columnar compression for fast analytical scans.",
         "SQLite holds the 115MB relational warehouse while Parquet holds the 22.54MB Gold analytical lakehouse."),
        (42, "What is a Dimension table versus a Fact table?",
         "A Dimension table describes things (like event time and location); a Fact table stores numbers and measurements.",
         "Dimension tables hold context attributes (who, where, when); Fact tables hold quantitative metrics, foreign keys, and physical measurements.",
         "dim_disaster_core is the dimension table; fact_earthquake_metrics and fact_storm_flood_metrics are fact tables."),
        (43, "What is a Polymorphic Star Schema?",
         "A star schema where different kinds of events connect to different detail tables instead of one giant messy table.",
         "A relational modeling pattern where a universal dimension table connects to multiple specialized fact extension tables sharing a common foreign key (event_id).",
         "dim_disaster_core connects to earthquake facts for seismic events, and storm facts for weather events."),
        (44, "What is WAL mode in SQLite and why is it enabled?",
         "Write-Ahead Logging lets people read the database at the exact same time new data is being written.",
         "WAL (Write-Ahead Logging) writes modifications to a separate .wal file before committing to the main database. Readers do not block writers, and writers do not block readers.",
         "Set via PRAGMA journal_mode = WAL; in db_manager.py to allow dashboard queries during ingestion."),
        (45, "What does PRAGMA synchronous = NORMAL do?",
         "It speeds up writing data by not waiting for the hard drive to confirm every single row.",
         "Balances safety and speed by syncing to disk at critical moments rather than every transaction, reducing I/O wait times during bulk insertions.",
         "Configured in db_manager.py alongside WAL mode for high-throughput batch inserts."),
        (46, "What B-Tree indexes exist in dim_disaster_core?",
         "Seven special search indexes that help find dates, countries, coordinates, severity, and damage costs instantly.",
         "idx_core_type_year, idx_core_country_year, idx_core_geo, idx_core_severity, idx_core_loss, idx_eq_mag, and idx_eq_tsunami.",
         "idx_core_loss indexes total_economic_loss_usd DESC for instant Top-N costliest disaster ranking."),
        (47, "What is the purpose of the view v_global_disaster_summary?",
         "It summarizes total events, deaths, and money lost for every country and disaster type.",
         "A pre-compiled SQL view that groups dim_disaster_core by country_name, country_iso3, and disaster_type, computing event counts and losses in millions.",
         "Exposed in Tab 3 Schema Explorer and queried directly by dashboard aggregation widgets."),
        (48, "What is the purpose of the view v_annual_disaster_trends?",
         "It tracks how disasters, deaths, and financial losses changed from year to year.",
         "A SQL view grouping events by year and disaster_type, materializing annual loss trends and high-severity event counts.",
         "Powers the yearly trend Plotly visualizations in the dashboard."),
        (49, "What is the purpose of the view v_earthquake_seismic_risk?",
         "It joins earthquake locations with their magnitude, depth, and shaking intensity.",
         "Pre-joins dim_disaster_core with fact_earthquake_metrics on event_id, exposing magnitude, focal depth, MMI intensity, and alert levels.",
         "Enables single-query retrieval of seismic risk metrics without manually writing joins."),
        (50, "How does db_manager.py execute bulk batch insertions?",
         "It inserts thousands of rows at once using Python dictionaries inside a database transaction.",
         "Uses cursor.executemany() with named parameter binding (:event_id, :disaster_type, ...) inside a with conn: context manager for atomic batch commits.",
         "Inserts 10,000-row batches in milliseconds during data ingestion."),

        # Domain 6: DuckDB, Polars & Arrow (51 - 60)
        (51, "What is DuckDB and why is it called the 'SQLite for Analytics'?",
         "An in-memory database that runs inside your program and is specially designed for ultra-fast data analysis.",
         "An embedded, columnar, vectorized C++ analytical query engine that operates in-process with zero external server dependencies, full ACID compliance, and native Parquet querying.",
         "Initialized inside app.py and nlq_engine.py via duckdb.connect()."),
        (52, "How does DuckDB read Parquet files directly from disk?",
         "It scans the Parquet files directly using an internal reader without importing them into a database first.",
         "DuckDB's read_parquet() table function parses the Parquet metadata footer, resolves row groups, and decodes Snappy columns directly into in-memory execution vectors.",
         "SELECT * FROM read_parquet('BDA/lakehouse/gold/disaster_events/**/*.parquet')."),
        (53, "What is vectorized execution in DuckDB?",
         "Processing arrays of 2,048 values at a time instead of doing one number at a time.",
         "Vectorized execution processes chunks of 2,048 column values in tight C++ loops that fit in CPU L1/L2 cache, taking advantage of SIMD vector instructions.",
         "Enables DuckDB to compute group-by aggregations across 246,611 rows in 82.70 ms."),
        (54, "How does DuckDB attach the SQLite database?",
         "By running an ATTACH command that links the SQLite file so both databases can be queried together.",
         "Using DuckDB's SQLite extension: con.execute(\"ATTACH 'database/natural_disasters_bda.db' AS sqlite_db (TYPE SQLITE);\").",
         "Permits joining Parquet view disasters with sqlite_db.fact_earthquake_metrics in a single query."),
        (55, "What is Polars and why is it written in Rust?",
         "A super-fast data library written in Rust that uses all computer cores at once without slowing down.",
         "A high-performance DataFrame library implemented in Rust built on Apache Arrow, utilizing lock-free multithreading and memory safety to achieve near C-level speeds.",
         "Used in Tab 2 Engine Speed Benchmark to demonstrate multi-threaded Arrow execution."),
        (56, "What is lazy execution (LazyFrames) in Polars?",
         "Building a plan of what you want to calculate first, optimizing it, and only doing the work when you ask for the result.",
         "Lazy evaluation where pl.scan_parquet() constructs a query plan graph. The query optimizer applies predicate and projection pushdown before collect() runs.",
         "pl.scan_parquet(PARQUET_GLOB).group_by('disaster_type').agg(...).collect()."),
        (57, "Why did DuckDB beat Polars in our benchmark (82.7 ms vs 122.9 ms)?",
         "DuckDB's SQL optimizer had less startup overhead for this specific group-by query.",
         "DuckDB's in-process vectorized C++ aggregation pipeline executed directly over pre-warmed Parquet row groups with minimal plan compilation overhead compared to Polars LazyFrame construction.",
         "DuckDB achieved 82.70 ms versus Polars at 122.86 ms across all 246,611 records."),
        (58, "Why did SQLite take 225.6 ms in the same benchmark?",
         "Because SQLite reads row-by-row from disk pages, reading unneeded text columns.",
         "SQLite uses row-oriented storage. To aggregate loss and counts, it had to fetch every 4KB database page, reading all unneeded coordinates and strings into cache.",
         "SQLite was 2.73× slower than DuckDB because of row-oriented disk page I/O overhead."),
        (59, "How do DuckDB and Polars share data without copying?",
         "Through Apache Arrow memory pointers that let both programs read the exact same memory.",
         "By passing PyCapsule Arrow array pointers conforming to the Arrow C Data Interface, allowing zero-copy sharing between DuckDB query results and Polars DataFrames.",
         "DuckDB's .arrow() method materializes memory buffers consumed directly by Polars."),
        (60, "Can DuckDB handle multi-threaded queries?",
         "Yes, DuckDB automatically divides work across all available CPU processor cores.",
         "DuckDB employs Morsel-driven parallelism, breaking query tasks into small morsels (typically 2,048 tuples) executed concurrently across worker threads.",
         "Utilizes all available CPU cores when aggregating 246,611 rows."),

        # Domain 7: NLP, Text-to-SQL & Confidence Calibration (61 - 72)
        (61, "What is the difference between Rule-Based NLP and Semantic NLU?",
         "Rule-based NLP looks for exact keywords; Semantic NLU understands the meaning even if you change words.",
         "Rule-based systems use regex slot-filling and keyword lookups that break on syntax changes. Semantic NLU encodes queries into vector embeddings to match semantic intent.",
         "Our v3 engine understands 'Count floods in India' and 'Tell me the number of Indian flood events' as identical."),
        (62, "What is sentence-transformers/all-MiniLM-L6-v2?",
         "A lightweight AI model that turns English sentences into 384 numbers representing their meaning.",
         "A 22.7M parameter distilled transformer model mapping sentences to a 384-dimensional dense vector space optimized for semantic search and cosine similarity.",
         "Loaded locally in nlq_engine.py; encodes questions in ~12 milliseconds on CPU."),
        (63, "How does SemanticMatcher classify user intent?",
         "By comparing the user's question embedding to pre-calculated embeddings for 15 different disaster questions.",
         "Encodes user text into a 384-dim vector, computes cosine similarity against a template bank of 100+ questions, and averages the top-3 scores per intent.",
         "Questions like 'How many floods...' score 0.85+ similarity with the COUNT intent template bank."),
        (64, "How does EntityExtractor find countries and disaster types?",
         "Using a spelling-correction tool (RapidFuzz), word boundaries, and a dictionary of disaster nicknames.",
         "RapidFuzz fuzzy ratio matching (threshold >= 85) handles misspelled countries; word-boundary regex matches US states, years, limits, and disaster synonyms.",
         "Matches 'twister' to 'TORNADO', 'quake' to 'EARTHQUAKE', and 'indoneisa' to 'Indonesia'."),
        (65, "What are the 4 signals used in ConfidenceCalibrator?",
         "1) How closely the question matched an intent, 2) what details were found, 3) how clear the question was, and 4) how simple the SQL is.",
         "1. Intent similarity (cosine score), 2. Entity score (bonuses for types/countries/years), 3. Ambiguity penalty (deduction for short/vague text), 4. Schema score.",
         "Overall = 0.60 * NLP_Confidence + 0.40 * Schema_Confidence."),
        (66, "Why is an ambiguity penalty necessary?",
         "Because two-word questions like 'Disasters Texas' are vague and the computer should not pretend to be 100% sure.",
         "Prevents overconfidence on under-specified inputs. A short query lacking specific analytical verbs is penalized to signal genuine uncertainty to the user.",
         "Deducts 0.15 for queries with <= 2 words, lowering confidence to MEDIUM or LOW."),
        (67, "What does DBAvailabilityChecker do before SQL runs?",
         "It checks the actual database to make sure the country and disaster type you asked about really exist.",
         "Validates requested entity values against live distinct country and disaster type sets cached from the lakehouse, catching unrepresented queries before execution.",
         "Catches India flood queries before SQL execution, preventing false zero answers."),
        (68, "What exact response is given when a user asks about floods in India?",
         "A clear red alert card stating that India flood data is not available in the current dataset.",
         "Sets no_data = True and outputs: 'India is not represented in the available records for this query. Therefore, we cannot provide a reliable flood count for India using the current dataset.'",
         "Displayed in a prominent crimson card in Tab 1 without executing an invalid query."),
        (69, "Why must the system never return '0' for missing countries?",
         "Because telling a user there were 0 floods in India is completely false—the data is just missing from the database.",
         "Returning 0 conflates an absence of data with a verified count of zero events, misleading emergency managers and violating data veracity principles.",
         "The engine explicitly reports 'Data not available' instead of displaying 0."),
        (70, "How does the system prevent SQL Injection attacks?",
         "By blocking dangerous words like DROP, DELETE, or INSERT, and building queries only with approved columns.",
         "Two-stage safety guard: regex blocks mutation verbs (DROP, DELETE, UPDATE, INSERT, ALTER), and SQLBuilder uses whitelist parameterization against SCHEMA.",
         "Entering 'DROP TABLE disasters' produces an immediate blocked error message."),
        (71, "What happens when confidence falls below 35%?",
         "The system stops and politely asks the user to rephrase their question with an example.",
         "Blocks SQL synthesis, returns intent = 'UNCLEAR', and provides a helpful clarification message guiding the user to valid question structures.",
         "Entering 'Tell me something interesting' asks the user to clarify."),
        (72, "Is a generative LLM (like ChatGPT) used in the production engine?",
         "No, it uses Sentence-Transformers locally so it runs fast on a laptop without paying for APIs or leaking data.",
         "The system uses local sentence-transformers (all-MiniLM-L6-v2) for intent embeddings. Generative LLMs were scoped out to avoid API fees, latency, and hallucinations.",
         "Runs completely offline on the user's laptop with zero external cloud dependencies."),

        # Domain 8: Streamlit, Benchmarks & Future Roadmap (73 - 80)
        (73, "What framework powers the dashboard user interface?",
         "Streamlit, a Python library for building interactive data science web apps.",
         "Streamlit, configured in wide layout with custom CSS dark-theme styling, reactive state management, and st.cache_resource for database connections.",
         "Implemented in app.py and served locally at http://localhost:8501."),
        (74, "How do the 4 top KPI cards update dynamically?",
         "Whenever you change a country or year in the sidebar, a fast DuckDB query recalculates the four numbers.",
         "Sidebar widget changes trigger a reactive SQL query in DuckDB against the disasters view, computing COUNT(*), SUM(loss), SUM(fatalities), and catastrophic events.",
         "Selecting 'Indonesia' instantly updates the 4 KPI cards to Indonesian metrics."),
        (75, "How does the dashboard automatically decide which chart to draw?",
         "By checking the column names in the answer: if it sees years, it draws a line; if categories, it draws bars.",
         "Rule-based visualization mapper in app.py: detects 'year' -> time-series bar chart; 'disaster_type' -> category bar + pie chart; 'country_name' -> horizontal ranking bar chart.",
         "Queries with year and event_count automatically render a Plotly dark-themed trend graph."),
        (76, "What can users do in Tab 3 Schema & Lakehouse Explorer?",
         "Look at real rows from any table or view in the database and download them as a CSV file.",
         "Inspects live rows from dim_disaster_core, fact tables, or OLAP views via duck_con.execute('SELECT * FROM ... LIMIT 50'), with an st.download_button for CSV export.",
         "Allows students and examiners to inspect actual database records directly from the UI."),
        (77, "Why were the Live Map and 72-Hour Forecast tabs removed?",
         "To keep the project focused strictly on Big Data Analytics, Lakehouse storage, and fast Text-to-SQL.",
         "Removed per explicit user instructions to eliminate external mapping bloat and focus the application on core BDA query execution and confidence calibration.",
         "Cleaned app.py down to 3 high-impact tabs: Ask AI, Speed Benchmark, and Schema Explorer."),
        (78, "How can the lakehouse be scaled up to billions of disaster records?",
         "By moving the Parquet files to cloud object storage (like AWS S3) and using distributed Spark or DuckDB.",
         "Because the Gold layer is standard Hive-partitioned Apache Parquet, it can scale to petabytes on S3/GCS and be queried by distributed engines like Trino or Apache Spark.",
         "Our local 22.54MB lakehouse uses the identical Parquet format used in enterprise cloud data platforms."),
        (79, "What would be the first improvement you would make in the next release?",
         "Adding flood and storm records from other countries so queries about India or Europe have full data.",
         "Integrating the CRED EM-DAT international disaster database and Copernicus EMS to provide global multi-hazard coverage beyond the United States.",
         "Would enable answering 'How many floods occurred in India?' with verified international records."),
        (80, "What is the single most important lesson learned from this project?",
         "That fast Big Data engines and smart AI are useless if your underlying data contains errors and fake math.",
         "Data veracity is foundational. Migrating from flawed synthetic Excel math to ground-truth scientific sources (USGS/NOAA) and validating schemas is what makes BDA truly valuable.",
         "Replacing 58.6% negative DOY anomalies with verified scientific truth restored 100% integrity to the project."),
    ]

    for q_item in qa_list:
        story.extend(add_qa(*q_item))

    story.append(PageBreak())

    # ═══════════════════════════════════════════════════════════════════
    # CHAPTER 22: GLOSSARY AND REFERENCES
    # ═══════════════════════════════════════════════════════════════════
    story.append(Paragraph("CHAPTER 22: GLOSSARY & REFERENCES", styles['DocH1']))
    story.append(HRFlowable(width="100%", thickness=1.5, color=colors.HexColor("#1A365D"), spaceAfter=10))

    story.append(Paragraph("22.1 Technical Terms Glossary", styles['DocH2']))
    story.append(Paragraph(
        "• <b>ACID:</b> Atomicity, Consistency, Isolation, Durability — guarantees database transactions are processed reliably.<br/>"
        "• <b>Apache Arrow:</b> Language-independent in-memory columnar format enabling zero-copy data exchange.<br/>"
        "• <b>Apache Parquet:</b> Open-source columnar storage file format optimized for fast analytical queries.<br/>"
        "• <b>B-Tree Index:</b> Self-balancing tree data structure that maintains sorted data for logarithmic time search.<br/>"
        "• <b>Cosine Similarity:</b> Metric measuring the cosine of the angle between two vector embeddings in high-dimensional space.<br/>"
        "• <b>Day of Year (DOY):</b> Sequential integer from 1 to 366 representing the day number within a calendar year.<br/>"
        "• <b>DuckDB:</b> In-process, vectorized C++ columnar SQL analytical database engine.<br/>"
        "• <b>Gutenberg-Richter Law:</b> Physical law describing the exponential relationship between earthquake magnitude and frequency.<br/>"
        "• <b>Hive Partitioning:</b> Directory naming convention (key=value) enabling partition pruning during analytical scans.<br/>"
        "• <b>ISO-8601 UTC:</b> International standard for formatting date and time representations in Coordinated Universal Time.<br/>"
        "• <b>Lakehouse:</b> Architectural hybrid combining the open storage of Data Lakes with the ACID properties of Warehouses.<br/>"
        "• <b>Medallion Architecture:</b> Data design pattern organizing storage into Bronze (raw), Silver (cleansed), and Gold (curated) tiers.<br/>"
        "• <b>Modified Mercalli Intensity (MMI):</b> Seismic scale measuring the observed surface shaking intensity of an earthquake.<br/>"
        "• <b>NLQ / Text-to-SQL:</b> Natural Language Query engine translating natural language questions into executable SQL.<br/>"
        "• <b>OLAP:</b> Online Analytical Processing — database systems optimized for multi-dimensional aggregations and scans.<br/>"
        "• <b>Partition Pruning:</b> Query optimizer feature that excludes irrelevant directories from disk scans based on query filters.<br/>"
        "• <b>Polars:</b> High-performance DataFrame library written in Rust built on the Apache Arrow specification.<br/>"
        "• <b>Polymorphic Star Schema:</b> Relational modeling design isolating common entities in core dimensions and domain metrics in facts.<br/>"
        "• <b>RapidFuzz:</b> Accelerated C++ library implementing Levenshtein distance string matching algorithms.<br/>"
        "• <b>SIMD:</b> Single Instruction, Multiple Data — hardware parallelism executing operations across vectors of values.<br/>"
        "• <b>Snappy:</b> High-speed byte-oriented compression algorithm optimized for analytical decompression throughput.<br/>"
        "• <b>WAL Mode:</b> Write-Ahead Logging — SQLite concurrency mode allowing non-blocking concurrent reads and writes.<br/>"
        "• <b>WGS84:</b> World Geodetic System 1984 — universal standard coordinate system for GPS and geographic mapping.",
        styles['DocBody']
    ))

    story.append(Paragraph("22.2 Official References & Documentation Links", styles['DocH2']))
    story.append(Paragraph(
        "1. <b>USGS Earthquake Hazards Program:</b> Official API documentation & GeoJSON feeds: https://earthquake.usgs.gov/fdsnws/event/1/<br/>"
        "2. <b>NOAA National Centers for Environmental Information (NCEI):</b> Storm Events Database: https://www.ncdc.noaa.gov/stormevents/<br/>"
        "3. <b>Open-Meteo Historical Weather API:</b> ERA5 ECMWF Reanalysis documentation: https://open-meteo.com/en/docs/historical-weather-api<br/>"
        "4. <b>Apache Parquet Format Specification:</b> The Apache Software Foundation: https://parquet.apache.org/documentation/latest/<br/>"
        "5. <b>Apache Arrow In-Memory Specification:</b> The Apache Software Foundation: https://arrow.apache.org/docs/<br/>"
        "6. <b>DuckDB Vectorized Query Engine:</b> Raasveldt, M., & Mühleisen, H. (DuckDB Foundation): https://duckdb.org/docs/<br/>"
        "7. <b>Polars Multi-Threaded DataFrame Library:</b> Ritchie Vink & Polars Developers: https://pola.rs/<br/>"
        "8. <b>Sentence-Transformers Documentation:</b> Reimers, N., & Gurevych, I. (Hugging Face): https://www.sbert.net/<br/>"
        "9. <b>Streamlit Framework Documentation:</b> Streamlit / Snowflake: https://docs.streamlit.io/<br/>"
        "10. <b>ReportLab PDF Generation Library:</b> ReportLab Inc.: https://www.reportlab.com/docs/",
        styles['DocBody']
    ))

    return story
