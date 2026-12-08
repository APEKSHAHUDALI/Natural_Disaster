"""FastAPI application: REST API + single-page frontend."""
from __future__ import annotations

import csv
import io
import logging
import threading
import time
from collections import defaultdict, deque
from contextlib import asynccontextmanager
from functools import lru_cache
from typing import Annotated, Literal

from fastapi import Depends, FastAPI, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from pydantic import BaseModel, Field

from . import __version__, analytics
from .benchmark import run_benchmark
from .config import get_settings
from .filters import Filters
from .nlq.engine import NLQEngine
from .pipeline.quality import run_checks
from .store import Store, StoreError

log = logging.getLogger("disaster_intel.api")


# --------------------------------------------------------------------------- state
class AppState:
    store: Store
    nlq: NLQEngine
    started: float


state = AppState()


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    state.store = Store(settings)
    state.nlq = NLQEngine(state.store, settings)
    state.started = time.time()
    _quality.cache_clear()
    log.info("API ready (store %.0f ms, intent backend %s)", state.store.load_ms, state.nlq.classifier.backend)
    yield


app = FastAPI(
    title="Disaster Intelligence Lakehouse API",
    version=__version__,
    lifespan=lifespan,
    docs_url="/api/docs",
    redoc_url=None,
    openapi_url="/api/openapi.json",
)
app.add_middleware(GZipMiddleware, minimum_size=1024)
app.add_middleware(
    CORSMiddleware,
    allow_origins=list(get_settings().cors_origins),
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type"],
)


@app.middleware("http")
async def security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    if request.url.path.startswith("/api/"):
        response.headers.setdefault("Cache-Control", "no-store")
    return response


@app.exception_handler(StoreError)
async def store_error(_: Request, exc: StoreError):
    return JSONResponse(status_code=400, content={"detail": str(exc)})


# --------------------------------------------------------------------------- rate limiting
class RateLimiter:
    """Sliding-window limiter for expensive endpoints (per client IP)."""

    def __init__(self, limit: int, window_s: float) -> None:
        self.limit, self.window = limit, window_s
        self._hits: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def __call__(self, request: Request) -> None:
        key = request.client.host if request.client else "anon"
        now = time.monotonic()
        with self._lock:
            hits = self._hits[key]
            while hits and now - hits[0] > self.window:
                hits.popleft()
            if len(hits) >= self.limit:
                raise HTTPException(status_code=429, detail="Too many requests; slow down.")
            hits.append(now)


ask_limit = RateLimiter(limit=30, window_s=60)
bench_limit = RateLimiter(limit=6, window_s=60)

FiltersQ = Annotated[Filters, Query()]


def get_store() -> Store:
    return state.store


StoreDep = Annotated[Store, Depends(get_store)]


# --------------------------------------------------------------------------- endpoints
@app.get("/api/health", tags=["system"])
def health(store: StoreDep) -> dict:
    return {
        "status": "ok",
        "version": __version__,
        "events": store.count("disasters"),
        "uptime_s": round(time.time() - state.started, 1),
        "store_load_ms": round(store.load_ms, 1),
        "nlq": state.nlq.capabilities(),
    }


@lru_cache(maxsize=1)
def _meta() -> dict:
    return analytics.meta(state.store)


@app.get("/api/meta", tags=["analytics"])
def meta() -> dict:
    return _meta()


@app.get("/api/kpis", tags=["analytics"])
def kpis(store: StoreDep, f: FiltersQ) -> dict:
    return analytics.kpis(store, f)


@app.get("/api/timeseries", tags=["analytics"])
def timeseries(
    store: StoreDep,
    f: FiltersQ,
    grain: Literal["year", "month"] = "year",
    metric: analytics.Metric = "events",
) -> dict:
    return analytics.timeseries(store, f, grain, metric)


@app.get("/api/breakdown", tags=["analytics"])
def breakdown(
    store: StoreDep,
    f: FiltersQ,
    dim: analytics.Dimension = "hazard",
    metric: analytics.Metric = "events",
    limit: int = Query(25, ge=1, le=200),
) -> dict:
    return analytics.breakdown(store, f, dim, metric, limit)


@app.get("/api/seasonality", tags=["analytics"])
def seasonality(store: StoreDep, f: FiltersQ) -> dict:
    return analytics.seasonality(store, f)


@app.get("/api/severity-matrix", tags=["analytics"])
def severity_matrix(store: StoreDep, f: FiltersQ) -> dict:
    return analytics.severity_matrix(store, f)


@app.get("/api/geo/grid", tags=["geo"])
def geo_grid(
    store: StoreDep,
    f: FiltersQ,
    cell: float = Query(1.0, ge=0.1, le=10),
    lat_min: float | None = Query(None, ge=-90, le=90),
    lat_max: float | None = Query(None, ge=-90, le=90),
    lon_min: float | None = Query(None, ge=-180, le=180),
    lon_max: float | None = Query(None, ge=-180, le=180),
) -> dict:
    return analytics.geo_grid(store, f, cell, lat_min, lat_max, lon_min, lon_max)


