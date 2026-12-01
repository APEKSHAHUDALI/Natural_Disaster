"""
NLQ Engine v3 — Semantic NLU + Calibrated Confidence + DB Availability Validation
===================================================================================
Key improvements over v2:
  - Multi-signal confidence scoring (not arbitrary fixed scores)
  - Database availability validation (country / disaster-type presence check)
  - Distinguishes "data not in DB" from "0 matching records"
  - Better entity extraction (no false-positive state matches from USGS text)
  - Graceful clarification when confidence is below threshold
  - Safety: blocks all mutation SQL from user input

Architecture:
  1. SemanticMatcher  — cosine-similarity intent classification (all-MiniLM-L6-v2)
  2. EntityExtractor  — fuzzy + regex extraction (RapidFuzz)
  3. ConfidenceCalibrator — multi-signal confidence (intent + entity + schema + ambiguity)
  4. DBAvailabilityChecker — validates country / disaster-type against live data
  5. SQLBuilder       — schema-validated, NULL-safe SQL generation
  6. NLQEngine        — orchestrator; preserves public API (parse_to_sql, execute_query)
"""

import re, os, time
import duckdb

# ───────────────────────────────────────────────────────────────────────
# SECTION 1 — Lazy model loader (sentence-transformers or HF transformers)
# ───────────────────────────────────────────────────────────────────────
_MODEL = None
_MODEL_FAILED = False


class _TransformersMiniLMAdapter:
    """Lightweight mean-pooling adapter over HuggingFace transformers."""

    def __init__(self, model_name: str = "sentence-transformers/all-MiniLM-L6-v2"):
        import torch
        from transformers import AutoTokenizer, AutoModel

        self._torch = torch
        try:
            self._tok = AutoTokenizer.from_pretrained(model_name, local_files_only=True)
            self._mod = AutoModel.from_pretrained(model_name, local_files_only=True)
        except Exception:
            self._tok = AutoTokenizer.from_pretrained(model_name)
            self._mod = AutoModel.from_pretrained(model_name)
        self._mod.eval()

    def encode(self, texts, convert_to_numpy: bool = True):
        import torch.nn.functional as F

        if isinstance(texts, str):
            texts = [texts]
        encoded = self._tok(texts, padding=True, truncation=True, return_tensors="pt")
        with self._torch.no_grad():
            out = self._mod(**encoded)
        mask = encoded["attention_mask"].unsqueeze(-1).expand(out.last_hidden_state.size()).float()
        pooled = self._torch.sum(out.last_hidden_state * mask, 1) / self._torch.clamp(mask.sum(1), min=1e-9)
        normed = F.normalize(pooled, p=2, dim=1)
        return normed.cpu().numpy() if convert_to_numpy else normed


def _get_model():
    """Load all-MiniLM-L6-v2 once and cache it. Returns None on failure."""
    global _MODEL, _MODEL_FAILED
    if _MODEL is not None:
        return _MODEL
    if _MODEL_FAILED:
        return None
    try:
        from sentence_transformers import SentenceTransformer
        _MODEL = SentenceTransformer('sentence-transformers/all-MiniLM-L6-v2')
        return _MODEL
    except Exception:
        pass
    try:
        _MODEL = _TransformersMiniLMAdapter('sentence-transformers/all-MiniLM-L6-v2')
        return _MODEL
    except Exception:
        _MODEL_FAILED = True
        return None


# ───────────────────────────────────────────────────────────────────────
# SECTION 2 — Schema whitelist (100% ground-truth from DuckDB DESCRIBE)
# ───────────────────────────────────────────────────────────────────────
SCHEMA = {
    "disasters": {
        "source": "parquet_view",
        "columns": [
            "event_id", "source_id", "data_source", "disaster_type",
            "disaster_subtype", "event_name", "country_iso3", "country_name",
            "state_province", "county_district", "fips_code", "latitude",
            "longitude", "start_time_utc", "end_time_utc", "year", "month",
            "day", "day_of_year", "duration_hours", "fatalities_direct",
            "fatalities_indirect", "injuries_direct", "injuries_indirect",
            "property_damage_usd", "crop_damage_usd",
            "total_economic_loss_usd", "severity_tier",
        ],
    },
    "fact_earthquake_metrics": {
        "source": "sqlite",
        "columns": [
            "event_id", "magnitude", "magnitude_type", "focal_depth_km",
            "mmi_intensity", "felt_reports_count", "cdi_intensity",
            "alert_level", "tsunami_flag", "significance_score",
            "azimuthal_gap_deg", "dmin_deg", "rms_seconds",
            "horizontal_error_km", "depth_error_km",
        ],
    },
    "fact_storm_flood_metrics": {
        "source": "sqlite",
        "columns": [
            "event_id", "tornado_f_scale", "tornado_length_miles",
            "tornado_width_yards", "wind_speed_gust_knots",
            "hail_size_inches", "flood_cause", "track_begin_lat",
            "track_begin_lon", "track_end_lat", "track_end_lon",
        ],
    },
    "fact_weather_observations": {
        "source": "sqlite",
        "columns": [
            "event_id", "temp_max_c", "temp_min_c", "temp_mean_c",
            "precipitation_mm", "wind_speed_max_kmh", "wind_gust_max_kmh",
            "wind_direction_dominant_deg", "solar_radiation_mj",
            "relative_humidity_max_pct", "relative_humidity_min_pct",
            "weather_data_source",
        ],
    },
}

WORD_NUMBERS = {
    "one": 1, "two": 2, "three": 3, "four": 4, "five": 5,
    "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
    "eleven": 11, "twelve": 12, "fifteen": 15, "twenty": 20,
    "twenty five": 25, "thirty": 30, "fifty": 50, "hundred": 100,
}

# Features genuinely NOT present in the database schema
UNSUPPORTED_FEATURE_PATTERNS = [
    (r'\b(gdp|gross domestic product)\b', "GDP / macroeconomic output"),
    (r'\b(insured loss|insurance payout|insurance claim|insured damage)\b', "insurance payout / insured loss"),
    (r'\b(buildings? damaged|buildings? destroyed|homes? destroyed|houses? destroyed)\b', "building / structural damage counts"),
    (r'\b(people affected|people displaced|evacuated|homeless)\b', "displaced / affected population counts"),
    (r'\b(population density|worldpop|demographics?)\b', "population exposure grids"),
]

ALL_COLUMNS = set()
for _t in SCHEMA.values():
    ALL_COLUMNS.update(_t["columns"])

# Valid disaster types (canonical)
VALID_DISASTER_TYPES = {
    "EARTHQUAKE", "FLOOD", "TORNADO", "SEVERE_STORM", "HAIL", "LANDSLIDE",
}

# Canonical synonyms → disaster type
DISASTER_SYNONYMS = {
    "earthquake": "EARTHQUAKE", "quake": "EARTHQUAKE", "seismic": "EARTHQUAKE",
    "tremor": "EARTHQUAKE", "temblor": "EARTHQUAKE", "seism": "EARTHQUAKE",
    "flood": "FLOOD", "flooding": "FLOOD", "flash flood": "FLOOD",
    "inundation": "FLOOD", "deluge": "FLOOD", "floodwater": "FLOOD",
    "riverine flood": "FLOOD", "flash flooding": "FLOOD",
    "tornado": "TORNADO", "twister": "TORNADO", "waterspout": "TORNADO",
    "dust devil": "TORNADO",
    "severe storm": "SEVERE_STORM", "thunderstorm": "SEVERE_STORM",
    "severe_storm": "SEVERE_STORM", "storm": "SEVERE_STORM",
    "derecho": "SEVERE_STORM", "squall": "SEVERE_STORM",
    "hail": "HAIL", "hailstorm": "HAIL", "hailstone": "HAIL",
    "hail storm": "HAIL",
    "landslide": "LANDSLIDE", "mudslide": "LANDSLIDE",
    "debris flow": "LANDSLIDE", "rockslide": "LANDSLIDE",
    "land slide": "LANDSLIDE", "rockfall": "LANDSLIDE",
    "mud flow": "LANDSLIDE",
}

SEVERITY_TIERS = {"CATASTROPHIC", "SEVERE", "MODERATE", "MINOR"}

# Out-of-scope topics — not in this database
OUT_OF_SCOPE_PATTERNS = [
    r'\b(weather forecast|today|tomorrow|current weather|climate change|temperature outside)\b',
    r'\b(stock|market|currency|bitcoin|crypto|financial market)\b',
    r'\b(sports|football|cricket|election|politics|president)\b',
    r'\b(recipe|food|restaurant|hotel|travel|tourism)\b',
    r'\b(medicine|health|hospital|doctor|covid|vaccine)\b',
]

# Known world countries & common aliases for global entity recognition
KNOWN_WORLD_COUNTRIES = {
    "united states": "United States", "usa": "United States", "u.s.": "United States",
    "us": "United States", "america": "United States",
    "india": "India", "indian": "India",
    "indonesia": "Indonesia", "indonesian": "Indonesia",
    "japan": "Japan", "japanese": "Japan",
    "china": "China", "chinese": "China",
    "australia": "Australia", "australian": "Australia",
    "canada": "Canada", "canadian": "Canada",
    "mexico": "Mexico", "mexican": "Mexico",
    "brazil": "Brazil", "brazilian": "Brazil",
    "russia": "Russia", "russian": "Russia",
    "france": "France", "french": "France",
    "germany": "Germany", "german": "Germany",
    "united kingdom": "United Kingdom", "uk": "United Kingdom", "britain": "United Kingdom",
    "italy": "Italy", "italian": "Italy",
    "spain": "Spain", "spanish": "Spain",
    "turkey": "Turkey", "turkish": "Turkey",
    "philippines": "Philippines", "filipino": "Philippines",
    "papua new guinea": "Papua New Guinea",
    "new zealand": "New Zealand",
    "fiji": "Fiji",
    "chile": "Chile", "chilean": "Chile",
    "peru": "Peru", "peruvian": "Peru",
    "colombia": "Colombia", "colombian": "Colombia",
    "pakistan": "Pakistan", "pakistani": "Pakistan",
    "bangladesh": "Bangladesh",
    "nepal": "Nepal", "nepalese": "Nepal",
    "greece": "Greece", "greek": "Greece",
    "iran": "Iran", "iranian": "Iran",
    "iraq": "Iraq",
    "egypt": "Egypt", "egyptian": "Egypt",
    "south africa": "South Africa",
    "thailand": "Thailand", "thai": "Thailand",
    "vietnam": "Vietnam", "vietnamese": "Vietnam",
    "argentina": "Argentina", "argentine": "Argentina",
}

# US state names (canonical) for US-specific queries
US_STATES = {
    "alabama", "alaska", "arizona", "arkansas", "california", "colorado",
    "connecticut", "delaware", "florida", "georgia", "hawaii", "idaho",
    "illinois", "indiana", "iowa", "kansas", "kentucky", "louisiana",
    "maine", "maryland", "massachusetts", "michigan", "minnesota",
    "mississippi", "missouri", "montana", "nebraska", "nevada",
    "new hampshire", "new jersey", "new mexico", "new york",
    "north carolina", "north dakota", "ohio", "oklahoma", "oregon",
    "pennsylvania", "rhode island", "south carolina", "south dakota",
    "tennessee", "texas", "utah", "vermont", "virginia",
    "washington", "west virginia", "wisconsin", "wyoming",
}


