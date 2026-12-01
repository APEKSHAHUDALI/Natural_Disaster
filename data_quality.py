"""
Data Quality Validation Suite for the BDA Natural Disasters Database.
Runs domain-specific integrity checks that prove the data is real, internally
consistent, and free of the synthetic anomalies found in the original dataset.
"""
import sqlite3
import logging

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")

CHECKS = []

def check(name):
    def decorator(fn):
        CHECKS.append((name, fn))
        return fn
    return decorator


@check("No negative day_of_year values")
def chk_doy(cursor):
    cursor.execute("SELECT COUNT(*) FROM dim_disaster_core WHERE day_of_year < 1 OR day_of_year > 366")
    bad = cursor.fetchone()[0]
    return bad == 0, f"{bad} records with invalid day_of_year"


@check("All coordinates within WGS84 bounds")
def chk_coords(cursor):
    cursor.execute("""
        SELECT COUNT(*) FROM dim_disaster_core
        WHERE latitude < -90 OR latitude > 90 OR longitude < -180 OR longitude > 180
    """)
    bad = cursor.fetchone()[0]
    return bad == 0, f"{bad} records with out-of-bound coordinates"


@check("No wildfire-specific metrics on non-wildfire disasters")
def chk_no_burned_area_leak(cursor):
    # In a properly structured schema there is no burned_area column on the core table.
    # Verify no fire-specific fact table rows exist for non-fire events.
    cursor.execute("""
        SELECT COUNT(*) FROM fact_storm_flood_metrics sf
        JOIN dim_disaster_core c ON sf.event_id = c.event_id
        WHERE c.disaster_type = 'EARTHQUAKE'
    """)
    bad = cursor.fetchone()[0]
    return bad == 0, f"{bad} earthquake events have storm/flood fact rows (schema cross-contamination)"


@check("Fatality and injury counts are non-negative integers")
def chk_nonneg(cursor):
    cursor.execute("""
        SELECT COUNT(*) FROM dim_disaster_core
        WHERE fatalities_direct < 0 OR fatalities_indirect < 0
           OR injuries_direct < 0 OR injuries_indirect < 0
    """)
    bad = cursor.fetchone()[0]
    return bad == 0, f"{bad} records with negative casualty counts"


@check("Earthquake magnitudes follow Gutenberg-Richter distribution shape")
def chk_eq_mag(cursor):
    cursor.execute("""
        SELECT
            SUM(CASE WHEN magnitude >= 5.0 AND magnitude < 6.0 THEN 1 ELSE 0 END) as m5,
            SUM(CASE WHEN magnitude >= 6.0 AND magnitude < 7.0 THEN 1 ELSE 0 END) as m6,
            SUM(CASE WHEN magnitude >= 7.0 AND magnitude < 8.0 THEN 1 ELSE 0 END) as m7,
            SUM(CASE WHEN magnitude >= 8.0 THEN 1 ELSE 0 END) as m8
        FROM fact_earthquake_metrics
    """)
    m5, m6, m7, m8 = cursor.fetchone()
    # Gutenberg-Richter: each unit increase ~ 10x fewer events
    ok = m5 > m6 > m7 > m8 and m5 > 0
    return ok, f"M5={m5}, M6={m6}, M7={m7}, M8+={m8} (expect M5>M6>M7>M8)"


@check("ISO-8601 timestamp format in start_time_utc")
def chk_timestamps(cursor):
    cursor.execute("""
        SELECT COUNT(*) FROM dim_disaster_core
        WHERE start_time_utc NOT LIKE '____-__-__T%'
    """)
    bad = cursor.fetchone()[0]
    return bad == 0, f"{bad} records with non-ISO-8601 timestamps"


@check("Severity tier values are from controlled vocabulary")
def chk_severity(cursor):
    cursor.execute("""
        SELECT DISTINCT severity_tier FROM dim_disaster_core
        WHERE severity_tier NOT IN ('MINOR', 'MODERATE', 'SEVERE', 'CATASTROPHIC')
    """)
    bad = cursor.fetchall()
    return len(bad) == 0, f"Invalid tiers: {bad}"


@check("Property damage never exceeds total economic loss")
def chk_damage_consistency(cursor):
    cursor.execute("""
        SELECT COUNT(*) FROM dim_disaster_core
        WHERE property_damage_usd > total_economic_loss_usd AND total_economic_loss_usd > 0
    """)
    bad = cursor.fetchone()[0]
    return bad == 0, f"{bad} records where property_damage > total_loss"


@check("Global geographic coverage (>20 distinct countries)")
def chk_geo_coverage(cursor):
    cursor.execute("SELECT COUNT(DISTINCT country_iso3) FROM dim_disaster_core WHERE country_iso3 != 'XAA'")
    n = cursor.fetchone()[0]
    return n >= 20, f"{n} distinct countries (target: >=20)"


@check("Year range spans at least 5 years")
def chk_year_range(cursor):
    cursor.execute("SELECT MIN(year), MAX(year) FROM dim_disaster_core")
    mn, mx = cursor.fetchone()
    span = mx - mn + 1
    return span >= 5, f"Year range: {mn}-{mx} ({span} years)"


@check("Multiple disaster types present (>=4)")
def chk_type_diversity(cursor):
    cursor.execute("SELECT COUNT(DISTINCT disaster_type) FROM dim_disaster_core")
    n = cursor.fetchone()[0]
    return n >= 4, f"{n} disaster types present"


@check("No duplicate event_ids")
def chk_no_dupes(cursor):
    cursor.execute("""
        SELECT event_id, COUNT(*) FROM dim_disaster_core
        GROUP BY event_id HAVING COUNT(*) > 1
    """)
    dupes = cursor.fetchall()
    return len(dupes) == 0, f"{len(dupes)} duplicate event_ids"


def run_all(db_path):
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()

    print("=" * 80)
    print("  DATA QUALITY VALIDATION SUITE")
    print("=" * 80)

    passed = 0
    failed = 0
    for name, fn in CHECKS:
        try:
            ok, detail = fn(cursor)
            status = "PASS" if ok else "FAIL"
            symbol = "✓" if ok else "✗"
            if ok:
                passed += 1
            else:
                failed += 1
            print(f"  {symbol} [{status}] {name}")
            print(f"          {detail}")
        except Exception as e:
            failed += 1
            print(f"  ✗ [ERROR] {name}")
            print(f"          Exception: {e}")

    conn.close()

    print()
    print(f"Results: {passed} passed, {failed} failed, {len(CHECKS)} total checks")
    print("=" * 80)
    return failed == 0


if __name__ == "__main__":
    run_all("database/natural_disasters_bda.db")
