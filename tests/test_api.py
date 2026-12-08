import pytest
from fastapi.testclient import TestClient

import disaster_intel.api as api_module
import disaster_intel.config as config


@pytest.fixture(scope="module")
def client(settings, built, monkeypatch_module):
    monkeypatch_module.setattr(config, "get_settings", lambda: settings)
    monkeypatch_module.setattr(api_module, "get_settings", lambda: settings)
    api_module._meta.cache_clear()
    with TestClient(api_module.app) as c:
        yield c
    api_module._meta.cache_clear()


@pytest.fixture(scope="module")
def monkeypatch_module():
    mp = pytest.MonkeyPatch()
    yield mp
    mp.undo()


@pytest.mark.parametrize(
    "url",
    [
        "/api/health", "/api/meta", "/api/kpis", "/api/kpis?hazards=TORNADO&hazards=FLOOD&year_from=2020",
        "/api/timeseries?grain=month&metric=loss", "/api/breakdown?dim=state&metric=fatalities",
        "/api/seasonality", "/api/severity-matrix", "/api/geo/grid?cell=2", "/api/geo/points",
        "/api/events?sort=total_economic_loss_usd&order=asc", "/api/events/NOAA-2", "/api/profiles/seismic",
        "/api/profiles/storm", "/api/profiles/wildfire", "/api/quality", "/api/schema", "/api/schema/storms/sample", "/api/ask/capabilities",
    ],
)
def test_get_endpoints(client, url):
    r = client.get(url)
    assert r.status_code == 200, r.text
    assert r.headers["x-content-type-options"] == "nosniff"


def test_validation_errors(client):
    assert client.get("/api/kpis?hazards=VOLCANO").status_code == 422
    assert client.get("/api/breakdown?dim=password").status_code == 422
    assert client.get("/api/events/does-not-exist").status_code == 404
    assert client.get("/api/schema/sqlite_master/sample").status_code == 404
    assert client.get("/api/nope").status_code == 404


def test_kpi_values(client):
    body = client.get("/api/kpis?states=Texas").json()
    assert body["events"] == 2 and body["loss_usd"] == 4e8


def test_csv_export(client):
    r = client.get("/api/events.csv?hazards=TORNADO")
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/csv")
    lines = r.text.strip().splitlines()
    assert lines[0].startswith("event_id,") and len(lines) == 4


def test_ask_and_sql(client):
    r = client.post("/api/ask", json={"question": "How many tornadoes in Texas?", "mode": "rules"})
    assert r.status_code == 200 and r.json()["rows"] == [[1]]
    r = client.post("/api/sql", json={"sql": "DELETE FROM disasters"})
    assert r.json()["status"] == "rejected"
    assert client.post("/api/ask", json={"question": "x" * 501}).status_code == 422


def test_benchmark(client):
    body = client.post("/api/benchmark?runs=1").json()
    assert body["consistent"] is True
    assert {e["engine"] for e in body["engines"]} >= {"DuckDB (in-memory)", "Polars (lazy Parquet scan)"}


def test_rate_limit(client):
    limiter = api_module.RateLimiter(limit=2, window_s=60)

    class Req:
        client = type("C", (), {"host": "1.2.3.4"})()

    limiter(Req())
    limiter(Req())
    with pytest.raises(api_module.HTTPException):
        limiter(Req())


def test_spa_fallback_without_build(client, monkeypatch, tmp_path):
    monkeypatch.setattr(api_module, "_dist", tmp_path / "missing_dist")
    r = client.get("/explore")
    assert r.status_code == 503 and "Frontend not built" in r.json()["detail"]