# ───────────────────────────────────────────────────────────────────────
# SECTION 3 — Intent template bank (rich, diverse phrasings)
# ───────────────────────────────────────────────────────────────────────
INTENT_TEMPLATES: dict[str, list[str]] = {
    "COUNT": [
        "How many disasters occurred",
        "Count the number of events",
        "What is the total count of disasters",
        "How many floods occurred in this country",
        "How many floods occurred in a state",
        "How many flood events happened",
        "Give me the total number of disaster events",
        "Can you count the disasters recorded",
        "Tell me how many incidents happened",
        "Number of earthquakes in the database",
        "How many tornadoes were there",
        "Total events matching criteria",
        "How many times did flood occur",
        "Count of disaster occurrences",
        "What is the frequency of tornadoes",
        "How often did earthquakes happen",
        "How many flood incidents happened in a location",
        "Count floods recorded in a country",
    ],
    "SUM": [
        "What is the total economic loss",
        "Sum of economic losses from floods",
        "Total damage cost",
        "How much money was lost to disasters",
        "Total financial loss from disasters",
        "Sum of insured losses",
        "Aggregate economic damage",
        "Combined economic losses",
        "Total cost of tornado damage",
        "How much economic damage was caused",
        "What was the total destruction cost",
        "Sum up all fatalities",
        "Total number of deaths",
        "Combined fatalities across all events",
    ],
    "AVG": [
        "What is the average magnitude",
        "Average earthquake magnitude",
        "Mean economic loss per event",
        "Average fatalities per disaster",
        "What is the mean depth of earthquakes",
        "Average duration of events",
        "Typical magnitude of earthquakes",
        "On average how many people are affected",
        "What is the mean loss from floods",
        "Average number of deaths per tornado",
    ],
    "MAX_MIN": [
        "Which disaster had the highest magnitude",
        "What is the maximum economic loss",
        "Largest earthquake by magnitude",
        "Deadliest disaster event",
        "Strongest earthquake recorded",
        "Most expensive disaster",
        "Minimum magnitude earthquake",
        "Lowest economic loss event",
        "Which event killed the most people",
        "Most destructive disaster",
        "Worst natural disaster in terms of damage",
        "What was the biggest tornado",
        "Find the event with least fatalities",
    ],
    "GROUP_BY": [
        "Show disasters by country",
        "Break down events by disaster type",
        "Disasters per country",
        "Group by severity tier",
        "Events by state",
        "Disaster distribution by type",
        "How are disasters spread across countries",
        "Show event counts for each hazard type",
        "Split data by disaster category",
        "Events grouped by year",
        "Disasters grouped by region",
        "Breakdown of events by location",
    ],
    "ORDER_RANK": [
        "Rank countries by disaster count",
        "Top countries by economic loss",
        "Order events by fatalities",
        "Rank by number of events",
        "List in order of severity",
        "Which countries have the most disasters",
        "Show the most affected states ranked",
        "Countries sorted by economic loss",
    ],
    "TOP_N": [
        "Show the top 5 countries by disaster count",
        "Top ten deadliest events",
        "List top 3 earthquakes by magnitude",
        "Show the first 5 floods",
        "Top 20 most expensive disasters",
        "Five worst tornadoes",
        "Give me the top 10 events by loss",
        "What are the top five deadliest tornadoes",
        "Show top 5 earthquakes",
        "List the 10 most damaging storms",
    ],
    "FILTER": [
        "Show earthquakes from 2022",
        "Floods in India",
        "Disasters in California",
        "Events with magnitude above 6",
        "Catastrophic events only",
        "Tornadoes in Texas",
        "Hailstorms in 2023",
        "Severe storms in Oklahoma",
        "Landslides in Indonesia",
        "Events with fatalities greater than 100",
        "Disasters in a specific country",
        "Show me all 2020 flood events",
    ],
    "COMPARE": [
        "Compare floods in India and the USA",
        "India versus USA disaster count",
        "Difference between earthquake and flood damage",
        "Compare tornado events across states",
        "Floods versus storms",
        "How do India and China compare in disasters",
        "Compare economic losses between two countries",
        "Contrast earthquakes and landslides",
        "Which has more events floods or tornadoes",
    ],
    "TREND": [
        "Show yearly disaster trends",
        "Annual trend of economic losses",
        "How have disasters changed over the years",
        "Year by year breakdown",
        "Disaster trend analysis",
        "Events per year",
        "Yearly fatality trends",
        "Show me historical trends",
        "Total damage by year",
        "Loss by year",
        "How did disasters evolve year over year",
        "Annual disaster frequency",
        "Disaster count per year",
    ],
    "JOIN_EARTHQUAKE": [
        "Show earthquake details with magnitude and depth",
        "Combine earthquake data with disaster info",
        "Earthquake events with seismic metrics",
        "Show magnitude and MMI intensity for earthquakes",
        "Earthquakes with tsunami flag",
        "Seismic risk details for earthquakes",
        "Show earthquake focal depth",
        "Earthquake information with magnitude data",
    ],
    "JOIN_STORM": [
        "Show storm details with wind speed",
        "Tornado events with F-scale information",
        "Flood events with flood cause",
        "Show hail size for hailstorms",
        "Storm wind gust data",
        "Storm metrics with event details",
    ],
    "DISTINCT": [
        "List all disaster types",
        "What types of disasters are available",
        "Show all unique hazard categories",
        "What different disasters are in the database",
        "Available disaster categories",
        "Show distinct disaster types",
        "What kinds of disasters exist",
        "List all severity tiers",
        "Show all countries in the database",
        "What are the different types of disasters",
        "What disaster categories exist",
    ],
    "SUMMARY": [
        "Give me a database summary",
        "Overview of the disaster database",
        "How many records are in the database",
        "Database statistics",
        "Tell me about the data",
        "What data do you have",
        "Summary of all disasters",
        "Overall database overview",
        "How big is the dataset",
        "Show database overview",
    ],
    "SUBTYPE": [
        "Show disaster subtypes",
        "What subtypes exist",
        "List all sub-types of disasters",
        "Break down by subtype",
        "Show disaster sub-categories",
        "What are the sub-types of floods",
    ],
}

# Pre-compute flat list for embedding
_TEMPLATE_FLAT: list[tuple[str, str]] = []
for _intent, _templates in INTENT_TEMPLATES.items():
    for _t in _templates:
        _TEMPLATE_FLAT.append((_intent, _t))

_TEMPLATE_EMBEDDINGS = None  # computed lazily on first query


def _get_template_embeddings():
    """Encode all template questions; cached after first call."""
    global _TEMPLATE_EMBEDDINGS
    if _TEMPLATE_EMBEDDINGS is not None:
        return _TEMPLATE_EMBEDDINGS
    model = _get_model()
    if model is None:
        return None
    texts = [t for _, t in _TEMPLATE_FLAT]
    _TEMPLATE_EMBEDDINGS = model.encode(texts, convert_to_numpy=True)
    return _TEMPLATE_EMBEDDINGS


# ───────────────────────────────────────────────────────────────────────
# SECTION 4 — SemanticMatcher
# ───────────────────────────────────────────────────────────────────────
class SemanticMatcher:
    """
    Classifies user intent via cosine similarity against template questions.
    Uses all-MiniLM-L6-v2 as the backbone. Falls back to keyword matching
    if the model is unavailable.

    Returns (intent, raw_similarity_score) where score ∈ [0, 1].
    The raw score is then further calibrated by ConfidenceCalibrator.
    """
    INTENT_THRESHOLD = 0.38   # below this → UNCLEAR

    def classify(self, question: str, normalized_question: str = None) -> tuple[str, float]:
        model = _get_model()
        embs  = _get_template_embeddings()

        if model is None or embs is None:
            return self._keyword_fallback(question)

        from sklearn.metrics.pairwise import cosine_similarity
        queries = [question]
        if normalized_question and normalized_question.strip() and normalized_question.strip().lower() != question.strip().lower():
            queries.append(normalized_question)

        q_embs = model.encode(queries, convert_to_numpy=True)
        sims_matrix = cosine_similarity(q_embs, embs)
        sims = sims_matrix.max(axis=0)  # best match across raw and entity-neutralized form

        # Aggregate: blend top-1 and top-3 similarities per intent so specific phrasing
        # isn't diluted by unrelated hazard words in other templates of the same intent
        intent_scores: dict[str, list[float]] = {}
        for idx, (intent, _) in enumerate(_TEMPLATE_FLAT):
            intent_scores.setdefault(intent, []).append(float(sims[idx]))

        intent_avg: dict[str, float] = {}
        for intent, scores in intent_scores.items():
            top_s = sorted(scores, reverse=True)
            top1 = top_s[0]
            top3 = sum(top_s[:3]) / min(3, len(top_s))
            intent_avg[intent] = 0.60 * top1 + 0.40 * top3

        best_intent = max(intent_avg, key=intent_avg.get)
        best_score  = intent_avg[best_intent]

        if best_score < self.INTENT_THRESHOLD:
            return ("UNCLEAR", best_score)
        return (best_intent, best_score)

    def _keyword_fallback(self, text: str) -> tuple[str, float]:
        """Rule-based keyword matching used when the model is unavailable."""
        t = text.lower()
        if any(w in t for w in [
            'different types', 'types of disaster', 'disaster types',
            'what types', 'which types', 'hazard types', 'categories',
            'available disaster', 'list of disaster', 'what are the disasters',
            'distinct', 'all types',
        ]):
            return ("DISTINCT", 0.65)
        if any(w in t for w in ['subtype', 'subtypes', 'sub-type']):
            return ("SUBTYPE", 0.65)
        if any(w in t for w in [
            'database summary', 'overview', 'how many records',
            'how big is', 'statistics', 'what data',
        ]):
            return ("SUMMARY", 0.65)
        if any(w in t for w in [
            'trend', 'yearly damage', 'damage by year', 'loss by year',
            'year over year', 'historical', 'each year', 'per year',
        ]):
            return ("TREND", 0.65)
        if any(w in t for w in [
            'compare', ' vs ', 'versus', 'contrast', 'difference between',
        ]):
            return ("COMPARE", 0.60)
        if any(w in t for w in ['top ', 'top 5', 'top 10', 'first ', 'best ', 'worst ']):
            return ("TOP_N", 0.60)
        if any(w in t for w in [
            'total loss', 'total economic', 'sum of', 'total cost',
            'combined loss', 'financial loss', 'how much money',
        ]):
            return ("SUM", 0.60)
        if any(w in t for w in ['average', 'mean ', 'typical']):
            return ("AVG", 0.60)
        if any(w in t for w in [
            'highest', 'largest', 'maximum', 'strongest', 'deadliest',
            'most expensive', 'minimum', 'lowest', 'smallest',
        ]):
            return ("MAX_MIN", 0.60)
        if any(w in t for w in [
            'how many', 'count', 'total number', 'number of',
        ]):
            return ("COUNT", 0.60)
        if any(w in t for w in [
            'by country', 'by state', 'by type', 'per country',
            'grouped by', 'group by', 'break down', 'distribution',
        ]):
            return ("GROUP_BY", 0.60)
        if any(w in t for w in [
            'magnitude', 'depth', 'seismic', 'mmi', 'focal depth',
        ]):
            return ("JOIN_EARTHQUAKE", 0.55)
        if any(w in t for w in [
            'wind speed', 'f-scale', 'hail size', 'flood cause', 'wind gust',
        ]):
            return ("JOIN_STORM", 0.55)
        return ("FILTER", 0.45)


