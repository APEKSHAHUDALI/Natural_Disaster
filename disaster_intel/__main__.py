"""Command-line interface: ``python -m disaster_intel <command>``."""
from __future__ import annotations

import argparse
import json
import logging
import sys


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="disaster_intel", description="Disaster Intelligence Lakehouse")
    sub = parser.add_subparsers(dest="cmd", required=True)
    p_fetch = sub.add_parser("fetch-db", help="download the silver SQLite database from Google Drive")
    p_fetch.add_argument("--force", action="store_true")
    p_build = sub.add_parser("build", help="rebuild the gold Parquet lakehouse from the silver database")
    p_build.add_argument("--checksum", action="store_true", help="record the source SHA-256 in the manifest")
    sub.add_parser("quality", help="run the data-quality suite against the gold layer")
    p_ask = sub.add_parser("ask", help="answer a natural-language question")
    p_ask.add_argument("question", nargs="+")
    p_ask.add_argument("--mode", choices=["auto", "rules", "llm"], default="auto")
    sub.add_parser("bench", help="run the engine benchmark")
    p_serve = sub.add_parser("serve", help="run the API + frontend")
    p_serve.add_argument("--host", default="127.0.0.1")
    p_serve.add_argument("--port", type=int, default=8000)
    p_serve.add_argument("--reload", action="store_true")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

    if args.cmd == "fetch-db":
        from .pipeline.fetch import fetch_db

        print(fetch_db(force=args.force))
    elif args.cmd == "build":
        from .pipeline.build import build

        manifest = build(verify_checksum=args.checksum)
        print(json.dumps({k: manifest[k] for k in ("tables", "severity_reclassified", "build_seconds")}, indent=2))
    elif args.cmd == "quality":
        from .pipeline.quality import run_checks
        from .store import Store

        report = run_checks(Store().cursor())
        for c in report["checks"]:
            mark = "PASS" if c["passed"] else ("WARN" if c["severity"] == "warning" else "FAIL")
            print(f"  [{mark}] {c['name']}\n         {c['detail']}")
        s = report["summary"]
        print(f"\n{s['total']} checks, {s['failed']} failed, {s['warnings']} warnings")
        return 0 if report["passed"] else 1
    elif args.cmd == "ask":
        from .nlq.engine import NLQEngine
        from .store import Store

        res = NLQEngine(Store()).ask(" ".join(args.question), args.mode)
        print(json.dumps({k: res[k] for k in ("status", "intent", "explanation", "sql", "columns", "row_count", "caveats")}, indent=2))
        for row in res["rows"][:20]:
            print(row)
    elif args.cmd == "bench":
        from .benchmark import run_benchmark
        from .store import Store

        print(json.dumps(run_benchmark(Store()), indent=2))
    elif args.cmd == "serve":
        import uvicorn

        uvicorn.run("disaster_intel.api:app", host=args.host, port=args.port, reload=args.reload)
    return 0


if __name__ == "__main__":
    sys.exit(main())
