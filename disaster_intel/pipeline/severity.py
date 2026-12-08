"""Transparent, hazard-aware severity model.

The legacy ``severity_tier`` had two systematic defects:

* every earthquake with USGS ``tsunami=1`` was tagged CATASTROPHIC — that flag
  only means the event lies in an oceanic region where tsunami messaging
  applies, so 514 routine M5.0 events were "catastrophic";
* every tornado was floored at SEVERE, so all 3,965 EF0 tornadoes were SEVERE.

The tier is now the maximum of three independent signals, and the signals
that fired are recorded in ``severity_drivers`` so every tier is explainable.
The legacy value is kept as ``severity_tier_source`` for lineage.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

TIERS = ["MINOR", "MODERATE", "SEVERE", "CATASTROPHIC"]
TIER_RANK = {t: i for i, t in enumerate(TIERS)}

# (column, threshold, tier, driver label) — evaluated with ">=".
IMPACT_RULES: list[tuple[str, float, int, str]] = [
    ("fatalities_total", 10, 3, "fatalities>=10"),
    ("total_economic_loss_usd", 50e6, 3, "loss>=$50M"),
    ("fatalities_total", 1, 2, "fatalities>=1"),
    ("injuries_total", 10, 2, "injuries>=10"),
    ("total_economic_loss_usd", 5e6, 2, "loss>=$5M"),
    ("injuries_total", 1, 1, "injuries>=1"),
    ("total_economic_loss_usd", 100e3, 1, "loss>=$100K"),
]

EF_RANK = {"EF2": 1, "EF3": 2, "EF4": 3, "EF5": 3}
PAGER_RANK = {"yellow": 1, "orange": 2, "red": 3}


def _rank_from_rules(df: pd.DataFrame) -> tuple[np.ndarray, list[list[str]]]:
    n = len(df)
    rank = np.zeros(n, dtype=np.int8)
    drivers: list[list[str]] = [[] for _ in range(n)]
    for col, thr, tier, label in IMPACT_RULES:
        hit = (df[col].fillna(0).to_numpy() >= thr) & (rank <= tier)
        idx = np.flatnonzero(hit)
        for i in idx:
            if rank[i] < tier:
                drivers[i] = []
            drivers[i].append(label)
        rank[idx] = tier
    return rank, drivers


def _bump(rank: np.ndarray, drivers: list[list[str]], tier: np.ndarray, label: pd.Series) -> None:
    for i in np.flatnonzero(tier > 0):
        t = tier[i]
        if t > rank[i]:
            rank[i] = t
            drivers[i] = [label.iat[i]]
        elif t == rank[i]:
            drivers[i].append(label.iat[i])


def compute_severity(
    core: pd.DataFrame,
    quakes: pd.DataFrame,
    storms: pd.DataFrame,
    wildfires: pd.DataFrame | None = None,
) -> pd.DataFrame:
    """Return ``core`` with ``severity_tier`` and ``severity_drivers`` recomputed."""
    df = core.copy()
    df["fatalities_total"] = df["fatalities_direct"].fillna(0) + df["fatalities_indirect"].fillna(0)
    df["injuries_total"] = df["injuries_direct"].fillna(0) + df["injuries_indirect"].fillna(0)
    rank, drivers = _rank_from_rules(df)

    # Hazard intensity: earthquakes (PAGER alert, magnitude).
    q = df[["event_id"]].merge(quakes[["event_id", "magnitude", "alert_level"]], on="event_id", how="left")
    pager = q["alert_level"].map(PAGER_RANK).fillna(0).to_numpy(dtype=np.int8)
    _bump(rank, drivers, pager, "pager=" + q["alert_level"].fillna(""))
    mag = q["magnitude"].to_numpy(dtype=float)
    mag_tier = np.select([mag >= 8.0, mag >= 7.0, mag >= 6.0], [3, 2, 1], 0).astype(np.int8)
    _bump(rank, drivers, mag_tier, "M" + q["magnitude"].round(1).astype(str) + "+")

    # Hazard intensity: tornado EF scale, hail size, wind gust.
    s = df[["event_id"]].merge(
        storms[["event_id", "tornado_f_scale", "hail_size_inches", "wind_speed_gust_knots"]],
        on="event_id",
        how="left",
    )
    ef = s["tornado_f_scale"].map(EF_RANK).fillna(0).to_numpy(dtype=np.int8)
    _bump(rank, drivers, ef, s["tornado_f_scale"].fillna("").astype(str))
    hail = s["hail_size_inches"].to_numpy(dtype=float)
    hail_tier = np.select([hail >= 4.0, hail >= 2.0], [2, 1], 0).astype(np.int8)
    _bump(rank, drivers, hail_tier, pd.Series(np.where(hail >= 4.0, "hail>=4in", "hail>=2in")))
    wind = s["wind_speed_gust_knots"].to_numpy(dtype=float)
    wind_tier = np.where(wind >= 80, 1, 0).astype(np.int8)
    _bump(rank, drivers, wind_tier, pd.Series(["wind>=80kt"] * len(df)))

    # Hazard intensity: wildfire burned acreage.
    if wildfires is not None and len(wildfires):
        w = df[["event_id"]].merge(wildfires[["event_id", "acres_burned"]], on="event_id", how="left")
        acres = w["acres_burned"].fillna(0).to_numpy(dtype=float)
        wf_tier = np.select([acres >= 100_000, acres >= 25_000, acres >= 5_000], [3, 2, 1], 0).astype(np.int8)
        wf_label = pd.Series(
            np.select([acres >= 100_000, acres >= 25_000, acres >= 5_000], ["acres>=100K", "acres>=25K", "acres>=5K"], "")
        )
        _bump(rank, drivers, wf_tier, wf_label)

    df["severity_tier"] = pd.Categorical.from_codes(rank, categories=TIERS).astype(str)
    df["severity_drivers"] = [";".join(d) if d else "baseline" for d in drivers]
    return df