# ───────────────────────────────────────────────────────────────────────
# SECTION 5 — EntityExtractor
# ───────────────────────────────────────────────────────────────────────
class EntityExtractor:
    """
    Extracts structured entities from natural language.
    Uses:
      - Exact/fuzzy matching for countries (from live DB country list)
      - Exact matching for US states
      - Synonym dictionary for disaster types
      - Regex for years, numbers, magnitude thresholds
    """

    def __init__(self, db_countries: list[str] = None):
        # Filter out USGS artifact entries like "OR", "CA", "Texas", "Texas Earthquake"
        # — keep only real countries/regions, never US states or named quake sequences
        self.db_countries = [
            c for c in (db_countries or [])
            if len(c) >= 4 and not c.isupper()   # exclude 2-3 char codes like "CA", "OR"
            and c.lower() not in US_STATES       # exclude state names (case-insensitive!)
            and "earthquake" not in c.lower()    # exclude "Texas Earthquake", etc.
            and "sequence" not in c.lower()      # exclude "Ridgecrest Earthquake Sequence"
        ]
        # Combined lookup: KNOWN_WORLD_COUNTRIES + DB countries
        self._all_country_lookup = dict(KNOWN_WORLD_COUNTRIES)
        for c in self.db_countries:
            cl = c.lower()
            if cl not in US_STATES:
                self._all_country_lookup.setdefault(cl, c)

    @staticmethod
    def _parse_num(token: str) -> float | None:
        tok = token.strip().lower().replace(",", "")
        if tok in WORD_NUMBERS:
            return float(WORD_NUMBERS[tok])
        try:
            return float(tok)
        except ValueError:
            return None

    def extract(self, text: str) -> dict:
        t = text.lower().strip()

        entities: dict = {
            "disaster_types": [],
            "countries": [],
            "states": [],         # US state names
            "years": [],
            "year_range": None,   # (start_year, end_year)
            "year_op": None,      # (op, year)
            "severity": [],
            "limit": None,
            "magnitude_op": None,       # (operator_str, float_value)
            "depth_op": None,           # (operator_str, float_value)
            "tsunami_only": False,
            "ef_scale": None,           # e.g. 'EF3'
            "fatalities_op": None,      # (operator_str, int_value)
            "loss_op": None,            # (operator_str, float_usd)
            "group_by": None,           # (sql_col, alias)
            "having": None,             # {"expr": ..., "alias": ..., "op": ..., "val": ...}
            "distinct_target": None,    # (sql_col, alias)
            "is_distinct_count": False,
            "compare_entities": [],
            "agg_col": None,
            "order_col": None,
            "order_dir": "DESC",
        }

        # ── 1. Disaster types (word-boundary, longest synonym first, no substring overlap) ──
        masked_t = t
        for syn in sorted(DISASTER_SYNONYMS, key=len, reverse=True):
            pat = r'\b' + re.escape(syn) + r'(?:es|s)?\b'
            if re.search(pat, masked_t):
                canonical = DISASTER_SYNONYMS[syn]
                if canonical not in entities["disaster_types"]:
                    entities["disaster_types"].append(canonical)
                masked_t = re.sub(pat, ' ', masked_t)

        # ── 2. Years, year ranges & relative year filters ──
        yr_rng = re.search(r'\b(?:between|from)\s+(19\d{2}|20\d{2})\s+(?:and|to|-)\s+(19\d{2}|20\d{2})\b', t)
        if yr_rng:
            y1, y2 = int(yr_rng.group(1)), int(yr_rng.group(2))
            entities["year_range"] = (min(y1, y2), max(y1, y2))
        else:
            yr_since = re.search(r'\b(since|after|from|before|until|prior to)\s+(19\d{2}|20\d{2})\b', t)
            if yr_since:
                kw, yr = yr_since.group(1), int(yr_since.group(2))
                op = ">=" if kw in ("since", "from") else (">" if kw == "after" else "<")
                entities["year_op"] = (op, yr)
            else:
                for m in re.finditer(r'\b(19\d{2}|20\d{2})\b', t):
                    yr = int(m.group(1))
                    if 1900 <= yr <= 2099 and yr not in entities["years"]:
                        entities["years"].append(yr)

        # ── 3. Top N / Limit (digits or word numbers) ──
        num_words_pat = r'(?:\d+|' + '|'.join(sorted(WORD_NUMBERS, key=len, reverse=True)) + r')'
        lim = re.search(rf'\b(?:top|first|limit|show|best|worst)\s+({num_words_pat})\b', t)
        if lim:
            n_val = self._parse_num(lim.group(1))
            if n_val and n_val >= 1:
                entities["limit"] = min(int(n_val), 500)
        elif re.search(r'\b(\d+)\s+(?:most|deadliest|worst|largest|biggest|costliest|strongest)\b', t):
            m_lim = re.search(r'\b(\d+)\s+(?:most|deadliest|worst|largest|biggest|costliest|strongest)\b', t)
            entities["limit"] = min(int(m_lim.group(1)), 500)
        else:
            m_wlim = re.search(rf'\b({num_words_pat})\s+(?:worst|deadliest|most|largest|biggest|costliest|strongest)\b', t)
            if m_wlim:
                n_val = self._parse_num(m_wlim.group(1))
                if n_val and n_val >= 1:
                    entities["limit"] = min(int(n_val), 500)

        op_map = {
            ">=": ">=", ">": ">", "<=": "<=", "<": "<", "=": "=",
            "greater than": ">", "more than": ">", "above": ">", "over": ">", "exceed": ">", "exceeding": ">",
            "below": "<", "under": "<", "less than": "<", "fewer than": "<", "shallower than": "<",
            "deeper than": ">", "at least": ">=", "or more": ">=",
            "at most": "<=", "no more than": "<=", "exactly": "=",
        }
        op_phrase_pat = r'(>=|>|<=|<|=|greater than|more than|above|over|exceeding|exceed|below|under|less than|fewer than|shallower than|deeper than|at least|at most|no more than|exactly)'

        # ── 4. Magnitude, focal depth, tsunami, EF scale, fatalities, loss thresholds ──
        mag = re.search(rf'(?:magnitude|mag)\s*{op_phrase_pat}\s*([\d.]+)', t)
        if mag:
            entities["magnitude_op"] = (op_map.get(mag.group(1), ">="), float(mag.group(2)))

        depth_m = re.search(rf'(?:focal depth|depth)\s*(?:of|is)?\s*{op_phrase_pat}\s*([\d.]+)', t)
        if depth_m:
            entities["depth_op"] = (op_map.get(depth_m.group(1), "<"), float(depth_m.group(2)))

        if re.search(r'\btsunamis?\b', t):
            entities["tsunami_only"] = True

        ef_m = re.search(r'\b(ef\s*[0-5])\b', t)
        if ef_m:
            entities["ef_scale"] = ef_m.group(1).replace(" ", "").upper()

        fat_m = re.search(rf'(?:fatalities|deaths|killed)\s*{op_phrase_pat}\s*({num_words_pat})', t)
        if fat_m and not re.search(r'\b(countries|states|years)\b.*\b(where|with|having)\b', t):
            fv = self._parse_num(fat_m.group(2))
            if fv is not None:
                entities["fatalities_op"] = (op_map.get(fat_m.group(1), ">="), int(fv))

        # ── 5. Severity tiers ──
        for sev in SEVERITY_TIERS:
            if re.search(r'\b' + re.escape(sev.lower()) + r'\b', t):
                entities["severity"].append(sev)

        # ── 6. Countries (word-boundary matching, longest alias first) ──
        for alias, country_orig in sorted(
            self._all_country_lookup.items(), key=lambda x: -len(x[0])
        ):
            pattern = r'\b' + re.escape(alias) + r'\b'
            if re.search(pattern, t):
                if country_orig not in entities["countries"]:
                    entities["countries"].append(country_orig)

        # ── 6b. Fuzzy country matching for misspellings ──
        if not entities["countries"]:
            try:
                from rapidfuzz import fuzz
                words = [w.strip('.,!?') for w in text.split() if len(w) >= 4]
                for word in words:
                    word_l = word.lower()
                    if word_l in US_STATES:
                        continue
                    for alias, country_orig in self._all_country_lookup.items():
                        if len(alias) >= 5 and alias not in US_STATES:
                            score = fuzz.ratio(word_l, alias)
                            if score >= 85:
                                if country_orig not in entities["countries"]:
                                    entities["countries"].append(country_orig)
                                break
            except ImportError:
                pass

        # ── 7. US State matching (word-boundary) ──
        for state in US_STATES:
            pattern = r'\b' + re.escape(state) + r'\b'
            if re.search(pattern, t):
                entities["states"].append(state.title())

        if entities["states"]:
            entities["countries"] = [
                c for c in entities["countries"]
                if c.lower() not in US_STATES or c.lower() in KNOWN_WORLD_COUNTRIES
            ]

        # ── 7b. Grouping dimension detection directly from question ──
        if re.search(r'\b(?:by|per|each|across|which|find|list|show|all)\s+(?:the\s+)?(?:countries|country|nations?|locations?)\b|\bcountries\s+(?:where|with|having|that)\b', t):
            entities["group_by"] = ("d.country_name", "country_name")
        elif re.search(r'\b(?:by|per|each|across|which|find|list|show|all)\s+(?:the\s+)?(?:states?|provinces?)\b|\bstates\s+(?:where|with|having|that)\b', t):
            entities["group_by"] = ("d.state_province", "state_province")
        elif re.search(r'\b(?:by|per|each|which)\s+(?:the\s+)?months?\b|\bmonthly\b', t):
            entities["group_by"] = ("d.month", "month")
        elif re.search(r'\b(?:by|per|each|which|years\s+(?:where|with|having))\s*(?:the\s+)?years?\b', t):
            entities["group_by"] = ("d.year", "year")
        elif re.search(r'\b(?:by|per|each)\s+(?:the\s+)?(?:severity|tiers?)\b|\ball\s+severity\s+tiers?\b', t):
            entities["group_by"] = ("d.severity_tier", "severity_tier")
        elif re.search(r'\b(?:by|per|each)\s+(?:the\s+)?(?:data\s+sources?|sources?)\b', t):
            entities["group_by"] = ("d.data_source", "data_source")
        elif re.search(r'\b(?:by|per|each)\s+(?:the\s+)?(?:disaster\s+types?|hazard\s+types?|disaster\s+categor\w*|categor\w*|types?)\b', t):
            entities["group_by"] = ("d.disaster_type", "disaster_type")

        # ── 7c. HAVING clause detection (COUNT(DISTINCT ...), COUNT(*), SUM/AVG) ──
        # Case A: COUNT(DISTINCT col) >= / > / < / = N  (e.g. "at least three different disaster types")
        distinct_having = re.search(
            rf'{op_phrase_pat}\s+({num_words_pat})\s+(?:different|distinct|unique)?\s*'
            r'(disaster\s+types?|disaster\s+categor\w*|hazard\s+types?|hazards?|disasters?|types?\s+of\s+disasters?|countries|states|years)',
            t,
        )
        if not distinct_having:
            distinct_having = re.search(
                rf'({num_words_pat})\s+(or more)\s+(?:different|distinct|unique)?\s*'
                r'(disaster\s+types?|disaster\s+categor\w*|hazard\s+types?|hazards?|disasters?|types?\s+of\s+disasters?|countries|states|years)',
                t,
            )
            if distinct_having:
                num_tok, op_tok, target_tok = distinct_having.group(1), distinct_having.group(2), distinct_having.group(3)
            else:
                num_tok = op_tok = target_tok = None
        else:
            op_tok, num_tok, target_tok = distinct_having.group(1), distinct_having.group(2), distinct_having.group(3)

        if distinct_having and target_tok:
            val_n = self._parse_num(num_tok)
            op_sql = op_map.get(op_tok, ">=")
            if val_n is not None:
                is_distinct_target = any(w in t for w in ["different", "distinct", "unique", "types", "categories", "kinds", "hazard"])
                if "countr" in target_tok:
                    entities["having"] = {"expr": "COUNT(DISTINCT d.country_name)", "alias": "distinct_countries", "op": op_sql, "val": int(val_n)}
                elif "state" in target_tok:
                    entities["having"] = {"expr": "COUNT(DISTINCT d.state_province)", "alias": "distinct_states", "op": op_sql, "val": int(val_n)}
                elif "year" in target_tok:
                    entities["having"] = {"expr": "COUNT(DISTINCT d.year)", "alias": "distinct_years", "op": op_sql, "val": int(val_n)}
                elif is_distinct_target or any(w in target_tok for w in ["type", "categor", "hazard"]):
                    entities["having"] = {"expr": "COUNT(DISTINCT d.disaster_type)", "alias": "distinct_disaster_types", "op": op_sql, "val": int(val_n)}
                else:
                    entities["having"] = {"expr": "COUNT(*)", "alias": "total_events", "op": op_sql, "val": int(val_n)}

        # Case B: Group COUNT(*) threshold without "different/types" (e.g. "countries with more than 500 earthquakes")
        if not entities["having"] and entities["group_by"]:
            cnt_having = re.search(
                rf'{op_phrase_pat}\s+({num_words_pat})\s+(?:total\s+)?'
                r'(?:events?|records?|incidents?|occurrences?|earthquakes?|floods?|tornadoes?|storms?|hailstorms?|landslides?|disasters?)',
                t,
            )
            if cnt_having:
                val_n = self._parse_num(cnt_having.group(2))
                if val_n is not None:
                    entities["having"] = {
                        "expr": "COUNT(*)",
                        "alias": "total_events",
                        "op": op_map.get(cnt_having.group(1), ">="),
                        "val": int(val_n),
                    }

        # Case C: Group SUM/AVG threshold (e.g. "countries with total economic loss over 1 billion")
        if not entities["having"] and entities["group_by"]:
            loss_having = re.search(
                rf'(?:economic loss|total loss|damage|losses)\s*(?:is|was)?\s*{op_phrase_pat}\s*\$?([\d.]+)\s*(billion|b|million|m|thousand|k)?',
                t,
            )
            if loss_having:
                val_f = float(loss_having.group(2))
                unit = (loss_having.group(3) or "").lower()
                mult = 1e9 if unit.startswith("b") else (1e6 if unit.startswith("m") else (1e3 if unit.startswith("k") or unit.startswith("t") else 1.0))
                entities["having"] = {
                    "expr": "SUM(COALESCE(d.total_economic_loss_usd, 0))",
                    "alias": "total_loss_usd",
                    "op": op_map.get(loss_having.group(1), ">"),
                    "val": val_f * mult,
                }

        # ── 7d. Distinct target detection ──
        if re.search(r'\b(how many|number of|count of)\s+(?:different|distinct|unique)\s+(countries|states|disaster types|hazard types|categories|years|subtypes)\b', t):
            entities["is_distinct_count"] = True
        for pat, target_pair in [
            (r'\b(?:distinct|different|unique|all)\s+countries\b', ("d.country_name", "country_name")),
            (r'\b(?:distinct|different|unique|all)\s+(?:us\s+)?states\b', ("d.state_province", "state_province")),
            (r'\b(?:distinct|different|unique|all)\s+severity\s+tiers?\b', ("d.severity_tier", "severity_tier")),
            (r'\b(?:distinct|different|unique|all)\s+(?:data\s+)?sources?\b', ("d.data_source", "data_source")),
            (r'\b(?:distinct|different|unique|all|available)\s+(?:disaster\s+types?|hazard\s+types?|disaster\s+categor\w*|categor\w*|kinds\s+of\s+disasters?)\b', ("d.disaster_type", "disaster_type")),
        ]:
            if re.search(pat, t):
                entities["distinct_target"] = target_pair
                break

        # ── 8. Comparison entities ──
        cmp = re.search(
            r'compare\s+(.+?)\s+(?:and|vs\.?|versus|with)\s+(.+?)(?:[,\.]|$)', t
        )
        if cmp:
            entities["compare_entities"] = [
                cmp.group(1).strip(), cmp.group(2).strip()
            ]
        elif re.search(r'\s+vs\.?\s+|\s+versus\s+', t):
            parts = re.split(r'\s+vs\.?\s+|\s+versus\s+', t)
            if len(parts) >= 2:
                entities["compare_entities"] = [
                    parts[0].strip().split()[-1],
                    parts[1].strip().split()[0],
                ]

        # ── 9. Aggregation target column (only real schema columns!) ──
        if any(w in t for w in ['property damage', 'property loss']):
            entities["agg_col"] = "property_damage_usd"
        elif any(w in t for w in ['crop damage', 'crop loss']):
            entities["agg_col"] = "crop_damage_usd"
        elif any(w in t for w in ['economic loss', 'financial loss', 'damage cost',
                                  'money lost', 'total loss', 'losses', 'cost of damage']):
            entities["agg_col"] = "total_economic_loss_usd"
        elif any(w in t for w in ['fatalities', 'deaths', 'killed', 'dead', 'people died']):
            entities["agg_col"] = "fatalities_direct"
        elif any(w in t for w in ['injuries', 'injured', 'hurt', 'wounded']):
            entities["agg_col"] = "injuries_direct"
        elif any(w in t for w in ['magnitude', 'mag']):
            entities["agg_col"] = "magnitude"
        elif any(w in t for w in ['focal depth', 'depth']):
            entities["agg_col"] = "focal_depth_km"
        elif any(w in t for w in ['mmi', 'intensity']):
            entities["agg_col"] = "mmi_intensity"
        elif any(w in t for w in ['duration', 'hours', 'how long']):
            entities["agg_col"] = "duration_hours"
        elif any(w in t for w in ['hail size']):
            entities["agg_col"] = "hail_size_inches"
        elif any(w in t for w in ['wind speed', 'wind gust']):
            entities["agg_col"] = "wind_speed_gust_knots"

        # ── 10. Order direction ──
        if any(w in t for w in [
            'lowest', 'smallest', 'least', 'minimum', 'ascending',
            'fewest', 'weakest', 'mildest', 'shallowest',
        ]):
            # Avoid flipping "at least N" into ASC ordering
            if not re.search(r'\bat\s+least\b', t) or any(w in t for w in ['lowest', 'smallest', 'minimum', 'fewest']):
                entities["order_dir"] = "ASC"

        # ── 11. Order column ──
        if any(w in t for w in ['deadliest', 'most deaths', 'most fatalities',
                                  'killed the most', 'highest death', 'fatal']):
            entities["order_col"] = "fatalities_direct"
        elif any(w in t for w in ['most expensive', 'costliest', 'economic loss',
                                    'damage', 'financial', 'highest loss']):
            entities["order_col"] = "total_economic_loss_usd"
        elif any(w in t for w in ['injuries', 'injured', 'most injured']):
            entities["order_col"] = "injuries_direct"
        elif any(w in t for w in ['longest', 'duration', 'most hours']):
            entities["order_col"] = "duration_hours"
        elif any(w in t for w in ['recent', 'latest', 'newest', 'last']):
            entities["order_col"] = "start_time_utc"

        return entities


