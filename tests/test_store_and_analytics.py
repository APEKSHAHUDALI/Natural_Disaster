import pytest
from pydantic import ValidationError

from disaster_intel import analytics
from disaster_intel.filters import Filters
from disaster_intel.store import QueryTimeout, StoreError


@pytest.mark.parametrize(
    "sql",
    [
        "SELECT * FROM read_csv('/etc/passwd')",
        "COPY disasters TO '/tmp/leak.csv'",
        "ATTACH '/tmp/x.db' AS x",
        "SET enable_external_access = true",
        "INSTALL httpfs",
    ],
)
def test_sandbox_blocks_escape(store, sql):
    with pytest.raises(StoreError):
        store.run(sql)


def test_query_timeout(store):
    with pytest.raises(QueryTimeout):
        store.run("SELECT COUNT(*) FROM range(1000000000000) a, range(1000) b", timeout_s=0.3)


def test_row_cap(store):
    res = store.run("SELECT * FROM range(100)", max_rows=10)
    assert len(res.rows) == 10 and res.truncated


def test_filters_are_parameterised(store):
    f = Filters(states=["Texas' OR '1'='1"], q="'; DROP TABLE disasters; --")
    sql, params = f.where()
    assert "Texas" not in sql and "DROP" not in sql
    assert analytics.kpis(store, f)["events"] == 0
    assert store.count("disasters") == 14


def test_filters_validate_vocabulary():
    with pytest.raises(ValidationError):
        Filters(hazards=["VOLCANO"])
    with pytest.raises(ValidationError):
        Filters(countries=["U$A"])


def test_kpis_and_filters(store):
    all_ = analytics.kpis(store, Filters())
    assert all_["events"] == 14
    assert all_["fatalities"] == 45
    tx = analytics.kpis(store, Filters(states=["Texas"], year_from=2023))
    assert tx["events"] == 2
    assert tx["loss_usd"] == 4e8
    assert analytics.kpis(store, Filters(include_marine=False))["events"] == 13


def test_breakdowns(store):
    rows = analytics.breakdown(store, Filters(), "hazard")["rows"]
    assert {r["key"]: r["value"] for r in rows}["EARTHQUAKE"] == 6
    sev = analytics.breakdown(store, Filters(), "severity")["rows"]
    order = [r["key"] for r in sev]
    assert order == sorted(order, key=["MINOR", "MODERATE", "SEVERE", "CATASTROPHIC"].index)


def test_timeseries_dense(store):
    ts = analytics.timeseries(store, Filters(), "year", "events")
    assert ts["periods"] == [2018, 2019, 2020, 2021, 2022, 2023, 2024]
    for s in ts["series"]:
        assert len(s["values"]) == len(ts["periods"])


def test_event_detail_with_facts(store):
    d = analytics.event_detail(store, "NOAA-2")
    assert d["event"]["state_province"] == "Kentucky"
    assert d["storm"]["tornado_f_scale"] == "EF4"
    assert analytics.event_detail(store, "missing") is None


def test_seismic_profile(store):
    p = analytics.seismic_profile(store, Filters())
    assert p["stats"]["n"] == 6
    cum = [r["cumulative"] for r in p["magnitude_histogram"]]
    assert cum == sorted(cum, reverse=True) and cum[0] == 6


def test_events_paging_and_sort_whitelist(store):
    page = analytics.list_events(store, Filters(), sort="fatalities_total; DROP TABLE x", page=1, page_size=3)
    assert page["total"] == 14 and len(page["rows"]) == 3
    top = analytics.list_events(store, Filters(), sort="fatalities_total", order="desc", page_size=1)
    assert top["rows"][0]["event_id"] == "NOAA-2"


def test_real_lakehouse_integrity(real_store):
    assert real_store.count("disasters") == 263_943
    assert real_store.scalar("SELECT COUNT(DISTINCT event_id) FROM disasters") == 263_943
    assert real_store.scalar("SELECT COUNT(*) FROM disasters WHERE country_iso3 LIKE 'X%'") == 0
    assert real_store.scalar("SELECT COUNT(DISTINCT country_iso3) FROM disasters WHERE NOT is_marine") == 130
    wf = analytics.wildfire_profile(real_store, Filters())
    assert wf["stats"]["n"] == 10_204
    assert wf["stats"]["weather_matched"] > 3_000
    assert len(wf["correlations"]["post_fire_cascades"]) >= 1
    assert len(wf["correlations"]["state_cooccurrence"]) >= 5
