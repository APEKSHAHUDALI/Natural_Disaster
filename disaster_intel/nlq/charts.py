"""Infer a sensible chart for an arbitrary result set."""
from __future__ import annotations

NUMERIC_HINTS = ("events", "loss", "fatal", "injur", "count", "avg_", "total_", "magnitude", "depth", "value")


def _is_num(v) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def suggest_chart(columns: list[str], rows: list[list]) -> dict | None:
    if not rows or not columns:
        return None
    lower = [c.lower() for c in columns]
    numeric = [i for i in range(len(columns)) if all(_is_num(r[i]) or r[i] is None for r in rows[:50]) and any(_is_num(r[i]) for r in rows[:50])]
    if "latitude" in lower and "longitude" in lower:
        return {"type": "map", "lat": columns[lower.index("latitude")], "lon": columns[lower.index("longitude")]}
    if len(rows) == 1 and numeric and len(columns) <= 8:
        return {"type": "stat", "values": [columns[i] for i in numeric]}
    if "event_id" in lower or any(c.endswith("_id") for c in lower):
        return None  # individual events without coordinates: a table is the right view
    measures = [columns[i] for i in numeric if lower[i] not in ("year", "month", "latitude", "longitude", "tsunami_flag")]
    if not measures:
        return None
    for time_col in ("year", "month", "period"):
        if time_col in lower:
            x = columns[lower.index(time_col)]
            series = next((c for c in columns if c.lower() in ("disaster_type", "hazard", "state", "country")), None)
            if "difference" in lower and len(measures) >= 3:
                pair = [m for m in measures if m.lower() != "difference"][:2]
                return {"type": "bar", "x": x, "y": pair, "series": None}
            return {"type": "line" if len(rows) > 3 else "bar", "x": x, "y": measures[:2], "series": series}
    categorical = [i for i in range(len(columns)) if i not in numeric]
    if categorical and len(rows) <= 60:
        x = columns[categorical[0]]
        series = columns[categorical[1]] if len(categorical) > 1 else None
        return {"type": "bar", "x": x, "y": measures[:1], "series": series, "horizontal": len(rows) > 8}
    return None