# ───────────────────────────────────────────────────────────────────────
# SECTION 6 — ConfidenceCalibrator
# ───────────────────────────────────────────────────────────────────────
class ConfidenceCalibrator:
    """
    Computes a multi-signal confidence score from 0.0 to 1.0.

    Signals used:
      1. intent_sim   — cosine similarity from SemanticMatcher (0–1)
      2. entity_bonus — bonus for extracted entities matching schema
      3. ambiguity_penalty — penalty when question is vague or short
      4. schema_valid — bonus when columns / tables are correctly identified

    Final confidence reflects genuine uncertainty. It is NOT a fixed 55% or 90%.
    """

    def compute(
        self,
        question: str,
        intent: str,
        intent_sim: float,
        entities: dict,
    ) -> dict:
        """
        Returns a dict:
          {
            'nlp_confidence': float,       # 0.0–1.0, intent + entity recognition
            'schema_confidence': float,    # 0.0–1.0, SQL generation confidence
            'overall': float,              # weighted final score
            'breakdown': dict              # sub-scores for transparency
          }
        """
        t = question.lower().strip()

        # ── Signal 1: Intent similarity score (from SemanticMatcher) ──
        intent_score = min(intent_sim, 1.0)

        # ── Signal 2: Entity extraction quality ──
        entity_score = 0.50  # baseline (some things always extractable)
        entity_count = 0
        if entities["disaster_types"]:
            entity_score += 0.25
            entity_count += 1
        if entities["countries"]:
            entity_score += 0.20
            entity_count += 1
        if entities["states"]:
            entity_score += 0.18
            entity_count += 1
        if entities["years"] or entities.get("year_range") or entities.get("year_op"):
            entity_score += 0.10
            entity_count += 1
        if entities["magnitude_op"] or entities.get("depth_op") or entities.get("tsunami_only") or entities.get("ef_scale"):
            entity_score += 0.14
            entity_count += 1
        if entities.get("fatalities_op"):
            entity_score += 0.10
            entity_count += 1
        if entities["severity"]:
            entity_score += 0.10
            entity_count += 1
        if entities["limit"]:
            entity_score += 0.08
            entity_count += 1
        if entities["agg_col"]:
            entity_score += 0.12
            entity_count += 1
        if entities.get("group_by"):
            entity_score += 0.16
            entity_count += 1
        if entities.get("having"):
            entity_score += 0.20
            entity_count += 1
        if entities.get("distinct_target"):
            entity_score += 0.15
            entity_count += 1
        entity_score = min(entity_score, 1.0)

        # ── Signal 3: Ambiguity penalty ──
        ambiguity_penalty = 0.0
        words = t.split()
        if len(words) <= 2:
            ambiguity_penalty += 0.18    # very short query — likely ambiguous
        if intent == "FILTER" and entity_count == 0:
            ambiguity_penalty += 0.25    # FILTER with no specific entities is very ambiguous
        if '?' not in question and len(words) <= 4 and entity_count == 0:
            ambiguity_penalty += 0.05
        ambiguity_penalty = min(ambiguity_penalty, 0.35)

        # ── Signal 4: Schema validation bonus ──
        schema_score = 0.88 if entity_count > 0 else 0.50
        if intent in ("UNCLEAR",):
            schema_score = 0.20
        elif intent in ("JOIN_EARTHQUAKE", "JOIN_STORM", "COMPARE"):
            schema_score = 0.88
        elif intent in ("SUMMARY", "DISTINCT", "COUNT_DISTINCT", "TREND", "COUNT", "SUM", "AVG", "GROUP_HAVING"):
            schema_score = 0.92
        elif intent in ("MAX_MIN", "TOP_N", "ORDER_RANK", "GROUP_BY"):
            schema_score = 0.90

        # ── Compute NLP confidence (intent + entity, minus ambiguity) ──
        nlp_confidence = (
            0.55 * intent_score
            + 0.45 * entity_score
            - ambiguity_penalty
        )
        nlp_confidence = max(0.0, min(nlp_confidence, 1.0))

        # ── Overall weighted score ──
        overall = 0.60 * nlp_confidence + 0.40 * schema_score
        overall = max(0.0, min(overall, 1.0))

        return {
            "nlp_confidence": round(nlp_confidence, 3),
            "schema_confidence": round(schema_score, 3),
            "overall": round(overall, 3),
            "breakdown": {
                "intent_similarity": round(intent_score, 3),
                "entity_score": round(entity_score, 3),
                "ambiguity_penalty": round(ambiguity_penalty, 3),
                "schema_confidence": round(schema_score, 3),
                "entities_found": entity_count,
            },
        }

    def label(self, overall: float) -> str:
        """Human-readable confidence label."""
        if overall >= 0.80:
            return "HIGH"
        elif overall >= 0.60:
            return "MEDIUM"
        elif overall >= 0.40:
            return "LOW"
        else:
            return "VERY LOW"


