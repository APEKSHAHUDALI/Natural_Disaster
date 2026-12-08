import pytest

from disaster_intel.nlq.charts import suggest_chart
from disaster_intel.nlq.engine import NLQEngine
from disaster_intel.nlq.entities import EntityExtractor
from disaster_intel.nlq.guard import UnsafeSQL, guard_sql
from disaster_intel.nlq.sqlgen import lit

COUNTRIES = {"USA": "United States", "JPN": "Japan", "TON": "Tonga", "GEO": "Georgia", "PNG": "Papua New Guinea"}


@pytest.fixture(scope="module")
def ex():
    return EntityExtractor(COUNTRIES)


@pytest.fixture(scope="module")
def engine(store):
    return NLQEngine(store)


def test_us_pronoun_is_not_a_country(ex):
    e = ex.extract("Can you tell us about floods in Texas?")
    assert e.countries == [] and e.states == ["Texas"] and e.disaster_types == ["FLOOD"]


def test_us_and_uk_country_aliases(ex):
    e1 = ex.extract("Number of wildfires in india and in US")
    assert "USA" in e1.countries and e1.disaster_types == ["WILDFIRE"]
    e2 = ex.extract("How many wildfires in the us?")
    assert e2.countries == ["USA"]
    e3 = ex.extract("How many floods in UK?")
    assert e3.unknown_countries == ["GBR"]


def test_cascade_window_variants(ex):
    for q in (
        "Wildfires followed by floods within 7 days",
        "Wildfires followed by floods within 7-days",
        "Wildfires followed by floods within 7 das",
        "Wildfires followed by floods within seven days",
        "Wildfires followed by floods within a week",
    ):
        e = ex.extract(q)
        assert e.cascade == ("WILDFIRE", "FLOOD") and e.window_days == 7, (q, e)


def test_south_america_is_not_usa(ex):
    assert ex.extract("earthquakes in South America").countries == []


def test_west_virginia_is_not_virginia(ex):
    assert ex.extract("floods in West Virginia").states == ["West Virginia"]
    assert sorted(ex.extract("compare Virginia and West Virginia").states) == ["Virginia", "West Virginia"]


def test_dates_and_thresholds(ex):
    e = ex.extract("EF3+ tornadoes in May since 2021 with more than 2 deaths")
    assert e.ef_scale == ["EF3", "EF4", "EF5"]
    assert e.months == [5] and e.year_op == (">=", 2021) and e.fatalities_op == (">", 2)
    e = ex.extract("earthquakes with magnitude above 7 between 2019 and 2021")
    assert e.magnitude_op == (">", 7.0) and e.year_range == (2019, 2021)
    e = ex.extract("storms with wind gusts over 80 knots")
    assert ("wind_speed_gust_knots", ">", 80.0) in e.metric_ops


def test_unknown_country_recognised(ex):
    e = ex.extract("floods in France")
    assert e.unknown_countries == ["FRA"] and e.countries == []


def test_literal_escaping():
    assert lit("D'Entrecasteaux") == "'D''Entrecasteaux'"


@pytest.mark.parametrize(
    "sql",
    [
        "DROP TABLE disasters",
        "SELECT 1; DROP TABLE disasters",
        "SELECT * FROM read_parquet('/etc/*')",
        "SELECT * FROM sqlite_master",
        "SELECT * FROM main.disasters",
        "DELETE FROM disasters",
        "WITH x AS (SELECT 1) INSERT INTO disasters SELECT * FROM x",
    ],
)
def test_guard_rejects(sql):
    with pytest.raises(UnsafeSQL):
        guard_sql(sql)


def test_guard_adds_limit_but_keeps_aggregates():
    assert "LIMIT 100" in guard_sql("SELECT * FROM disasters", max_limit=100)
    assert guard_sql("SELECT COUNT(*) FROM disasters") == "SELECT COUNT(*) FROM disasters"
    assert guard_sql("SELECT * FROM disasters LIMIT 5") == "SELECT * FROM disasters LIMIT 5"
    cte = "WITH t AS (SELECT disaster_type FROM disasters) SELECT * FROM t LIMIT 3"
    assert guard_sql(cte) == cte


@pytest.mark.parametrize(
    "question, status, check",
    [
        ("How many tornadoes hit Texas in 2023?", "ok", lambda r: r["rows"] == [[1]]),
        ("How many earthquakes in Japan?", "ok", lambda r: r["rows"] == [[1]]),
        ("Top 5 deadliest tornadoes", "ok", lambda r: r["rows"][0][0] == "NOAA-2"),
        ("Total property damage from floods", "ok", lambda r: r["rows"][0][0] == 6.05e6),
        ("What is the average earthquake magnitude?", "ok", lambda r: r["columns"][0] == "avg_magnitude"),
        ("Show disasters by state", "ok", lambda r: r["columns"][0] == "state"),
        ("Compare Texas and Kentucky", "ok", lambda r: r["intent"] == "COMPARE"),
        (
            "compare the annual number of severe storms and floods, and identify the year with the largest difference",
            "ok",
            lambda r: r["intent"] == "COMPARE" and "year" in r["columns"] and "difference" in r["columns"] and "largest difference" in r["explanation"],
        ),
        (
            "compare the annual economic loss of Texas and Kentucky, and find the year with the largest difference",
            "ok",
            lambda r: r["intent"] == "COMPARE" and "year" in r["columns"] and "difference" in r["columns"],
        ),
        ("Which year had the most tornadoes?", "ok", lambda r: r["intent"] == "ORDER_RANK" and r["columns"][0] == "year"),
        ("Show yearly disaster trends", "ok", lambda r: r["chart"]["type"] == "line"),
        ("Which month has the most tornadoes?", "ok", lambda r: r["intent"] == "SEASONAL"),
        ("Floods in France", "no_data", lambda r: "France" in r["explanation"]),
        ("How many floods in Japan?", "no_data", lambda r: "Japan" in r["explanation"]),
        ("Volcanoes in California", "no_data", lambda r: "volcan" in r["explanation"]),
        ("How many wildfires in California?", "no_data", lambda r: "California" in r["explanation"]),
        ("What's the GDP of Texas?", "unsupported", lambda r: True),
        ("What is the weather forecast for tomorrow?", "out_of_scope", lambda r: True),
        ("DROP TABLE disasters", "rejected", lambda r: r["sql"] is None),
        ("", "clarify", lambda r: True),
        ("Earthquakes in the D'Entrecasteaux Islands", "ok", lambda r: True),
    ],
)
def test_engine_answers(engine, store, question, status, check):
    r = engine.ask(question, mode="rules")
    assert r["status"] == status, r
    assert check(r), r
    assert store.count("disasters") == 14


