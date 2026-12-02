"""Geographic reference data and resolution of USGS place labels.

USGS ``place`` strings ("161 km NW of Neiafu, Tonga", "Mid-Atlantic Ridge",
"10 km SW of Ridgecrest, CA") were previously stored verbatim as
``country_name`` with a placeholder ISO3 code ``XAA`` for 135 different
labels, including real countries (Brazil, Vietnam, Norway...), US states
("CA", "OR") and ocean features. This module turns each label into a real
ISO 3166 country, a US state, or an explicit marine/remote region.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from functools import lru_cache

import pycountry

US_STATES: dict[str, str] = {
    "AL": "Alabama", "AK": "Alaska", "AZ": "Arizona", "AR": "Arkansas", "CA": "California",
    "CO": "Colorado", "CT": "Connecticut", "DE": "Delaware", "FL": "Florida", "GA": "Georgia",
    "HI": "Hawaii", "ID": "Idaho", "IL": "Illinois", "IN": "Indiana", "IA": "Iowa",
    "KS": "Kansas", "KY": "Kentucky", "LA": "Louisiana", "ME": "Maine", "MD": "Maryland",
    "MA": "Massachusetts", "MI": "Michigan", "MN": "Minnesota", "MS": "Mississippi",
    "MO": "Missouri", "MT": "Montana", "NE": "Nebraska", "NV": "Nevada", "NH": "New Hampshire",
    "NJ": "New Jersey", "NM": "New Mexico", "NY": "New York", "NC": "North Carolina",
    "ND": "North Dakota", "OH": "Ohio", "OK": "Oklahoma", "OR": "Oregon", "PA": "Pennsylvania",
    "RI": "Rhode Island", "SC": "South Carolina", "SD": "South Dakota", "TN": "Tennessee",
    "TX": "Texas", "UT": "Utah", "VT": "Vermont", "VA": "Virginia", "WA": "Washington",
    "WV": "West Virginia", "WI": "Wisconsin", "WY": "Wyoming", "DC": "District of Columbia",
    "PR": "Puerto Rico",
}
US_STATE_NAMES = {v.lower(): v for v in US_STATES.values()}

# US territories NOAA reports under the United States.
US_TERRITORIES = {"Puerto Rico", "Guam", "American Samoa", "Virgin Islands", "U.S. Virgin Islands"}

# Labels that pycountry cannot resolve by name, or resolves wrongly.
_OVERRIDES: dict[str, str | None] = {
    "russia": "RUS", "iran": "IRN", "taiwan": "TWN", "vietnam": "VNM", "laos": "LAO",
    "syria": "SYR", "bolivia": "BOL", "venezuela": "VEN", "turkey": "TUR", "turkiye": "TUR",
    "south korea": "KOR", "north korea": "PRK", "tanzania": "TZA", "moldova": "MDA",
    "democratic republic of the congo": "COD", "republic of the congo": "COG", "congo": "COG",
    "micronesia": "FSM", "federated states of micronesia": "FSM",
    "u.s. virgin islands": "VIR", "virgin islands": "VIR", "british virgin islands": "VGB",
    "mariana islands": "MNP", "northern mariana islands": "MNP",
    "south sandwich islands": "SGS", "south georgia island": "SGS", "south georgia rise": "SGS",
    "south georgia and the south sandwich islands": "SGS",
    "saint helena": "SHN", "ascension island": "SHN", "tristan da cunha": "SHN",
    "north of ascension island": "SHN",
    "svalbard": "SJM", "jan mayen island": "SJM", "svalbard and jan mayen": "SJM", "north of svalbard": "SJM",
    "easter island": "CHL", "southeast of easter island": "CHL",
    "azores islands": "PRT", "macquarie island": "AUS", "west of macquarie island": "AUS",
    "north of macquarie island": "AUS",
    "prince edward islands": "ZAF", "crozet islands": "ATF", "french southern territories": "ATF",
    "bouvet island": "BVT", "pitcairn islands": "PCN", "falkland islands": "FLK",
    "socotra": "YEM", "revilla gigedo islands": "MEX", "chagos archipelago": "IOT",
    "d'entrecasteaux islands": "PNG", "santa cruz islands": "SLB", "balleny islands": "ATA",
    "south shetland islands": "ATA", "kiribati": "KIR", "palau": "PLW",
    "mauritius - reunion": "MUS", "western xizang": "CHN", "xizang": "CHN",
    "tajikistan-xinjiang border": "TJK", "kyrgyzstan-xinjiang border": "KGZ",
    "kahramanmaras earthquake sequence": "TUR", "philippine islands": "PHL",
    "east of the philippine islands": "PHL", "eastern greenland": "GRL",
    "near the north coast of greenland": "GRL", "north of severnaya zemlya": "RUS",
    "east of severnaya zemlya": "RUS", "loyalty islands": "NCL",
    "mx": "MEX", "mexico": "MEX", "united kingdom": "GBR", "uk": "GBR", "united states": "USA",
    "cape verde": "CPV", "cabo verde": "CPV",
    "georgia": "GEO",  # USGS "Georgia" label (no state context) is the country
}

# Ocean basins, ridges and other non-sovereign features -> marine regions.
_MARINE_PATTERNS = re.compile(
    r"\b(ridge|rise|sea|ocean|gulf|strait|passage|trench|fracture zone|triple junction|basin|"
    r"bay of|oceanic event|off the coast|south of africa|southwest of africa|leeward islands|"
    r"southeast of the loyalty islands)\b",
    re.IGNORECASE,
)
_US_SEQUENCE_LABELS = {
    "ridgecrest earthquake sequence": "California",
    "lake almanor earthquake": "California",
    "nv earthquake": "Nevada",
    "texas earthquake": "Texas",
}


@dataclass(frozen=True)
class Location:
    country_iso3: str | None
    country_name: str | None
    state_province: str | None
    region: str
    is_marine: bool


@lru_cache(maxsize=4096)
def iso3_to_name(iso3: str) -> str | None:
    friendly = {
        "USA": "United States", "GBR": "United Kingdom", "RUS": "Russia", "IRN": "Iran",
        "TWN": "Taiwan", "VNM": "Vietnam", "LAO": "Laos", "SYR": "Syria", "BOL": "Bolivia",
        "VEN": "Venezuela", "TUR": "Turkey", "KOR": "South Korea", "PRK": "North Korea",
        "TZA": "Tanzania", "MDA": "Moldova", "COD": "DR Congo", "COG": "Congo",
        "FSM": "Micronesia", "VIR": "U.S. Virgin Islands", "MNP": "Northern Mariana Islands",
        "SGS": "South Georgia & South Sandwich Is.", "SHN": "Saint Helena", "SJM": "Svalbard & Jan Mayen",
        "ATF": "French Southern Territories", "IOT": "British Indian Ocean Territory", "BVT": "Bouvet Island",
        "PCN": "Pitcairn Islands", "FLK": "Falkland Islands", "ATA": "Antarctica", "PSE": "Palestine",
        "MKD": "North Macedonia", "BRN": "Brunei", "CPV": "Cape Verde",
    }
    if iso3 in friendly:
        return friendly[iso3]
    rec = pycountry.countries.get(alpha_3=iso3)
    if rec is None:
        return None
    return getattr(rec, "common_name", None) or rec.name


@lru_cache(maxsize=4096)
def name_to_iso3(label: str) -> str | None:
    key = label.strip().lower()
    key = re.sub(r"\s+region$", "", key)
    if key in _OVERRIDES:
        return _OVERRIDES[key]
    try:
        return pycountry.countries.lookup(key).alpha_3
    except LookupError:
        pass
    try:
        hits = pycountry.countries.search_fuzzy(key)
    except LookupError:
        return None
    # search_fuzzy is permissive; accept only near-exact matches.
    for rec in hits[:1]:
        names = {rec.name.lower(), getattr(rec, "common_name", "").lower(), getattr(rec, "official_name", "").lower()}
        if key in names:
            return rec.alpha_3
    return None


def _state_from_token(token: str) -> str | None:
    tok = token.strip()
    if tok.upper() in US_STATES:
        return US_STATES[tok.upper()]
    return US_STATE_NAMES.get(tok.lower())


def resolve_usgs_location(label: str | None, place: str | None) -> Location:
    """Resolve a USGS region label (and the full place string) to a Location."""
    label = (label or "").strip()
    place = (place or "").strip()
    tail = place.rsplit(",", 1)[-1].strip() if "," in place else label
    low = label.lower()

    # US earthquakes: "..., CA", "NV Earthquake", "Ridgecrest Earthquake Sequence", "Texas".
    state = _state_from_token(tail) or _state_from_token(label) or _US_SEQUENCE_LABELS.get(low)
    if state is None and low.endswith(" earthquake"):
        state = _state_from_token(low.removesuffix(" earthquake"))
    if state is not None and label.lower() != "georgia":
        return Location("USA", "United States", state, state, False)
    if label in US_TERRITORIES or tail in US_TERRITORIES:
        terr = label if label in US_TERRITORIES else tail
        iso = name_to_iso3(terr)
        return Location(iso, iso3_to_name(iso) if iso else terr, None, terr, False)

    if not label or label.lower() == "oceanic event":
        return Location(None, None, None, label or "Unknown", True)

    iso = name_to_iso3(label)
    if iso is not None:
        return Location(iso, iso3_to_name(iso), None, label, False)
    if _MARINE_PATTERNS.search(label):
        return Location(None, None, None, label, True)
    # Fallback: a remote label we could not resolve — keep it as a region, not a country.
    return Location(None, None, None, label, True)
