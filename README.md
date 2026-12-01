# Big Data Analytics (BDA) Natural Disasters Lakehouse & Database

A production-grade, ground-truth Big Data Analytics platform for multi-hazard natural disaster intelligence. This database replaces synthetic/mock data with **246,611 authenticated historical disaster records** harvested from official scientific agencies (USGS, NOAA NCEI, and Open-Meteo ERA5 Reanalysis).

---

## 1. Architecture Overview

The system uses a **Lakehouse (Medallion) Architecture**:

```
+---------------------------------------------------------------------------------+
|                         DATA SOURCES (Ground Truth APIs)                       |
|   USGS Earthquake Hazards       NOAA NCEI Storm Events       Open-Meteo ERA5     |
+---------------------------------------------------------------------------------+
                                         |
                                         v
+---------------------------------------------------------------------------------+
|                         INGESTION & DATA QUALITY ENGINE                         |
|   • Strict WGS84 Geodetic Bounds (-90..90, -180..180)                           |
|   • ISO-8601 UTC Standardized Timestamps                                        |
|   • Day-of-Year Validation (Guaranteed 1..366, zero negative values)            |
|   • Polymorphic Schema Isolation (Disaster-specific metrics isolated)           |
+---------------------------------------------------------------------------------+
                     |                                       |
                     v                                       v
+------------------------------------+   +----------------------------------------+
|      RELATIONAL STORAGE (SQLite)   |   |        ANALYTICAL LAKEHOUSE (Gold)     |
|   database/natural_disasters_bda.db|   |   lakehouse/gold/disaster_events/      |
|   • 246,611 core events            |   |   • Partitioned: disaster_type / year  |
|   • 7 Performance B-Tree Indexes   |   |   • Apache Parquet + Snappy Compression|
|   • 3 Analytical OLAP Views        |   |   • 18.9 MB total (scans in <180 ms)   |
+------------------------------------+   +----------------------------------------+
```

---

## 2. Dataset Metrics & Comparison

| Metric | Old Synthetic Dataset (`.csv.xlsx`) | New Authenticated Lakehouse |
|---|---|---|
| **Data Authenticity** | Synthetic (mock math generator) | **100% Ground Truth (USGS & NOAA)** |
| **Storage Format** | Unsplittable 950 MB XLSX (2.5GB XML) | **Partitioned Parquet (18.9 MB) + SQLite (115 MB)** |
| **Record Count** | 1,000,000 (forced to Excel row limit) | **246,611 Verified Historical Events** |
| **Temporal Integrity** | 58.6% negative `day_of_year` (-45, -117) | **100% Valid DOY (1 to 366)** |
| **Dates Format** | Raw Excel serial integers (`34182`) | **ISO-8601 UTC Timestamps** |
| **Domain Integrity** | Wildfire metrics forced on earthquakes/floods | **Clean Polymorphic Isolation** |
| **Global Reach** | 8 countries only (16 hardcoded boxes) | **60+ Countries (Global Seismic & Climatic)** |
| **Scan Speed** | Minutes (Memory intensive) | **178 milliseconds** via Polars/Arrow |

---

## 3. Database Schema

### `dim_disaster_core` (Universal Entity Table)
* `event_id` (PK): Standardized identifier (`USGS-...`, `NOAA-...`)
* `source_id`, `data_source`: Origin tracking (`USGS`, `NOAA_NCEI`)
* `disaster_type`: `EARTHQUAKE`, `FLOOD`, `TORNADO`, `SEVERE_STORM`, `HAIL`, `LANDSLIDE`
* `disaster_subtype`: Detailed classification (`Flash Flood`, `EF-3 Tornado`, `Magnitude 7.8 MW`)
* `event_name`: Human-readable event description
* `country_iso3`, `country_name`, `state_province`, `county_district`, `fips_code`
* `latitude`, `longitude`: WGS84 decimal degrees
* `start_time_utc`, `end_time_utc`: ISO-8601 UTC
* `year`, `month`, `day`, `day_of_year` (1–366), `duration_hours`
* `fatalities_direct`, `fatalities_indirect`, `injuries_direct`, `injuries_indirect`
* `property_damage_usd`, `crop_damage_usd`, `total_economic_loss_usd`
* `severity_tier`: `MINOR`, `MODERATE`, `SEVERE`, `CATASTROPHIC`

### `fact_earthquake_metrics` (Seismic Fact Extension)
* `event_id` (FK): Links to `dim_disaster_core`
* `magnitude`, `magnitude_type` (`mw`, `mww`, `mb`, `ms`, `ml`)
* `focal_depth_km` (Hypocenter depth)
* `mmi_intensity` (Modified Mercalli Intensity 1.0 to 12.0)
* `felt_reports_count`, `cdi_intensity`, `alert_level` (`green`, `yellow`, `orange`, `red`)
* `tsunami_flag` (0 or 1), `significance_score`, `azimuthal_gap_deg`, `rms_seconds`

### `fact_storm_flood_metrics` (Severe Weather Fact Extension)
* `event_id` (FK): Links to `dim_disaster_core`
* `tornado_f_scale` (`EF0` to `EF5`), `tornado_length_miles`, `tornado_width_yards`
* `wind_speed_gust_knots`, `hail_size_inches`, `flood_cause`
* `track_begin_lat`, `track_begin_lon`, `track_end_lat`, `track_end_lon`

### `fact_weather_observations` (Atmospheric Telemetry)
* `event_id` (FK): Links to `dim_disaster_core`
* `temp_max_c`, `temp_min_c`, `temp_mean_c`, `precipitation_mm`
* `wind_speed_max_kmh`, `wind_gust_max_kmh`, `solar_radiation_mj`, `relative_humidity_pct`

---

## 4. Running the Analytics & Verification

### Run the Analytics Benchmark:
```bash
python scripts/query_analytics.py
```

### Run the Data Quality Validation Suite:
```bash
python -c "from src.storage.data_quality import run_all; run_all('database/natural_disasters_bda.db')"
```

### Run the Full Pipeline from Scratch:
```bash
python scripts/run_pipeline.py
python scripts/expand_pipeline.py
```