@app.get("/api/geo/points", tags=["geo"])
def geo_points(
    store: StoreDep,
    f: FiltersQ,
    limit: int = Query(1500, ge=1, le=10000),
    lat_min: float | None = Query(None, ge=-90, le=90),
    lat_max: float | None = Query(None, ge=-90, le=90),
    lon_min: float | None = Query(None, ge=-180, le=180),
    lon_max: float | None = Query(None, ge=-180, le=180),
) -> dict:
    return analytics.geo_points(store, f, limit, lat_min, lat_max, lon_min, lon_max)


@app.get("/api/events", tags=["events"])
def events(
    store: StoreDep,
    f: FiltersQ,
    sort: str = "start_time_utc",
    order: Literal["asc", "desc"] = "desc",
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=500),
) -> dict:
    return analytics.list_events(store, f, sort, order, page, page_size)


@app.get("/api/events.csv", tags=["events"])
def events_csv(store: StoreDep, f: FiltersQ, limit: int = Query(50_000, ge=1, le=250_000)) -> StreamingResponse:
    where, params = f.where()
    cur = store.cursor().execute(
        f"SELECT * EXCLUDE (severity_tier_source) FROM disasters {where} ORDER BY start_time_utc DESC LIMIT ?",
        [*params, limit],
    )
    cols = [d[0] for d in cur.description]

    def rows():
        buf = io.StringIO()
        writer = csv.writer(buf)
        writer.writerow(cols)
        while batch := cur.fetchmany(5000):
            writer.writerows(batch)
            yield buf.getvalue()
            buf.seek(0)
            buf.truncate(0)
        yield buf.getvalue()

    return StreamingResponse(
        rows(), media_type="text/csv", headers={"Content-Disposition": 'attachment; filename="disaster_events.csv"'}
    )


@app.get("/api/events/{event_id}", tags=["events"])
def event_detail(store: StoreDep, event_id: str) -> dict:
    if len(event_id) > 64:
        raise HTTPException(status_code=400, detail="invalid event id")
    detail = analytics.event_detail(store, event_id)
    if detail is None:
        raise HTTPException(status_code=404, detail=f"event {event_id} not found")
    return detail


@app.get("/api/profiles/seismic", tags=["profiles"])
def seismic(store: StoreDep, f: FiltersQ) -> dict:
    return analytics.seismic_profile(store, f)


@app.get("/api/profiles/storm", tags=["profiles"])
def storm(store: StoreDep, f: FiltersQ) -> dict:
    return analytics.storm_profile(store, f)


@app.get("/api/profiles/wildfire", tags=["profiles"])
def wildfire(store: StoreDep, f: FiltersQ) -> dict:
    return analytics.wildfire_profile(store, f)


@lru_cache(maxsize=1)
def _quality() -> dict:
    return run_checks(state.store.cursor(), state.store.settings)


@app.get("/api/quality", tags=["lakehouse"])
def quality() -> dict:
    return _quality()


@app.get("/api/schema", tags=["lakehouse"])
def schema(store: StoreDep) -> dict:
    return {"tables": store.describe(), "manifest": _meta().get("manifest")}


@app.get("/api/schema/{table}/sample", tags=["lakehouse"])
def table_sample(store: StoreDep, table: str, limit: int = Query(25, ge=1, le=200)) -> dict:
    allowed = {
        "disasters", "earthquake_metrics", "storm_metrics", "wildfire_metrics",
        "weather_observations", "earthquakes", "storms", "wildfires",
    }
    if table not in allowed:
        raise HTTPException(status_code=404, detail="unknown table")
    res = store.run(f"SELECT * FROM {table} LIMIT {int(limit)}")
    return {"columns": res.columns, "rows": res.rows}


@app.post("/api/benchmark", tags=["lakehouse"], dependencies=[Depends(bench_limit)])
def benchmark(store: StoreDep, runs: int = Query(5, ge=1, le=20)) -> dict:
    return run_benchmark(store, runs=runs)


class AskRequest(BaseModel):
    question: str = Field(..., max_length=500)
    mode: Literal["auto", "rules", "llm"] = "auto"


class SQLRequest(BaseModel):
    sql: str = Field(..., max_length=8000)


@app.get("/api/ask/capabilities", tags=["nlq"])
def ask_capabilities() -> dict:
    return state.nlq.capabilities()


@app.post("/api/ask", tags=["nlq"], dependencies=[Depends(ask_limit)])
def ask(body: AskRequest) -> dict:
    return state.nlq.ask(body.question, body.mode)


@app.post("/api/sql", tags=["nlq"], dependencies=[Depends(ask_limit)])
def run_sql(body: SQLRequest) -> dict:
    return state.nlq.run_sql(body.sql)


# --------------------------------------------------------------------------- frontend
_dist = get_settings().frontend_dist


@app.get("/{path:path}", include_in_schema=False)
def spa(path: str):
    if path.startswith("api/"):
        raise HTTPException(status_code=404, detail="not found")
    if not _dist.exists():
        return JSONResponse(
            {"detail": "Frontend not built. Run `npm --prefix frontend ci && npm --prefix frontend run build`, "
             "or use the dev server on :5173.", "api_docs": "/api/docs"},
            status_code=503,
        )
    candidate = (_dist / path).resolve()
    if path and candidate.is_file() and _dist.resolve() in candidate.parents:
        headers = {"Cache-Control": "public, max-age=31536000, immutable"} if "/assets/" in f"/{path}" else {}
        return FileResponse(candidate, headers=headers)
    return FileResponse(_dist / "index.html", headers={"Cache-Control": "no-cache"})