# ───────────────────────────────────────────────────────────────────────
# SECTION 7 — DBAvailabilityChecker
# ───────────────────────────────────────────────────────────────────────
class DBAvailabilityChecker:
    """
    Validates user-requested entities against the actual database before
    building the SQL query. Distinguishes:
      - Country not in DB at all  → "Data for X not available"
      - Country in DB, 0 matching records  → "0 results found"
      - Disaster type not supported  → explain what types exist
    """

    def __init__(self, con: duckdb.DuckDBPyConnection):
        self.con = con
        # Cache sets of known values
        self._countries_set: set[str] = set()
        self._dtype_set: set[str] = set()
        self._dtype_by_country: dict[str, set[str]] = {}  # country → set of disaster_types
        self._loaded = False

    def _load(self):
        if self._loaded:
            return
        try:
            rows = self.con.execute(
                "SELECT DISTINCT country_name FROM disasters WHERE country_name IS NOT NULL"
            ).fetchall()
            self._countries_set = {r[0].strip() for r in rows}

            rows2 = self.con.execute(
                "SELECT DISTINCT disaster_type FROM disasters WHERE disaster_type IS NOT NULL"
            ).fetchall()
            self._dtype_set = {r[0].strip() for r in rows2}

            # Country → disaster types available
            rows3 = self.con.execute(
                "SELECT country_name, disaster_type FROM disasters "
                "WHERE country_name IS NOT NULL AND disaster_type IS NOT NULL "
                "GROUP BY country_name, disaster_type"
            ).fetchall()
            for country, dtype in rows3:
                self._dtype_by_country.setdefault(country.strip(), set()).add(dtype.strip())

            self._loaded = True
        except Exception:
            self._loaded = True  # prevent retry loops on error

    def check(self, entities: dict) -> list[str]:
        """
        Returns a list of warning strings if any requested entity is
        unavailable or has no matching records. Empty list = all clear.
        """
        self._load()
        warnings = []

        # Check countries
        for country in entities.get("countries", []):
            if country not in self._countries_set:
                warnings.append(
                    f"⚠️ **Data for '{country}' is not available** in this dataset "
                    f"(the database covers {len(self._countries_set)} locations, "
                    f"primarily United States events)."
                )
            else:
                # Country is in DB — check if the requested disaster type is available for it
                available_types = self._dtype_by_country.get(country, set())
                for dtype in entities.get("disaster_types", []):
                    if dtype not in available_types:
                        avail_str = ", ".join(sorted(available_types)) if available_types else "none"
                        warnings.append(
                            f"⚠️ **No {dtype} records for '{country}'** in this dataset. "
                            f"Available disaster types for '{country}': {avail_str}."
                        )

        # Check disaster types
        for dtype in entities.get("disaster_types", []):
            if dtype not in self._dtype_set and dtype not in VALID_DISASTER_TYPES:
                valid_str = ", ".join(sorted(VALID_DISASTER_TYPES))
                warnings.append(
                    f"⚠️ **Disaster type '{dtype}' is not in this database.** "
                    f"Supported types: {valid_str}."
                )

        return warnings

    def get_data_availability(self, entities: dict) -> tuple[bool, str]:
        """
        Checks whether the requested entities have corresponding data in the database.
        Returns (is_available, message).
        If data is not available, returns the exact user-specified message format:
        "India is not represented in the available records for this query. Therefore, we cannot provide a reliable flood count for India using the current dataset."
        """
        self._load()
        countries = entities.get("countries", [])
        disaster_types = entities.get("disaster_types", [])

        for country in countries:
            dtype_label = disaster_types[0].lower().replace('_', ' ') if disaster_types else "disaster"

            # Case 1: Country not in DB at all
            if country not in self._countries_set:
                msg = (
                    f"{country} is not represented in the available records for this query. "
                    f"Therefore, we cannot provide a reliable {dtype_label} count for {country} using the current dataset."
                )
                return False, msg

            # Case 2: Country is in DB, but has 0 records for requested disaster type
            available_types = self._dtype_by_country.get(country, set())
            for dtype in disaster_types:
                if dtype not in available_types:
                    dtype_label = dtype.lower().replace('_', ' ')
                    msg = (
                        f"{country} is not represented in the available records for this query. "
                        f"Therefore, we cannot provide a reliable {dtype_label} count for {country} using the current dataset."
                    )
                    return False, msg

        return True, ""

    def get_availability_hint(self, entities: dict) -> str:
        """Return factual guidance on what IS available in the DB when data is missing."""
        self._load()
        hints = []
        countries = entities.get("countries", [])
        disaster_types = entities.get("disaster_types", [])

        for country in countries:
            avail_types = sorted(self._dtype_by_country.get(country, set()))
            if avail_types:
                hints.append(f"Available hazards for {country}: {', '.join(avail_types)}.")
            else:
                hints.append(f"{country} has no disaster records in this lakehouse.")

        if disaster_types:
            countries_with_dtype = [
                c for c, dtypes in self._dtype_by_country.items()
                if any(dt in dtypes for dt in disaster_types)
            ]
            if len(countries_with_dtype) <= 5 and countries_with_dtype:
                hints.append(
                    f"{', '.join(disaster_types)} records are currently available for: "
                    f"{', '.join(sorted(countries_with_dtype))} (including US states such as Texas, California, Florida)."
                )
        return " ".join(hints)


