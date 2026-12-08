"""Vocabulary for the rule-based natural-language engine."""
from __future__ import annotations

DISASTER_SYNONYMS: dict[str, str] = {
    "earthquake": "EARTHQUAKE", "quake": "EARTHQUAKE", "seismic event": "EARTHQUAKE",
    "tremor": "EARTHQUAKE", "temblor": "EARTHQUAKE", "seismic": "EARTHQUAKE",
    "flood": "FLOOD", "flooding": "FLOOD", "flash flood": "FLOOD", "inundation": "FLOOD",
    "deluge": "FLOOD", "floodwater": "FLOOD", "flash flooding": "FLOOD",
    "tornado": "TORNADO", "twister": "TORNADO", "waterspout": "TORNADO",
    "severe storm": "SEVERE_STORM", "thunderstorm": "SEVERE_STORM", "severe_storm": "SEVERE_STORM",
    "storm": "SEVERE_STORM", "derecho": "SEVERE_STORM", "squall": "SEVERE_STORM",
    "thunderstorm wind": "SEVERE_STORM", "windstorm": "SEVERE_STORM",
    "hail": "HAIL", "hailstorm": "HAIL", "hailstone": "HAIL", "hail storm": "HAIL",
    "landslide": "LANDSLIDE", "mudslide": "LANDSLIDE", "debris flow": "LANDSLIDE",
    "rockslide": "LANDSLIDE", "land slide": "LANDSLIDE", "rockfall": "LANDSLIDE", "mud flow": "LANDSLIDE",
    "wildfire": "WILDFIRE", "wild fire": "WILDFIRE", "bushfire": "WILDFIRE",
    "forest fire": "WILDFIRE", "brush fire": "WILDFIRE", "wildland fire": "WILDFIRE",
}

# Hazards that exist in the world but not in this dataset — answered honestly.
UNSUPPORTED_HAZARDS: dict[str, str] = {
    "hurricane": "hurricanes / tropical cyclones", "typhoon": "hurricanes / tropical cyclones",
    "cyclone": "hurricanes / tropical cyclones", "tropical storm": "hurricanes / tropical cyclones",
    "volcano": "volcanic eruptions", "volcanic": "volcanic eruptions", "eruption": "volcanic eruptions",
    "drought": "droughts", "heatwave": "heat waves", "heat wave": "heat waves",
    "blizzard": "winter storms", "snowstorm": "winter storms", "avalanche": "avalanches",
    "tsunami wave height": "tsunami run-up observations",
}

UNSUPPORTED_FEATURES: list[tuple[str, str]] = [
    (r"\b(gdp|gross domestic product)\b", "GDP / macro-economic output"),
    (r"\b(insured loss|insurance payout|insurance claim|insured damage)\b", "insured losses"),
    (r"\b(buildings? (damaged|destroyed)|homes? destroyed|houses? destroyed)\b", "building damage counts"),
    (r"\b(people affected|people displaced|displaced|evacuat\w+|homeless)\b", "displaced / affected population"),
    (r"\b(population density|worldpop|demographics?)\b", "population exposure"),
]

OUT_OF_SCOPE: list[str] = [
    r"\b(weather forecast|forecast for|tomorrow|current weather|temperature outside)\b",
    r"\b(stock|share price|currency|bitcoin|crypto)\b",
    r"\b(football|cricket|election|president|prime minister)\b",
    r"\b(recipe|restaurant|hotel|tourism)\b",
    r"\b(covid|vaccine|hospital)\b",
    r"^\s*(hi|hello|hey|thanks|thank you)\b[\s!.?]*$",
]

WORD_NUMBERS: dict[str, int] = {
    "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8,
    "nine": 9, "ten": 10, "eleven": 11, "twelve": 12, "fifteen": 15, "twenty": 20,
    "twenty five": 25, "thirty": 30, "fifty": 50, "hundred": 100,
}

MONTHS: dict[str, int] = {
    "january": 1, "february": 2, "march": 3, "april": 4, "may": 5, "june": 6, "july": 7,
    "august": 8, "september": 9, "october": 10, "november": 11, "december": 12,
    "jan": 1, "feb": 2, "mar": 3, "apr": 4, "jun": 6, "jul": 7, "aug": 8, "sep": 9, "sept": 9,
    "oct": 10, "nov": 11, "dec": 12,
}

# Extra country aliases on top of names found in the data. "us"/"uk" are also
# resolved contextually in entities.py so "tell us" never matches the US.
COUNTRY_ALIASES: dict[str, str] = {
    "usa": "USA", "u.s.": "USA", "u.s.a.": "USA", "united states": "USA", "america": "USA",
    "american": "USA", "uk": "GBR", "u.k.": "GBR", "britain": "GBR", "england": "GBR",
    "indian": "IND", "indonesian": "IDN", "japanese": "JPN", "chinese": "CHN", "mexican": "MEX",
    "chilean": "CHL", "peruvian": "PER", "filipino": "PHL", "philippine": "PHL",
    "turkish": "TUR", "iranian": "IRN", "greek": "GRC", "italian": "ITA", "russian": "RUS",
    "nepalese": "NPL", "australian": "AUS", "canadian": "CAN", "new zealand": "NZL", "png": "PNG",
}

