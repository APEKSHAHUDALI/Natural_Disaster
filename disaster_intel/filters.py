"""Validated global filters compiled to *parameterised* SQL.

The legacy UI interpolated filter values straight into SQL strings
(``f"AND country_name = '{c}'"``); here every value is a bound parameter and
every enumerated value is validated against a closed vocabulary.
"""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field, field_validator

HazardType = Literal["EARTHQUAKE", "FLOOD", "TORNADO", "SEVERE_STORM", "HAIL", "LANDSLIDE", "WILDFIRE"]
SeverityTier = Literal["MINOR", "MODERATE", "SEVERE", "CATASTROPHIC"]
HAZARDS: tuple[str, ...] = ("SEVERE_STORM", "HAIL", "FLOOD", "EARTHQUAKE", "TORNADO", "WILDFIRE", "LANDSLIDE")
TIERS: tuple[str, ...] = ("MINOR", "MODERATE", "SEVERE", "CATASTROPHIC")


class Filters(BaseModel):
    hazards: list[HazardType] = Field(default_factory=list, description="Empty = all hazards")
    severity: list[SeverityTier] = Field(default_factory=list, description="Empty = all tiers")
    year_from: int | None = Field(default=None, ge=1900, le=2100)
    year_to: int | None = Field(default=None, ge=1900, le=2100)
    countries: list[str] = Field(default_factory=list, description="ISO3 codes")
    states: list[str] = Field(default_factory=list, max_length=60)
    min_fatalities: int | None = Field(default=None, ge=0)
    min_loss_usd: float | None = Field(default=None, ge=0)
    include_marine: bool = True
    q: str | None = Field(default=None, max_length=120, description="Free-text search on name/location")

    @field_validator("countries")
    @classmethod
    def _iso3(cls, v: list[str]) -> list[str]:
        out = []
        for code in v:
            code = code.strip().upper()
            if len(code) != 3 or not code.isalpha():
                raise ValueError(f"invalid ISO3 code: {code!r}")
            out.append(code)
        return out

    def where(self, alias: str = "") -> tuple[str, list]:
        """Return ``(sql_fragment, params)``; fragment starts with ``WHERE`` or is empty."""
        p = f"{alias}." if alias else ""
        clauses: list[str] = []
        params: list = []
        if self.hazards:
            clauses.append(f"{p}disaster_type IN ({', '.join('?' * len(self.hazards))})")
            params += self.hazards
        if self.severity:
            clauses.append(f"{p}severity_tier IN ({', '.join('?' * len(self.severity))})")
            params += self.severity
        if self.year_from is not None:
            clauses.append(f"{p}year >= ?")
            params.append(self.year_from)
        if self.year_to is not None:
            clauses.append(f"{p}year <= ?")
            params.append(self.year_to)
        if self.countries:
            clauses.append(f"{p}country_iso3 IN ({', '.join('?' * len(self.countries))})")
            params += self.countries
        if self.states:
            clauses.append(f"{p}state_province IN ({', '.join('?' * len(self.states))})")
            params += self.states
        if self.min_fatalities is not None:
            clauses.append(f"{p}fatalities_total >= ?")
            params.append(self.min_fatalities)
        if self.min_loss_usd is not None:
            clauses.append(f"{p}total_economic_loss_usd >= ?")
            params.append(self.min_loss_usd)
        if not self.include_marine:
            clauses.append(f"NOT {p}is_marine")
        if self.q:
            # contains() is a literal substring match: no LIKE wildcards to escape.
            clauses.append(
                f"(contains(lower(coalesce({p}event_name, '')), ?)"
                f" OR contains(lower(coalesce({p}location_desc, '')), ?)"
                f" OR contains(lower(coalesce({p}country_name, '')), ?)"
                f" OR contains(lower(coalesce({p}state_province, '')), ?)"
                f" OR contains(lower({p}event_id), ?))"
            )
            needle = self.q.strip().lower()
            params += [needle, needle, needle, needle, needle]
        return ("WHERE " + " AND ".join(clauses)) if clauses else "", params

    def and_where(self, extra: str, alias: str = "") -> tuple[str, list]:
        sql, params = self.where(alias)
        return (f"{sql} AND {extra}" if sql else f"WHERE {extra}"), params