# ───────────────────────────────────────────────────────────────────────
# SECTION 8 — SQLBuilder
# ───────────────────────────────────────────────────────────────────────
class SQLBuilder:
    """
    Builds schema-validated, NULL-safe, injection-safe SQL queries.
    Uses only real column names from SCHEMA. Blocks all mutations.
    """

    _BLOCKED = re.compile(
        r'\b(INSERT|UPDATE|DELETE|DROP|ALTER|CREATE|TRUNCATE|REPLACE|GRANT|REVOKE|EXEC|ATTACH|DETACH)\b',
        re.IGNORECASE,
    )
    MAX_LIMIT = 500

    def _needs_eq_join(self, entities: dict) -> bool:
        return bool(
            entities.get("magnitude_op")
            or entities.get("depth_op")
            or entities.get("tsunami_only")
            or entities.get("agg_col") in ("magnitude", "focal_depth_km", "mmi_intensity")
        )

    def _needs_storm_join(self, entities: dict) -> bool:
        return bool(
            entities.get("ef_scale")
            or entities.get("agg_col") in ("hail_size_inches", "wind_speed_gust_knots")
        )

    def _join_clause(self, entities: dict, force_eq: bool = False, force_storm: bool = False) -> str:
        joins = []
        if force_eq or self._needs_eq_join(entities):
            joins.append("JOIN sqlite_db.fact_earthquake_metrics e ON d.event_id = e.event_id")
        if force_storm or self._needs_storm_join(entities):
            joins.append("JOIN sqlite_db.fact_storm_flood_metrics s ON d.event_id = s.event_id")
        return ("\n            " + "\n            ".join(joins)) if joins else ""

    def _where(self, entities: dict) -> str:
        clauses = []
        if entities["disaster_types"]:
            types_sql = ", ".join(f"'{dt}'" for dt in entities["disaster_types"])
            clauses.append(f"d.disaster_type IN ({types_sql})")
        if entities["countries"]:
            countries_sql = ", ".join(f"'{c}'" for c in entities["countries"])
            clauses.append(f"d.country_name IN ({countries_sql})")
        if entities["states"]:
            state_conds = " OR ".join(
                f"d.state_province ILIKE '%{s}%'" for s in entities["states"]
            )
            clauses.append(f"({state_conds})")
        if entities.get("year_range"):
            y1, y2 = entities["year_range"]
            clauses.append(f"d.year BETWEEN {y1} AND {y2}")
        elif entities.get("year_op"):
            op, yr = entities["year_op"]
            clauses.append(f"d.year {op} {yr}")
        elif entities["years"]:
            if len(entities["years"]) == 1:
                clauses.append(f"d.year = {entities['years'][0]}")
            else:
                clauses.append(f"d.year IN ({', '.join(str(y) for y in entities['years'])})")
        if entities["severity"]:
            sev_sql = ", ".join(f"'{s}'" for s in entities["severity"])
            clauses.append(f"d.severity_tier IN ({sev_sql})")
        if entities["magnitude_op"]:
            op, val = entities["magnitude_op"]
            clauses.append(f"e.magnitude {op} {val}")
        if entities.get("depth_op"):
            op, val = entities["depth_op"]
            clauses.append(f"e.focal_depth_km {op} {val}")
        if entities.get("tsunami_only"):
            clauses.append("e.tsunami_flag = 1")
        if entities.get("ef_scale"):
            clauses.append(f"s.tornado_f_scale = '{entities['ef_scale']}'")
        if entities.get("fatalities_op"):
            op, val = entities["fatalities_op"]
            clauses.append(f"COALESCE(d.fatalities_direct, 0) {op} {val}")
        return (" WHERE " + " AND ".join(clauses)) if clauses else ""

    def _limit(self, entities: dict, default: int = 10) -> int:
        return min(entities.get("limit") or default, self.MAX_LIMIT)

    def build(self, intent: str, entities: dict) -> tuple[str, str]:
        """Returns (sql, human_explanation)."""

        if intent == "UNCLEAR":
            return (
                "SELECT 'Please rephrase your question.' AS message",
                "I could not determine the intent of your question with enough confidence. "
                "Try asking about disaster counts, economic losses, trends, or specific "
                "disaster types like FLOOD, EARTHQUAKE, TORNADO, SEVERE_STORM, HAIL, or LANDSLIDE."
            )

        limit  = self._limit(entities)
        where  = self._where(entities)
        jclause = self._join_clause(entities)
        agg    = entities.get("agg_col") or "total_economic_loss_usd"
        odir   = entities.get("order_dir", "DESC")
        ocol   = entities.get("order_col") or "total_economic_loss_usd"
        if ocol not in SCHEMA["disasters"]["columns"]:
            ocol = "total_economic_loss_usd"

        # ─── GROUP_HAVING (Compositional GROUP BY + HAVING) ─────────────
        if intent == "GROUP_HAVING" and entities.get("having"):
            gcol, galias = entities.get("group_by") or ("d.country_name", "country_name")
            h = entities["having"]
            hexpr, halias, hop, hval = h["expr"], h["alias"], h["op"], h["val"]

            having_where = where
            null_guard = f"{gcol} IS NOT NULL"
            if having_where:
                having_where += f" AND {null_guard}"
            else:
                having_where = f" WHERE {null_guard}"

            extra_select = (
                f"{hexpr} AS {halias},\n                   "
                if halias != "total_events" else ""
            )
            order_col = halias if halias != "total_events" else "total_events"
            g_limit = entities.get("limit") or 50

            sql = f"""
            SELECT {gcol} AS {galias},
                   {extra_select}COUNT(*) AS total_events,
                   ROUND(SUM(COALESCE(d.total_economic_loss_usd, 0)) / 1e6, 2) AS total_loss_millions,
                   SUM(COALESCE(d.fatalities_direct, 0)) AS total_fatalities
            FROM disasters d{jclause}
            {having_where}
            GROUP BY {gcol}
            HAVING {hexpr} {hop} {hval}
            ORDER BY {order_col} DESC, total_events DESC
            LIMIT {g_limit}
            """
            return sql, (
                f"{galias.replace('_', ' ').title()} values grouped by {galias} "
                f"where {halias.replace('_', ' ')} {hop} {hval}."
            )

        # ─── COUNT_DISTINCT ─────────────────────────────────────────────
        if intent == "COUNT_DISTINCT":
            tcol, talias = entities.get("distinct_target") or ("d.disaster_type", "disaster_type")
            sql = f"""
            SELECT COUNT(DISTINCT {tcol}) AS distinct_{talias}_count
            FROM disasters d{jclause}
            {where}
            """
            return sql, f"Total distinct {talias.replace('_', ' ')} values matching your criteria."

        # ─── DISTINCT ───────────────────────────────────────────────────
        if intent == "DISTINCT":
            tcol, talias = entities.get("distinct_target") or ("d.disaster_type", "disaster_type")
            if tcol == "d.disaster_type":
                sql = f"""
                SELECT d.disaster_type,
                       COUNT(*) AS total_events,
                       ROUND(SUM(COALESCE(d.total_economic_loss_usd, 0)) / 1e6, 2) AS total_loss_millions,
                       SUM(COALESCE(d.fatalities_direct, 0)) AS total_fatalities,
                       COUNT(DISTINCT d.disaster_subtype) AS subtypes_count
                FROM disasters d{jclause}
                {where}
                GROUP BY d.disaster_type
                ORDER BY total_events DESC
                """
                return sql, "All distinct disaster types in the database with event counts, economic losses and fatalities."
            else:
                d_where = where + (f" AND {tcol} IS NOT NULL" if where else f" WHERE {tcol} IS NOT NULL")
                d_limit = entities.get("limit") or 200
                sql = f"""
                SELECT {tcol} AS {talias},
                       COUNT(*) AS total_events,
                       ROUND(SUM(COALESCE(d.total_economic_loss_usd, 0)) / 1e6, 2) AS total_loss_millions,
                       SUM(COALESCE(d.fatalities_direct, 0)) AS total_fatalities
                FROM disasters d{jclause}
                {d_where}
                GROUP BY {tcol}
                ORDER BY total_events DESC
                LIMIT {d_limit}
                """
                return sql, f"All distinct {talias.replace('_', ' ')} entries with event counts."

        # ─── SUMMARY ────────────────────────────────────────────────────
        if intent == "SUMMARY":
            sql = """
            SELECT COUNT(*) AS total_records,
                   COUNT(DISTINCT disaster_type) AS hazard_categories,
                   COUNT(DISTINCT country_name) AS countries_monitored,
                   MIN(year) AS earliest_year,
                   MAX(year) AS latest_year,
                   ROUND(SUM(COALESCE(total_economic_loss_usd, 0)) / 1e9, 2) AS total_loss_billion_usd,
                   SUM(COALESCE(fatalities_direct, 0)) AS total_fatalities
            FROM disasters d
            """
            return sql, "High-level summary of the entire disaster intelligence lakehouse."

        # ─── SUBTYPE ────────────────────────────────────────────────────
        if intent == "SUBTYPE":
            sql = f"""
            SELECT d.disaster_type, d.disaster_subtype,
                   COUNT(*) AS total_events,
                   ROUND(SUM(COALESCE(d.total_economic_loss_usd, 0)) / 1e6, 2) AS total_loss_millions,
                   SUM(COALESCE(d.fatalities_direct, 0)) AS total_fatalities
            FROM disasters d
            WHERE d.disaster_subtype IS NOT NULL AND d.disaster_subtype != ''
            {('AND ' + where[7:]) if where else ''}
            GROUP BY d.disaster_type, d.disaster_subtype
            ORDER BY total_events DESC
            LIMIT {limit}
            """
            return sql, f"Top {limit} disaster subtypes by frequency."

        # ─── TREND ──────────────────────────────────────────────────────
        if intent == "TREND":
            extra = []
            if entities["disaster_types"]:
                types_sql = ", ".join(f"'{dt}'" for dt in entities["disaster_types"])
                extra.append(f"d.disaster_type IN ({types_sql})")
            if entities["countries"]:
                countries_sql = ", ".join(f"'{c}'" for c in entities["countries"])
                extra.append(f"d.country_name IN ({countries_sql})")
            if entities["states"]:
                state_conds = " OR ".join(
                    f"d.state_province ILIKE '%{s}%'" for s in entities["states"]
                )
                extra.append(f"({state_conds})")
            if entities.get("year_range"):
                y1, y2 = entities["year_range"]
                extra.append(f"d.year BETWEEN {y1} AND {y2}")
            elif entities.get("year_op"):
                op, yr = entities["year_op"]
                extra.append(f"d.year {op} {yr}")
            trend_where = (" WHERE " + " AND ".join(extra)) if extra else ""
            sql = f"""
            SELECT d.year,
                   COUNT(*) AS event_count,
                   ROUND(SUM(COALESCE(d.total_economic_loss_usd, 0)) / 1e6, 2) AS loss_millions_usd,
                   SUM(COALESCE(d.fatalities_direct, 0)) AS total_deaths
            FROM disasters d{jclause}
            {trend_where}
            GROUP BY d.year
            ORDER BY d.year ASC
            """
            notes = []
            if entities["disaster_types"]:
                notes.append("type: " + ", ".join(entities["disaster_types"]))
            if entities["countries"]:
                notes.append("country: " + ", ".join(entities["countries"]))
            filter_note = (" (" + "; ".join(notes) + ")") if notes else ""
            return sql, f"Yearly trend analysis of disaster events{filter_note}."

        # ─── COUNT ──────────────────────────────────────────────────────
        if intent == "COUNT":
            sql = f"""
            SELECT COUNT(*) AS event_count
            FROM disasters d{jclause}
            {where}
            """
            parts = []
            if entities["disaster_types"]:
                parts.append(", ".join(entities["disaster_types"]))
            if entities["countries"]:
                parts.append("in " + ", ".join(entities["countries"]))
            if entities["states"]:
                parts.append("in " + ", ".join(entities["states"]))
            if entities["years"]:
                parts.append("in " + ", ".join(str(y) for y in entities["years"]))
            desc = " ".join(parts) if parts else "all"
            return sql, f"Count of {desc} disaster events."

        # ─── SUM ────────────────────────────────────────────────────────
        if intent == "SUM":
            if agg == "total_economic_loss_usd":
                select_expr = f"ROUND(SUM(COALESCE(d.{agg}, 0)) / 1e6, 2) AS total_millions_usd"
                label = "total economic loss (millions USD)"
            elif agg in SCHEMA["disasters"]["columns"]:
                select_expr = f"SUM(COALESCE(d.{agg}, 0)) AS total_{agg}"
                label = f"total {agg.replace('_', ' ')}"
            else:
                select_expr = "ROUND(SUM(COALESCE(d.total_economic_loss_usd, 0)) / 1e6, 2) AS total_millions_usd"
                label = "total economic loss"
            if entities.get("group_by"):
                gcol, galias = entities["group_by"]
                g_where = where + (f" AND {gcol} IS NOT NULL" if where else f" WHERE {gcol} IS NOT NULL")
                sql = f"""
                SELECT {gcol} AS {galias},
                       COUNT(*) AS total_events,
                       {select_expr}
                FROM disasters d{jclause}
                {g_where}
                GROUP BY {gcol}
                ORDER BY 3 {odir}
                LIMIT {entities.get('limit') or 25}
                """
                return sql, f"Sum: {label} grouped by {galias.replace('_', ' ')}."
            sql = f"""
            SELECT {select_expr}
            FROM disasters d{jclause}
            {where}
            """
            return sql, f"Sum: {label} for matching events."

        # ─── AVG ────────────────────────────────────────────────────────
        if intent == "AVG":
            eq_join_needed = agg in SCHEMA["fact_earthquake_metrics"]["columns"] and agg != "event_id"
            avg_join = jclause if not eq_join_needed else self._join_clause(entities, force_eq=True)
            if eq_join_needed:
                avg_expr = f"ROUND(AVG(e.{agg}), 2) AS avg_{agg}"
                label = f"average earthquake {agg.replace('_', ' ')}"
            elif agg in SCHEMA["disasters"]["columns"]:
                avg_expr = f"ROUND(AVG(COALESCE(d.{agg}, 0)), 2) AS avg_{agg}"
                label = f"average {agg.replace('_', ' ')}"
            else:
                avg_expr = "ROUND(AVG(COALESCE(d.total_economic_loss_usd, 0)) / 1e6, 4) AS avg_loss_millions"
                label = "average economic loss"

            if entities.get("group_by"):
                gcol, galias = entities["group_by"]
                g_where = where + (f" AND {gcol} IS NOT NULL" if where else f" WHERE {gcol} IS NOT NULL")
                sql = f"""
                SELECT {gcol} AS {galias},
                       COUNT(*) AS total_events,
                       {avg_expr}
                FROM disasters d{avg_join}
                {g_where}
                GROUP BY {gcol}
                ORDER BY 3 {odir} NULLS LAST
                LIMIT {entities.get('limit') or 25}
                """
                return sql, f"Average: {label} grouped by {galias.replace('_', ' ')}."

            sql = f"""
            SELECT {avg_expr}
            FROM disasters d{avg_join}
            {where}
            """
            return sql, f"Average: {label} for matching events."

        # ─── MAX_MIN ────────────────────────────────────────────────────
        if intent == "MAX_MIN":
            if agg == "magnitude":
                eq_j = self._join_clause(entities, force_eq=True)
                sql = f"""
                SELECT d.event_id, d.event_name, d.disaster_type, d.country_name,
                       d.year, e.magnitude, e.focal_depth_km, e.mmi_intensity,
                       COALESCE(d.fatalities_direct, 0) AS fatalities,
                       ROUND(COALESCE(d.total_economic_loss_usd, 0), 2) AS economic_loss_usd
                FROM disasters d{eq_j}
                {where}
                ORDER BY e.magnitude {odir}
                LIMIT {limit}
                """
                label = f"{'highest' if odir=='DESC' else 'lowest'} magnitude earthquakes"
            else:
                if ocol not in SCHEMA["disasters"]["columns"]:
                    ocol = "total_economic_loss_usd"
                sql = f"""
                SELECT d.event_id, d.event_name, d.disaster_type,
                       d.country_name, d.state_province, d.year,
                       COALESCE(d.fatalities_direct, 0) AS fatalities,
                       COALESCE(d.injuries_direct, 0) AS injuries,
                       ROUND(COALESCE(d.total_economic_loss_usd, 0), 2) AS economic_loss_usd,
                       d.severity_tier
                FROM disasters d{jclause}
                {where}
                ORDER BY d.{ocol} {odir} NULLS LAST
                LIMIT {limit}
                """
                label = f"{'highest' if odir=='DESC' else 'lowest'} {ocol.replace('_', ' ')} events"
            return sql, f"Top {limit} events ranked by {label}."

        # ─── GROUP_BY ───────────────────────────────────────────────────
        if intent == "GROUP_BY":
            if entities.get("group_by"):
                group_col, group_label = entities["group_by"]
            elif entities["states"]:
                group_col, group_label = "d.state_province", "state_province"
            elif entities["countries"]:
                group_col, group_label = "d.country_name", "country_name"
            elif entities["years"]:
                group_col, group_label = "d.year", "year"
            else:
                group_col, group_label = "d.disaster_type", "disaster_type"

            g_where = where + (f" AND {group_col} IS NOT NULL" if where else f" WHERE {group_col} IS NOT NULL")
            g_limit = entities.get("limit") or 25
            sql = f"""
            SELECT {group_col} AS {group_label},
                   COUNT(*) AS total_events,
                   ROUND(SUM(COALESCE(d.total_economic_loss_usd, 0)) / 1e6, 2) AS total_loss_millions,
                   SUM(COALESCE(d.fatalities_direct, 0)) AS total_fatalities
            FROM disasters d{jclause}
            {g_where}
            GROUP BY {group_col}
            ORDER BY total_events {odir}
            LIMIT {g_limit}
            """
            return sql, f"Events grouped by {group_label.replace('_', ' ')}."

        # ─── ORDER_RANK ──────────────────────────────────────────────────
        if intent == "ORDER_RANK":
            group_col, group_label = entities.get("group_by") or ("d.country_name", "country_name")
            rank_where = where + (f" AND {group_col} IS NOT NULL" if where else f" WHERE {group_col} IS NOT NULL")
            rank_order = "total_loss_millions" if entities.get("order_col") == "total_economic_loss_usd" else (
                "total_fatalities" if entities.get("order_col") == "fatalities_direct" else "total_events"
            )
            sql = f"""
            SELECT {group_col} AS {group_label},
                   COUNT(*) AS total_events,
                   ROUND(SUM(COALESCE(d.total_economic_loss_usd, 0)) / 1e6, 2) AS total_loss_millions,
                   SUM(COALESCE(d.fatalities_direct, 0)) AS total_fatalities
            FROM disasters d{jclause}
            {rank_where}
            GROUP BY {group_col}
            ORDER BY {rank_order} {odir}
            LIMIT {limit}
            """
            return sql, f"{group_label.replace('_', ' ').title()} ranked by {rank_order.replace('_', ' ')}."

        # ─── TOP_N ───────────────────────────────────────────────────────
        if intent == "TOP_N":
            if ocol not in SCHEMA["disasters"]["columns"]:
                ocol = "total_economic_loss_usd"
            sql = f"""
            SELECT d.event_id, d.event_name, d.disaster_type, d.disaster_subtype,
                   d.country_name, d.state_province, d.year,
                   COALESCE(d.fatalities_direct, 0) AS fatalities,
                   COALESCE(d.injuries_direct, 0) AS injuries,
                   ROUND(COALESCE(d.total_economic_loss_usd, 0), 2) AS economic_loss_usd,
                   d.severity_tier
            FROM disasters d
            {where}
            ORDER BY d.{ocol} {odir} NULLS LAST
            LIMIT {limit}
            """
            return sql, f"Top {limit} events by {ocol.replace('_', ' ')} ({odir})."

        # ─── COMPARE ─────────────────────────────────────────────────────
        if intent == "COMPARE":
            if len(entities["countries"]) >= 2:
                countries_sql = ", ".join(f"'{c}'" for c in entities["countries"])
                sql = f"""
                SELECT d.country_name,
                       d.disaster_type,
                       COUNT(*) AS total_events,
                       ROUND(SUM(COALESCE(d.total_economic_loss_usd, 0)) / 1e6, 2) AS total_loss_millions,
                       SUM(COALESCE(d.fatalities_direct, 0)) AS total_fatalities
                FROM disasters d
                WHERE d.country_name IN ({countries_sql})
                GROUP BY d.country_name, d.disaster_type
                ORDER BY d.country_name, total_events DESC
                """
                return sql, f"Comparison of disasters across {', '.join(entities['countries'])}."
            elif len(entities["disaster_types"]) >= 2:
                types_sql = ", ".join(f"'{dt}'" for dt in entities["disaster_types"])
                sql = f"""
                SELECT d.disaster_type,
                       COUNT(*) AS total_events,
                       ROUND(SUM(COALESCE(d.total_economic_loss_usd, 0)) / 1e6, 2) AS total_loss_millions,
                       SUM(COALESCE(d.fatalities_direct, 0)) AS total_fatalities,
                       ROUND(AVG(COALESCE(d.total_economic_loss_usd, 0)) / 1e6, 4) AS avg_loss_millions
                FROM disasters d
                WHERE d.disaster_type IN ({types_sql})
                GROUP BY d.disaster_type
                """
                return sql, f"Comparison of {', '.join(entities['disaster_types'])}."
            else:
                # Fall back to hazard breakdown
                sql = """
                SELECT d.disaster_type,
                       COUNT(*) AS total_events,
                       ROUND(SUM(COALESCE(d.total_economic_loss_usd, 0)) / 1e6, 2) AS total_loss_millions,
                       SUM(COALESCE(d.fatalities_direct, 0)) AS total_fatalities
                FROM disasters d
                GROUP BY d.disaster_type
                ORDER BY total_events DESC
                """
                return sql, "Comparison of all disaster types (hazard breakdown)."

        # ─── JOIN_EARTHQUAKE ─────────────────────────────────────────────
        if intent == "JOIN_EARTHQUAKE":
            eq_j = self._join_clause(entities, force_eq=True)
            sql = f"""
            SELECT d.event_id, d.event_name, d.country_name, d.state_province,
                   d.year, d.start_time_utc,
                   e.magnitude, e.focal_depth_km, e.mmi_intensity,
                   e.tsunami_flag, e.felt_reports_count,
                   COALESCE(d.fatalities_direct, 0) AS fatalities,
                   ROUND(COALESCE(d.total_economic_loss_usd, 0), 2) AS economic_loss_usd
            FROM disasters d{eq_j}
            {where}
            ORDER BY e.magnitude DESC NULLS LAST
            LIMIT {limit}
            """
            return sql, f"Earthquake events with seismic metrics (top {limit} by magnitude)."

        # ─── JOIN_STORM ───────────────────────────────────────────────────
        if intent == "JOIN_STORM":
            st_j = self._join_clause(entities, force_storm=True)
            sql = f"""
            SELECT d.event_id, d.event_name, d.disaster_type, d.disaster_subtype,
                   d.country_name, d.state_province, d.year,
                   s.tornado_f_scale, s.wind_speed_gust_knots,
                   s.hail_size_inches, s.flood_cause,
                   COALESCE(d.fatalities_direct, 0) AS fatalities,
                   ROUND(COALESCE(d.total_economic_loss_usd, 0), 2) AS economic_loss_usd
            FROM disasters d{st_j}
            {where}
            ORDER BY d.total_economic_loss_usd DESC NULLS LAST
            LIMIT {limit}
            """
            return sql, f"Storm/flood events with detailed metrics (top {limit})."

        # ─── FILTER (default) ─────────────────────────────────────────────
        if ocol not in SCHEMA["disasters"]["columns"]:
            ocol = "total_economic_loss_usd"
        sql = f"""
        SELECT d.event_id, d.disaster_type, d.disaster_subtype, d.event_name,
               d.country_name, d.state_province, d.year, d.start_time_utc,
               COALESCE(d.fatalities_direct, 0) AS fatalities,
               COALESCE(d.injuries_direct, 0) AS injuries,
               ROUND(COALESCE(d.total_economic_loss_usd, 0), 2) AS economic_loss_usd,
               d.severity_tier, d.latitude, d.longitude
        FROM disasters d{jclause}
        {where}
        ORDER BY d.{ocol} {odir} NULLS LAST
        LIMIT {limit}
        """
        return sql, f"Top {limit} events matching your criteria."

    def validate(self, sql: str) -> tuple[bool, str]:
        """Safety check on generated SQL."""
        if self._BLOCKED.search(sql):
            return False, "⛔ Blocked: Only read-only SELECT queries are permitted."
        return True, ""


