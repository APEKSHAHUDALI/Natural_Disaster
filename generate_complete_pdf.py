"""
Master PDF Generator for BDA Natural Disaster Analytics Documentation.
Compiles all 22 chapters into a publication-grade, professionally formatted PDF.
"""
import os
import sys
import time

from reportlab.lib.pagesizes import letter
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, PageBreak, HRFlowable, Table, TableStyle
from reportlab.lib import colors

from pdf_styles import NumberedCanvas, get_doc_styles, make_callout, make_table
from chapters_1_to_6 import build_chapters_1_to_6
from chapters_7_to_12 import build_chapters_7_to_12
from chapters_13_to_18 import build_chapters_13_to_18
from chapters_19_to_22 import build_chapters_19_to_22

OUTPUT_FILENAME = "BDA_Natural_Disasters_Complete_Technical_Documentation.pdf"

def build_pdf():
    print("=" * 75)
    print("  BDA PROJECT: COMPILING COMPLETE TECHNICAL DOCUMENTATION PDF")
    print("=" * 75)
    start_time = time.time()
    
    styles = get_doc_styles()
    story = []

    # ═══════════════════════════════════════════════════════════════════
    # FORMAL COVER PAGE / TITLE PAGE
    # ═══════════════════════════════════════════════════════════════════
    story.append(Spacer(1, 40))
    
    # Header Pill
    tag_html = "<font color='#2B6CB0'><b>BIG DATA ANALYTICS (BDA) CAPSTONE &amp; TECHNICAL REFERENCE</b></font>"
    story.append(Paragraph(tag_html, styles['CoverMeta']))
    story.append(Spacer(1, 8))
    
    # Title
    story.append(Paragraph("Natural Disaster Analytics &amp;<br/>Intelligence Lakehouse", styles['CoverTitle']))
    story.append(HRFlowable(width="100%", thickness=3, color=colors.HexColor("#1A365D"), spaceAfter=14))
    
    # Subtitle
    story.append(Paragraph(
        "A Ground-Truth Multi-Hazard Big Data Lakehouse, Vectorized OLAP Query Engine, "
        "and Semantic Natural Language Understanding (Text-to-SQL) System",
        styles['CoverSubtitle']
    ))
    story.append(Spacer(1, 15))

    # Core Callout on Title Page
    callout_cover = (
        "<b>Project Specification &amp; Ground-Truth Integrity:</b><br/>"
        "• <b>246,611 Verified Records:</b> Harvested from official USGS Earthquake Hazards, NOAA NCEI Storm Events, and Open-Meteo ERA5.<br/>"
        "• <b>Medallion Lakehouse Architecture:</b> Bronze Raw Ingestion → Silver Cleaned Tables → Gold Partitioned Apache Parquet (22.54 MB).<br/>"
        "• <b>Sub-Second Vectorized Processing:</b> DuckDB (82.7 ms) and Polars (122.9 ms) outperforming relational SQLite (225.6 ms).<br/>"
        "• <b>Semantic NLU Engine (v3):</b> Pretrained Sentence-Transformers (all-MiniLM-L6-v2) with multi-signal calibrated confidence and pre-execution database availability validation."
    )
    story.append(make_callout(callout_cover, title="PRODUCTION HIGHLIGHTS", border_color="#1A365D", bg_color="#F7FAFC", styles=styles))
    story.append(Spacer(1, 30))

    # Metadata Block
    meta_data = [
        ["Attribute", "Specification / Value"],
        ["Project Domain", "Big Data Analytics (BDA), Data Lakehouse, Natural Language Processing"],
        ["Target Data Volume", "246,611 Authenticated Historical Events (2018 – 2024)"],
        ["Hazard Coverage", "Severe Storm, Hail, Flood, Earthquake, Tornado, Landslide"],
        ["Geographic Scope", "196 Countries (Earthquakes) • United States (Severe Meteorological Phenomena)"],
        ["Persistent Storage", "Apache Parquet (42 Hive Partitions, Snappy) • SQLite 3 (115 MB, WAL Mode)"],
        ["Execution Engines", "DuckDB In-Process Vectorized SQL • Polars Rust Multi-Threaded Arrow Engine"],
        ["NLP Architecture", "Local Sentence-Transformers (all-MiniLM-L6-v2) • RapidFuzz • Regex Slot-Filling"],
        ["User Interface", "Streamlit Reactive Analytics Dashboard (app.py) • Plotly Interactive Visuals"],
        ["Verification Standard", "12-Check Automated Verification Suite (data_quality.py) • 80-Question Defense Bank"],
    ]
    story.append(make_table(meta_data[0], meta_data[1:], col_widths=[140, 364], styles=styles))
    story.append(Spacer(1, 20))
    story.append(Paragraph("<b>Published:</b> November 2026 &nbsp;|&nbsp; <b>Status:</b> Production Ready &amp; Verified", styles['CoverMeta']))
    
    story.append(PageBreak())

    # ═══════════════════════════════════════════════════════════════════
    # TABLE OF CONTENTS / EXECUTIVE SUMMARY
    # ═══════════════════════════════════════════════════════════════════
    story.append(Paragraph("TABLE OF CONTENTS", styles['DocH1']))
    story.append(HRFlowable(width="100%", thickness=1.5, color=colors.HexColor("#1A365D"), spaceAfter=12))

    toc_data = [
        ["Chapter", "Title", "Core Content & Technical Focus"],
        ["Chapter 1", "Project Introduction", "Problem statement, why BDA, objectives, scope, real-world applications."],
        ["Chapter 2", "Dataset Information", "Ground-truth sources (USGS, NOAA, ERA5), ingestion pipelines, data journey."],
        ["Chapter 3", "Data Preprocessing", "Cleaning, DOY 1..366 validation, WGS84 bounding, ISO UTC timestamps, data_quality.py."],
        ["Chapter 4", "Medallion Lakehouse", "Bronze/Silver/Gold tiers, Parquet columnar layout, 42 Hive partitions, Apache Arrow."],
        ["Chapter 5", "Dataset Statistics", "246,611 records, 6 categories, $32.56B loss, 1,273 deaths, full Feature Dictionary."],
        ["Chapter 6", "Database Design", "SQLite relational warehouse, WAL mode, Polymorphic Star Schema, 7 indexes, 3 views."],
        ["Chapter 7", "DuckDB & Polars", "Vectorized C++ OLAP engine, Rust Arrow multi-threading, dual-engine synergy."],
        ["Chapter 8", "Query Engine & Analytics", "Analytical query pipeline, federated Parquet + SQLite joins, aggregations."],
        ["Chapter 9", "NLP & Text-to-SQL", "nlq_engine.py architecture, 15 analytical intents, semantic slot-filling."],
        ["Chapter 10", "Confidence Calibration", "Multi-signal confidence formula, Hugging Face all-MiniLM-L6-v2 local integration."],
        ["Chapter 11", "SQL Safety & Validation", "Read-only enforcement, DBAvailabilityChecker, 'Data not available' handling."],
        ["Chapter 12", "Duplicate Handling", "Origin of lakehouse duplicates, DuckDB ROW_NUMBER() window function view."],
        ["Chapter 13", "Streamlit Dashboard", "3-tab layout, global filters, 4 reactive KPI cards, Plotly visualizer, scope streamlining."],
        ["Chapter 14", "Wildfire & Weather", "NASA FIRMS & ERA5 telemetry analysis, why regional centroids fail, scoped out features."],
        ["Chapter 15", "Engine Benchmark", "Empirical performance tests: DuckDB (82.7ms) vs Polars (122.9ms) vs SQLite (225.6ms)."],
        ["Chapter 16", "System Architecture", "Complete end-to-end architecture diagram, query execution traces (supported vs missing)."],
        ["Chapter 17", "Technology Stack", "Full matrix: Python, Streamlit, DuckDB, Polars, Parquet, Arrow, RapidFuzz, Plotly."],
        ["Chapter 18", "Implementation Flow", "Chronological development lifecycle, File Responsibility Matrix across codebase."],
        ["Chapter 19", "Testing & Validation", "20-case verification test suite matrix across intents, phrasing variations, and safety."],
        ["Chapter 20", "Limitations & Roadmap", "Honest scope boundaries, CRED EM-DAT expansion, local fine-tuned LLM roadmap."],
        ["Chapter 21", "Comprehensive Viva Bank", "80 detailed Questions & Answers (Beginner Answer, Technical Deep Dive, Project Example)."],
        ["Chapter 22", "Glossary & References", "35+ technical definitions, official citations (USGS, NOAA, ECMWF, DuckDB, Polars)."],
    ]
    story.append(make_table(toc_data[0], toc_data[1:], col_widths=[65, 140, 299], styles=styles))
    story.append(PageBreak())

    # ═══════════════════════════════════════════════════════════════════
    # APPEND ALL 22 CHAPTERS
    # ═══════════════════════════════════════════════════════════════════
    print("-> Appending Chapters 1 to 6...")
    story.extend(build_chapters_1_to_6(styles))

    print("-> Appending Chapters 7 to 12...")
    story.extend(build_chapters_7_to_12(styles))

    print("-> Appending Chapters 13 to 18...")
    story.extend(build_chapters_13_to_18(styles))

    print("-> Appending Chapters 19 to 22 (including complete 80 Q&As)...")
    story.extend(build_chapters_19_to_22(styles))

    # ═══════════════════════════════════════════════════════════════════
    # BUILD DOCUMENT USING NUMBERED CANVAS
    # ═══════════════════════════════════════════════════════════════════
    pdf_path = os.path.abspath(OUTPUT_FILENAME)
    doc = SimpleDocTemplate(
        pdf_path,
        pagesize=letter,
        leftMargin=54,
        rightMargin=54,
        topMargin=54,
        bottomMargin=54
    )

    print(f"-> Building document at: {pdf_path}")
    doc.build(story, canvasmaker=NumberedCanvas)
    
    elapsed = time.time() - start_time
    file_size_mb = os.path.getsize(pdf_path) / (1024 * 1024)
    print(f"\n[SUCCESS] Document compiled successfully in {elapsed:.2f} seconds!")
    print(f"[SUCCESS] File: {pdf_path}")
    print(f"[SUCCESS] Total Size: {file_size_mb:.2f} MB")
    print("=" * 75)

if __name__ == '__main__':
    build_pdf()
