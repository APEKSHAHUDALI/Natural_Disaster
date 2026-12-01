import logging
import os
import sqlite3

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")

class DatabaseManager:
    """
    Manages SQLite database connections, schema execution, and high-performance
    transactional bulk insertions for the BDA Natural Disasters Database.
    """
    def __init__(self, db_path="database/natural_disasters_bda.db", schema_path="src/models/schema.sql"):
        self.db_path = db_path
        self.schema_path = schema_path
        os.makedirs(os.path.dirname(self.db_path), exist_ok=True)

    def get_connection(self):
        conn = sqlite3.connect(self.db_path)
        # WAL mode & normal synchronous for fast bulk data writes
        conn.execute("PRAGMA journal_mode = WAL;")
        conn.execute("PRAGMA synchronous = NORMAL;")
        conn.execute("PRAGMA foreign_keys = ON;")
        return conn

    def init_schema(self, reset=False):
        conn = self.get_connection()
        with conn:
            if reset:
                logging.info("Resetting existing database tables...")
                conn.execute("DROP VIEW IF EXISTS v_annual_disaster_trends;")
                conn.execute("DROP VIEW IF EXISTS v_earthquake_seismic_risk;")
                conn.execute("DROP VIEW IF EXISTS v_global_disaster_summary;")
                conn.execute("DROP TABLE IF EXISTS fact_storm_flood_metrics;")
                conn.execute("DROP TABLE IF EXISTS fact_earthquake_metrics;")
                conn.execute("DROP TABLE IF EXISTS dim_disaster_core;")

            with open(self.schema_path, "r", encoding="utf-8") as f:
                schema_sql = f.read()
            conn.executescript(schema_sql)
        logging.info(f"Database schema initialized at {self.db_path}")
        conn.close()

    def insert_core_batch(self, records):
        if not records:
            return 0
        conn = self.get_connection()
        sql = """
        INSERT OR REPLACE INTO dim_disaster_core (
            event_id, source_id, data_source, disaster_type, disaster_subtype,
            event_name, country_iso3, country_name, state_province, county_district,
            fips_code, latitude, longitude, start_time_utc, end_time_utc,
            year, month, day, day_of_year, duration_hours,
            fatalities_direct, fatalities_indirect, injuries_direct, injuries_indirect,
            property_damage_usd, crop_damage_usd, total_economic_loss_usd, severity_tier
        ) VALUES (
            :event_id, :source_id, :data_source, :disaster_type, :disaster_subtype,
            :event_name, :country_iso3, :country_name, :state_province, :county_district,
            :fips_code, :latitude, :longitude, :start_time_utc, :end_time_utc,
            :year, :month, :day, :day_of_year, :duration_hours,
            :fatalities_direct, :fatalities_indirect, :injuries_direct, :injuries_indirect,
            :property_damage_usd, :crop_damage_usd, :total_economic_loss_usd, :severity_tier
        )
        """
        with conn:
            conn.executemany(sql, records)
        count = len(records)
        conn.close()
        return count

    def insert_earthquake_batch(self, records):
        if not records:
            return 0
        conn = self.get_connection()
        sql = """
        INSERT OR REPLACE INTO fact_earthquake_metrics (
            event_id, magnitude, magnitude_type, focal_depth_km, mmi_intensity,
            felt_reports_count, cdi_intensity, alert_level, tsunami_flag,
            significance_score, azimuthal_gap_deg, dmin_deg, rms_seconds,
            horizontal_error_km, depth_error_km
        ) VALUES (
            :event_id, :magnitude, :magnitude_type, :focal_depth_km, :mmi_intensity,
            :felt_reports_count, :cdi_intensity, :alert_level, :tsunami_flag,
            :significance_score, :azimuthal_gap_deg, :dmin_deg, :rms_seconds,
            :horizontal_error_km, :depth_error_km
        )
        """
        with conn:
            conn.executemany(sql, records)
        count = len(records)
        conn.close()
        return count

    def insert_storm_batch(self, records):
        if not records:
            return 0
        conn = self.get_connection()
        sql = """
        INSERT OR REPLACE INTO fact_storm_flood_metrics (
            event_id, tornado_f_scale, tornado_length_miles, tornado_width_yards,
            wind_speed_gust_knots, hail_size_inches, flood_cause,
            track_begin_lat, track_begin_lon, track_end_lat, track_end_lon
        ) VALUES (
            :event_id, :tornado_f_scale, :tornado_length_miles, :tornado_width_yards,
            :wind_speed_gust_knots, :hail_size_inches, :flood_cause,
            :track_begin_lat, :track_begin_lon, :track_end_lat, :track_end_lon
        )
        """
        with conn:
            conn.executemany(sql, records)
        count = len(records)
        conn.close()
        return count

    def get_summary(self):
        conn = self.get_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT COUNT(*) FROM dim_disaster_core;")
        total_core = cursor.fetchone()[0]

        cursor.execute("SELECT COUNT(*) FROM fact_earthquake_metrics;")
        total_eq = cursor.fetchone()[0]

        cursor.execute("SELECT COUNT(*) FROM fact_storm_flood_metrics;")
        total_storm = cursor.fetchone()[0]

        cursor.execute("SELECT disaster_type, COUNT(*) FROM dim_disaster_core GROUP BY disaster_type;")
        breakdown = dict(cursor.fetchall())

        conn.close()
        return {
            "total_core_events": total_core,
            "total_earthquakes": total_eq,
            "total_storms_floods": total_storm,
            "breakdown": breakdown
        }