# ───────────────────────────────────────────────────────────────────────
# SECTION 9 — NLQEngine (public API — unchanged signature)
# ───────────────────────────────────────────────────────────────────────
class NLQEngine:
    """
    Main orchestrator.
    Public API (preserved for app.py compatibility):
      parse_to_sql(text: str)   → (sql: str, explanation: str)
      execute_query(sql: str)   → (DataFrame, exec_ms: float)

    Extended internal API (for Tab 3 UI detail):
      parse_full(text: str)  → ParseResult dict with confidence breakdown,
                                db_warnings, intent, entities
    """

    def __init__(
        self,
        db_path: str = None,
        parquet_path: str = None,
    ):
        def _resolve_bda_path(rel_path):
            for base in ["BDA", "APPU BDA"]:
                p = os.path.abspath(os.path.join(base, rel_path))
                if os.path.exists(p):
                    return p
            return os.path.abspath(os.path.join("BDA", rel_path))

        self.db_path = os.path.abspath(db_path or _resolve_bda_path(r'database\natural_disasters_bda.db'))
        base_parquet = parquet_path or _resolve_bda_path(r'lakehouse\gold\disaster_events')
        self.parquet_path = os.path.abspath(
            os.path.join(base_parquet, '**', '*.parquet')
        ).replace('\\', '/')

        self.con = duckdb.connect()

        # Deduplicated parquet view
        self.con.execute(f"""
            CREATE OR REPLACE VIEW disasters AS
            SELECT * EXCLUDE (rn)
            FROM (
                SELECT *,
                       ROW_NUMBER() OVER (PARTITION BY event_id ORDER BY event_id) AS rn
                FROM read_parquet('{self.parquet_path}', hive_partitioning=True)
            )
            WHERE rn = 1;
        """)

        # Attach SQLite (fact tables + views)
        self.con.execute(f"ATTACH '{self.db_path}' AS sqlite_db (TYPE SQLITE);")

        # Load distinct countries from live data
        try:
            rows = self.con.execute(
                "SELECT DISTINCT country_name FROM disasters WHERE country_name IS NOT NULL"
            ).fetchall()
            self._db_countries = [r[0] for r in rows]
        except Exception:
            self._db_countries = []

        # Initialize components
        self.matcher     = SemanticMatcher()
        self.extractor   = EntityExtractor(db_countries=self._db_countries)
        self.calibrator  = ConfidenceCalibrator()
        self.db_checker  = DBAvailabilityChecker(self.con)
        self.builder     = SQLBuilder()

    # ── Safety check on user input ──────────────────────────────────
    _USER_BLOCKED = re.compile(
        r'\b(INSERT|UPDATE|DELETE|DROP|ALTER|CREATE|TRUNCATE|REPLACE|GRANT|REVOKE|EXEC)\b',
        re.IGNORECASE,
    )

    def _is_out_of_scope(self, text: str) -> bool:
        t = text.lower()
        return any(re.search(p, t) for p in OUT_OF_SCOPE_PATTERNS)

    # ── Full parse (returns rich result dict) ──────────────────────
    def parse_full(self, text: str) -> dict:
        """
        Returns:
        {
            'sql': str,
            'explanation': str,
            'intent': str,
            'entities': dict,
            'confidence': dict,   # from ConfidenceCalibrator
            'db_warnings': list[str],
            'blocked': bool,
            'out_of_scope': bool,
        }
        """
        result = {
            "sql": "",
            "explanation": "",
            "intent": "UNCLEAR",
            "entities": {},
            "confidence": {},
            "db_warnings": [],
            "blocked": False,
            "out_of_scope": False,
        }

        if not text or not text.strip():
            result["sql"]         = "SELECT 'Please enter a question.' AS message"
            result["explanation"] = "⚠️ No question provided."
            return result

        # Safety: block mutation commands
        if self._USER_BLOCKED.search(text):
            result["sql"]         = "SELECT 'Mutation queries are not allowed.' AS message"
            result["explanation"] = (
                "⛔ **Blocked:** Only read-only SELECT queries are supported. "
                "Commands like DROP, DELETE, INSERT, ALTER are not permitted."
            )
            result["blocked"] = True
            return result

        # Out-of-scope detection
        if self._is_out_of_scope(text):
            result["sql"]         = "SELECT 'Question is outside the scope of this database.' AS message"
            result["explanation"] = (
                "⚠️ **Out of scope:** This question does not relate to natural disaster data. "
                "This system only answers questions about earthquakes, floods, tornadoes, "
                "storms, hail, and landslides from the global disaster dataset (2018–2024)."
            )
            result["out_of_scope"] = True
            return result

        # Unsupported feature / column guard (prevent inventing non-existent columns)
        for pat, feat_label in UNSUPPORTED_FEATURE_PATTERNS:
            if re.search(pat, text.lower()):
                result["sql"] = f"SELECT 'Feature not in schema: {feat_label}' AS message"
                result["explanation"] = (
                    f"⚠️ **Feature not available in dataset:** The current database does not contain "
                    f"**{feat_label}**. Supported metrics include event counts, `total_economic_loss_usd`, "
                    f"`property_damage_usd`, `crop_damage_usd`, `fatalities_direct`, `injuries_direct`, "
                    f"`magnitude`, `focal_depth_km`, `mmi_intensity`, `tornado_f_scale`, and `hail_size_inches`."
                )
                result["out_of_scope"] = True
                return result

        # 1. Extract entities first so intent matching can also evaluate an entity-neutralized form
        entities = self.extractor.extract(text)

        norm_text = text
        norm_text = re.sub(r'\boccured\b', 'occurred', norm_text, flags=re.IGNORECASE)
        for c in entities.get("countries", []):
            norm_text = re.sub(r'\b' + re.escape(c) + r'\b', 'this country', norm_text, flags=re.IGNORECASE)
        for s in entities.get("states", []):
            norm_text = re.sub(r'\b' + re.escape(s) + r'\b', 'this state', norm_text, flags=re.IGNORECASE)

        # 2. Classify intent using both raw and entity-neutralized phrasings
        intent, intent_sim = self.matcher.classify(text, normalized_question=norm_text)

        # 3. Compositional & structural intent resolution
        text_lower = text.lower()

        if entities.get("having"):
            intent = "GROUP_HAVING"
            intent_sim = max(intent_sim, 0.85)
        elif entities.get("is_distinct_count"):
            intent = "COUNT_DISTINCT"
            intent_sim = max(intent_sim, 0.85)
        else:
            if (entities.get("magnitude_op") or entities.get("depth_op") or entities.get("tsunami_only")) and intent not in (
                "JOIN_EARTHQUAKE", "MAX_MIN", "FILTER", "COUNT", "AVG", "GROUP_BY"
            ):
                intent     = "JOIN_EARTHQUAKE"
                intent_sim = max(intent_sim, 0.78)

            if entities.get("ef_scale") and intent not in ("COUNT", "SUM", "AVG", "GROUP_BY", "JOIN_STORM"):
                intent     = "JOIN_STORM"
                intent_sim = max(intent_sim, 0.78)

            # SUM overrides
            if intent in ("FILTER", "COUNT", "UNCLEAR") and any(w in text_lower for w in [
                "financial damage", "economic damage", "total loss", "total economic",
                "total damage", "damage caused by", "total fatalities", "total deaths",
                "total casualties", "sum of", "how much damage", "how much money",
            ]):
                if not any(w in text_lower for w in ["top ", "most ", "deadliest", "rank", "compare", "between"]):
                    intent     = "SUM"
                    intent_sim = max(intent_sim, 0.80)

            # AVG override when explicit average/mean requested
            if any(w in text_lower for w in ["average ", "mean "]) and intent not in ("AVG",):
                intent     = "AVG"
                intent_sim = max(intent_sim, 0.82)

            # ORDER_RANK override
            if any(w in text_lower for w in [
                "rank countries", "ranked by", "rank by", "sort countries",
                "order by count", "rank of countries", "rank ",
            ]):
                intent     = "ORDER_RANK"
                intent_sim = max(intent_sim, 0.80)

            # COMPARE override
            if any(w in text_lower for w in [
                "which causes more", "which has more", "which caused more",
                "compare", " vs ", "versus",
            ]):
                intent     = "COMPARE"
                intent_sim = max(intent_sim, 0.80)
            elif intent == "COMPARE" and len(entities.get("countries", [])) < 2 and len(entities.get("disaster_types", [])) < 2:
                if not any(w in text_lower for w in ["compare", " vs ", "versus", "between", "contrast", "difference"]):
                    intent = "FILTER"

            # GROUP_BY compositional override (handles "by country", "which state had the most...", etc.)
            if entities.get("group_by") and intent in ("DISTINCT", "FILTER", "COUNT", "UNCLEAR", "TOP_N"):
                if not (intent == "DISTINCT" and entities.get("distinct_target") == ("d.disaster_type", "disaster_type") and not any(w in text_lower for w in ["country", "countries", "state", "states", "month", "year"])):
                    intent     = "GROUP_BY"
                    intent_sim = max(intent_sim, 0.82)
            elif intent in ("FILTER", "COUNT", "UNCLEAR") and any(w in text_lower for w in [
                "by country", "by state", "by type", "per country",
                "grouped by", "group by", "break down by",
                "break down events", "show disasters by", "events by",
            ]):
                intent     = "GROUP_BY"
                intent_sim = max(intent_sim, 0.80)

            # TREND override
            if intent in ("FILTER", "COUNT", "GROUP_BY", "UNCLEAR") and any(w in text_lower for w in [
                "change between", "evolve between", "yearly trend", "annual trend",
                "trends over", "each year", "year over year", "over the years",
                "yearly damage", "damage by year", "loss by year", "total damage by year",
            ]):
                intent     = "TREND"
                intent_sim = max(intent_sim, 0.80)

        # UNCLEAR / Ambiguous question detection:
        if (not entities.get("disaster_types") and not entities.get("countries")
            and not entities.get("states") and not entities.get("years")
            and not entities.get("magnitude_op") and not entities.get("having")
            and not entities.get("group_by") and not entities.get("distinct_target")
            and intent not in ("SUMMARY", "DISTINCT", "COUNT_DISTINCT", "TREND", "MAX_MIN")):
            if re.search(r'\b(something|anything|tell me|hello|hi|hey|who are you|help|what can you do|interesting)\b', text_lower):
                intent = "UNCLEAR"
                intent_sim = 0.20

        # 4. Compute calibrated confidence
        confidence = self.calibrator.compute(text, intent, intent_sim, entities)

        # 5. DB availability check
        db_warnings = self.db_checker.check(entities)
        is_avail, no_data_msg = self.db_checker.get_data_availability(entities)
        if not is_avail:
            no_data_hint = self.db_checker.get_availability_hint(entities)
            result["no_data"]         = True
            result["no_data_title"]   = "Data not available"
            result["no_data_message"] = no_data_msg
            result["no_data_hint"]    = no_data_hint
            safe_reason = no_data_msg.replace("'", "''")
            result["sql"]             = f"SELECT 'Data not available' AS status, '{safe_reason}' AS explanation"
            result["explanation"]     = f"**Data not available**\n\n{no_data_msg}"
            result["intent"]          = intent
            result["entities"]        = entities
            result["confidence"]      = confidence
            result["db_warnings"]     = [no_data_msg]
            return result

        # 6. If confidence very low, return clarification request
        if confidence["overall"] < 0.35 or intent == "UNCLEAR":
            result["sql"]  = "SELECT 'Please clarify your question.' AS message"
            result["explanation"] = (
                "⚠️ **Low confidence** — I could not understand your question reliably "
                f"(confidence: {confidence['overall']*100:.0f}%). "
                "Please try rephrasing. Example: "
                "'How many floods occurred in India?' or "
                "'What is the total economic loss from tornadoes?'"
            )
            result["intent"]     = intent
            result["entities"]   = entities
            result["confidence"] = confidence
            result["db_warnings"] = db_warnings
            return result

        # 7. Build SQL
        sql, expl = self.builder.build(intent, entities)

        # 8. Validate SQL safety
        is_safe, err = self.builder.validate(sql)
        if not is_safe:
            result["sql"]         = "SELECT 'Query blocked for safety.' AS message"
            result["explanation"] = err
            result["blocked"]     = True
            return result

        result.update({
            "sql":         sql,
            "explanation": expl,
            "intent":      intent,
            "entities":    entities,
            "confidence":  confidence,
            "db_warnings": db_warnings,
        })
        return result

    # ── Public API (kept for backward compatibility with app.py) ───
    def parse_to_sql(self, text: str) -> tuple[str, str]:
        """
        Returns (sql, explanation_with_confidence_header).
        Compatible with the existing app.py call signature.
        """
        pr = self.parse_full(text)
        conf = pr.get("confidence", {})
        overall_pct = int(conf.get("overall", 0) * 100)
        label       = self.calibrator.label(conf.get("overall", 0)) if conf else "N/A"
        intent      = pr.get("intent", "UNCLEAR")

        expl_header = f"[Intent: {intent} | Confidence: {overall_pct}% ({label})]"
        if pr.get("no_data"):
            full_expl = f"{expl_header} **Data not available**\n\n{pr['no_data_message']}"
            return pr["sql"], full_expl

        full_expl   = f"{expl_header} {pr['explanation']}"

        # Prepend any DB warnings to the explanation
        if pr.get("db_warnings"):
            full_expl = "\n".join(pr["db_warnings"]) + "\n\n" + full_expl

        return pr["sql"], full_expl

    def execute_query(self, sql: str) -> tuple:
        """Execute SQL, return (DataFrame, execution_ms)."""
        import pandas as pd
        start = time.time()
        try:
            result = self.con.execute(sql)
            df = result.df() if result is not None else pd.DataFrame()
        except Exception as e:
            df = pd.DataFrame({"error": [str(e)]})
        return df, (time.time() - start) * 1000