# Well-known countries that may be absent from the data: recognised so the
# engine can say "not in this dataset" instead of silently ignoring them.
KNOWN_COUNTRIES: dict[str, str] = {
    "france": "FRA", "germany": "DEU", "spain": "ESP", "brazil": "BRA", "egypt": "EGY",
    "nigeria": "NGA", "kenya": "KEN", "south africa": "ZAF", "bangladesh": "BGD",
    "thailand": "THA", "vietnam": "VNM", "argentina": "ARG", "colombia": "COL",
    "pakistan": "PAK", "sweden": "SWE", "norway": "NOR", "poland": "POL", "ukraine": "UKR",
    "saudi arabia": "SAU", "iraq": "IRQ", "afghanistan": "AFG", "china": "CHN", "india": "IND",
}

INTENT_TEMPLATES: dict[str, list[str]] = {
    "COUNT": [
        "how many disasters occurred", "count the number of events", "what is the total count of disasters",
        "how many floods occurred in this country", "how many floods occurred in this state",
        "number of earthquakes in the database", "how many tornadoes were there",
        "how many times did flooding happen", "count of disaster occurrences",
        "what is the frequency of tornadoes", "tell me how many incidents happened",
    ],
    "SUM": [
        "what is the total economic loss", "sum of economic losses from floods", "total damage cost",
        "how much money was lost to disasters", "total financial loss from disasters",
        "aggregate economic damage", "total cost of tornado damage", "total number of deaths",
        "sum up all fatalities", "combined fatalities across all events", "how many people died",
        "how many people were injured", "total injuries from storms",
    ],
    "AVG": [
        "what is the average magnitude", "average earthquake magnitude", "mean economic loss per event",
        "average fatalities per disaster", "what is the mean depth of earthquakes",
        "average duration of events", "typical magnitude of earthquakes", "average hail size",
    ],
    "MAX_MIN": [
        "which disaster had the highest magnitude", "what is the maximum economic loss",
        "largest earthquake by magnitude", "deadliest disaster event", "strongest earthquake recorded",
        "most expensive disaster", "lowest economic loss event", "which event killed the most people",
        "most destructive disaster", "what was the biggest tornado",
    ],
    "GROUP_BY": [
        "show disasters by country", "break down events by disaster type", "disasters per country",
        "group by severity tier", "events by state", "disaster distribution by type",
        "show event counts for each hazard type", "breakdown of events by location",
    ],
    "ORDER_RANK": [
        "rank countries by disaster count", "top countries by economic loss", "rank states by fatalities",
        "which countries have the most disasters", "show the most affected states ranked",
        "which state has the most tornadoes",
    ],
    "TOP_N": [
        "show the top 5 events", "top ten deadliest events", "list top 3 earthquakes by magnitude",
        "top 20 most expensive disasters", "five worst tornadoes", "give me the top 10 events by loss",
        "list the 10 most damaging storms",
    ],
    "FILTER": [
        "show earthquakes from 2022", "floods in this country", "disasters in this state",
        "catastrophic events only", "tornadoes in this state", "hailstorms in 2023",
        "events with fatalities greater than 100", "show me all 2020 flood events", "list recent floods",
    ],
    "COMPARE": [
        "compare floods and earthquakes", "india versus usa disaster count",
        "difference between earthquake and flood damage", "floods versus storms",
        "which has more events floods or tornadoes", "compare texas and oklahoma",
    ],
    "TREND": [
        "show yearly disaster trends", "annual trend of economic losses",
        "how have disasters changed over the years", "year by year breakdown", "events per year",
        "yearly fatality trends", "total damage by year", "annual disaster frequency",
    ],
    "SEASONAL": [
        "which month has the most tornadoes", "monthly distribution of floods",
        "seasonality of hail", "events by month", "what time of year do storms peak",
    ],
    "JOIN_EARTHQUAKE": [
        "show earthquake details with magnitude and depth", "earthquake events with seismic metrics",
        "show magnitude and intensity for earthquakes", "earthquakes with tsunami flag",
        "show earthquake focal depth", "deep earthquakes",
    ],
    "JOIN_STORM": [
        "show storm details with wind speed", "tornado events with ef scale information",
        "flood events with flood cause", "show hail size for hailstorms", "storm wind gust data",
    ],
    "DISTINCT": [
        "list all disaster types", "what types of disasters are available",
        "show all unique hazard categories", "what kinds of disasters exist",
        "list all severity tiers", "show all countries in the database",
    ],
    "SUMMARY": [
        "give me a database summary", "overview of the disaster database",
        "how many records are in the database", "database statistics", "what data do you have",
        "how big is the dataset",
    ],
    "SUBTYPE": [
        "show disaster subtypes", "what subtypes exist", "break down by subtype",
        "what are the sub types of floods",
    ],
    "CASCADE": [
        "wildfires followed by floods within 55 km and 365 days",
        "find disasters followed by another hazard within distance and days",
        "landslides after wildfires within 50 km and 180 days grouped by state",
        "wildfires preceded by severe storms within 80 km and 7 days",
    ],
}