def test_engine_reports_earthquake_caveat(engine):
    r = engine.ask("Total fatalities from earthquakes", mode="rules")
    assert any("no loss or casualty" in c for c in r["caveats"])


def test_llm_mode_without_key_falls_back(engine):
    r = engine.ask("How many floods?", mode="llm")
    assert r["provider"] == "rules" and r["status"] == "ok"
    assert r["warnings"]


def test_run_sql(engine):
    assert engine.run_sql("SELECT * FROM read_csv('/etc/passwd')")["status"] == "rejected"
    ok = engine.run_sql("SELECT disaster_type, COUNT(*) AS n FROM disasters GROUP BY 1 ORDER BY 2 DESC")
    assert ok["status"] == "ok" and ok["rows"][0] == ["EARTHQUAKE", 6]


def test_chart_suggestions():
    assert suggest_chart(["events"], [[5]])["type"] == "stat"
    assert suggest_chart(["year", "events"], [[2018, 1], [2019, 2], [2020, 3], [2021, 4]])["type"] == "line"
    assert suggest_chart(["state", "events"], [["TX", 3], ["OK", 2]])["type"] == "bar"
    assert suggest_chart(["event_id", "latitude", "longitude"], [["a", 1.0, 2.0]])["type"] == "map"
    assert suggest_chart([], []) is None


def test_real_lakehouse_wildfire_nlq(real_store):
    real_engine = NLQEngine(real_store)
    r = real_engine.ask("How many wildfires in California?", mode="rules")
    assert r["status"] == "ok" and r["rows"][0][0] > 500
    top = real_engine.ask("Top 5 wildfires by acres burned", mode="rules")
    assert top["status"] == "ok" and len(top["rows"]) == 5
    cascade_state = real_engine.ask(
        "Find all wildfires followed by floods within 55 km and 365 days, grouped by state.", mode="rules"
    )
    assert cascade_state["status"] == "ok" and cascade_state["intent"] == "CASCADE"
    assert cascade_state["columns"][:4] == ["state", "wildfires_followed", "subsequent_floods", "cascade_pairs"]
    assert cascade_state["row_count"] > 10
    cascade_rev = real_engine.ask(
        "wildfires preceded by severe storms within 80 km and 7 days, grouped by state", mode="rules"
    )
    assert cascade_rev["status"] == "ok" and cascade_rev["intent"] == "CASCADE"
    assert cascade_rev["columns"][1:3] == ["severe_storms_followed", "subsequent_wildfires"]
    co = real_engine.ask(
        "Identify states where wildfire, flood and severe storm events occurred within the same year.", mode="rules"
    )
    assert co["status"] == "ok" and co["intent"] == "CO_OCCURRENCE"
    assert co["columns"][:2] == ["state", "matching_years"]
    assert all(r[5] > 0 and r[6] > 0 and r[7] > 0 for r in co["rows"])
    # Global non-US multi-hazard queries
    for q_global in (
        "How many floods in India?",
        "How many landslides in India?",
        "How many tornadoes in Canada?",
        "How many hail events in Canada?",
    ):
        rg = real_engine.ask(q_global, mode="rules")
        assert rg["status"] == "ok" and rg["rows"][0][0] > 0, (q_global, rg)
    # Multi-country & US alias queries
    multi = real_engine.ask("Number of wildfires in india and in US", mode="rules")
    assert multi["status"] == "ok" and multi["columns"][0] == "country"
    by_country = {row[0]: row[1] for row in multi["rows"]}
    assert by_country["India"] == 9 and by_country["United States"] > 9000
    us_only = real_engine.ask("How many wildfires in US?", mode="rules")
    assert us_only["status"] == "ok" and us_only["rows"][0][0] == by_country["United States"]
    uk = real_engine.ask("How many floods in UK?", mode="rules")
    assert uk["status"] == "no_data" and "United Kingdom" in uk["explanation"]
    wf_risk = real_engine.ask("Wildfires with fire weather risk score above 75", mode="rules")
    assert wf_risk["status"] == "ok" and wf_risk["intent"] == "FILTER"
    assert "fire_weather_risk_score" in wf_risk["columns"]
    wf_acres = real_engine.ask("Wildfires with more than 100,000 acres burned", mode="rules")
    assert wf_acres["status"] == "ok" and all(row[wf_acres["columns"].index("acres_burned")] > 100_000 for row in wf_acres["rows"])
    multi_sum = real_engine.ask("Total economic loss from wildfires in California and Texas", mode="rules")
    assert multi_sum["status"] == "ok" and multi_sum["columns"][:2] == ["state", "events"] and len(multi_sum["rows"]) == 2