# ═══════════════════════════════════════════════════════════════════════
# CLI self-test
# ═══════════════════════════════════════════════════════════════════════
if __name__ == '__main__':
    print("=" * 70)
    print("NLQ Engine v3 — Semantic NLU + Calibrated Confidence Self-Test")
    print("=" * 70)
    nlq = NLQEngine()

    tests = [
        ("How many floods occurred in India?",                   "COUNT, FLOOD, India"),
        ("Give me the total number of Indian flood events.",      "COUNT, FLOOD, India"),
        ("Can you count the floods recorded across India?",       "COUNT, FLOOD, India"),
        ("Tell me how many flood incidents happened in India?",   "COUNT, FLOOD, India"),
        ("What is the total economic loss from tornadoes?",       "SUM, TORNADO"),
        ("Average earthquake magnitude",                          "AVG, EARTHQUAKE"),
        ("Which disaster had the highest magnitude?",             "MAX_MIN"),
        ("Show disasters by country",                             "GROUP_BY, country"),
        ("Top 5 deadliest tornadoes",                             "TOP_N, TORNADO, fatalities"),
        ("Compare floods and earthquakes",                        "COMPARE"),
        ("Show yearly disaster trends",                           "TREND"),
        ("Earthquakes with magnitude greater than 6.0",           "JOIN_EARTHQUAKE, mag>6"),
        ("List all disaster types",                               "DISTINCT"),
        ("Database summary",                                      "SUMMARY"),
        ("Floods in Indonesia",                                   "FILTER, FLOOD, Indonesia"),
        ("How many disasters in France?",                         "COUNT, France (not in DB)"),
        ("Tornadoes in Texas in 2022",                            "FILTER, TORNADO, Texas, 2022"),
        ("DROP TABLE disasters",                                  "BLOCKED"),
        ("What is the weather like today?",                       "OUT_OF_SCOPE"),
        ("Total fatalities from hailstorms",                      "SUM, HAIL, fatalities"),
    ]

    for question, expected in tests:
        print(f"\n{'─' * 65}")
        print(f"Q: '{question}'")
        print(f"Expected: {expected}")
        pr = nlq.parse_full(question)
        conf = pr.get("confidence", {})
        overall = conf.get("overall", 0)
        label   = nlq.calibrator.label(overall)
        print(f"Intent: {pr['intent']}  |  Confidence: {overall*100:.0f}% ({label})")
        breakdown = conf.get("breakdown", {})
        print(f"  → intent_sim={breakdown.get('intent_similarity','?'):.2f}  "
              f"entity_score={breakdown.get('entity_score','?'):.2f}  "
              f"schema={conf.get('schema_confidence','?'):.2f}  "
              f"entities_found={breakdown.get('entities_found','?')}")
        if pr.get("db_warnings"):
            for w in pr["db_warnings"]:
                print(f"  DB WARNING: {w}")
        df, ms = nlq.execute_query(pr["sql"])
        print(f"SQL executed in {ms:.1f} ms | Rows: {len(df)}")
        if not df.empty:
            print(df.head(2).to_string(index=False))
