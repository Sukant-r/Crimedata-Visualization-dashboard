"""
Simulates a raw public crime-data export (the kind you'd download from a
city open-data portal or pull via its Socrata/ArcGIS API) so the platform
is runnable offline, out of the box, without needing live API credentials.

Swap this out for real ingestion later by pointing etl/etl_pipeline.py's
`extract()` step at a live endpoint (e.g. Chicago/NYC/LA open-data APIs)
that returns the same raw columns.

Intentionally injects messiness (missing values, inconsistent casing,
stray whitespace, duplicate rows) so the ETL step has real cleaning to do.
"""

import csv
import os
import random
from datetime import date, timedelta

random.seed(42)

BASE_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
OUT_PATH = os.path.join(BASE_DIR, "data", "raw_crime_data.csv")

CITY = "Springfield"
CITY_LAT, CITY_LON = 39.7817, -89.6501  # Springfield, IL as a stand-in coordinate anchor

NEIGHBORHOODS = {
    "Downtown": (0.00, 0.00),
    "Riverside": (0.04, -0.03),
    "Oak Park": (-0.03, 0.02),
    "Maple Heights": (0.02, 0.05),
    "Lincoln Square": (-0.05, -0.02),
    "Westgate": (-0.02, -0.05),
    "Eastwood": (0.05, 0.03),
    "Southport": (-0.04, 0.04),
}

CRIME_TYPES = {
    "Theft": ("property", 2, 1.0),
    "Burglary": ("property", 3, 0.7),
    "Motor Vehicle Theft": ("property", 3, 0.5),
    "Vandalism": ("property", 1, 0.8),
    "Assault": ("violent", 4, 0.4),
    "Robbery": ("violent", 4, 0.3),
    "Homicide": ("violent", 5, 0.02),
    "Drug Offense": ("other", 2, 0.6),
    "Fraud": ("other", 2, 0.5),
    "Public Disorder": ("other", 1, 0.7),
}

START_DATE = date(2023, 1, 1)
END_DATE = date(2025, 12, 31)
N_DAYS = (END_DATE - START_DATE).days + 1


def seasonal_weight(d: date, crime_type: str) -> float:
    """Rough seasonality + weekly pattern + a slow upward/downward trend per type."""
    # More property crime in winter holidays, more violent crime in summer
    month_factor = 1.0
    if crime_type in ("Theft", "Burglary") and d.month in (11, 12):
        month_factor = 1.4
    if crime_type in ("Assault", "Robbery", "Public Disorder") and d.month in (6, 7, 8):
        month_factor = 1.5

    weekday_factor = 1.3 if d.weekday() in (4, 5) else 1.0  # busier Fri/Sat

    # gentle trend: theft trending up, vandalism trending down over the 3 years
    days_elapsed = (d - START_DATE).days
    trend = 1.0
    if crime_type == "Theft":
        trend = 1.0 + 0.00035 * days_elapsed
    elif crime_type == "Vandalism":
        trend = 1.0 - 0.00015 * days_elapsed

    return month_factor * weekday_factor * trend


def random_time():
    hour = random.choices(
        population=list(range(24)),
        weights=[3, 2, 1, 1, 1, 1, 2, 3, 4, 4, 4, 5, 5, 5, 5, 5, 6, 7, 8, 8, 7, 6, 5, 4],
        k=1,
    )[0]
    minute = random.randint(0, 59)
    second = random.randint(0, 59)
    return f"{hour:02d}:{minute:02d}:{second:02d}", hour


def make_row(record_id, d: date):
    crime_type = random.choices(
        population=list(CRIME_TYPES.keys()),
        weights=[CRIME_TYPES[c][2] * seasonal_weight(d, c) for c in CRIME_TYPES],
        k=1,
    )[0]
    category, base_severity, _ = CRIME_TYPES[crime_type]
    severity = max(1, min(5, base_severity + random.choice([-1, 0, 0, 0, 1])))

    neighborhood = random.choice(list(NEIGHBORHOODS.keys()))
    dlat, dlon = NEIGHBORHOODS[neighborhood]
    lat = CITY_LAT + dlat + random.uniform(-0.008, 0.008)
    lon = CITY_LON + dlon + random.uniform(-0.008, 0.008)

    time_str, hour = random_time()
    arrest = random.random() < (0.55 if category == "property" else 0.35)

    # Inject messiness: casing inconsistency, stray whitespace, occasional missing coords/desc
    raw_type = crime_type.upper() if random.random() < 0.15 else crime_type
    raw_neighborhood = f" {neighborhood} " if random.random() < 0.1 else neighborhood
    lat_out = "" if random.random() < 0.01 else round(lat, 6)
    lon_out = "" if random.random() < 0.01 else round(lon, 6)
    desc = "" if random.random() < 0.2 else f"{crime_type} reported in {neighborhood}"

    return {
        "record_id": record_id,
        "date": d.isoformat(),
        "time": time_str,
        "primary_type": raw_type,
        "description": desc,
        "neighborhood": raw_neighborhood,
        "city": CITY,
        "latitude": lat_out,
        "longitude": lon_out,
        "arrest": "Y" if arrest else "N",
        "severity_raw": severity,
    }


def generate(n_records=9000):
    rows = []
    for i in range(n_records):
        offset = random.randint(0, N_DAYS - 1)
        d = START_DATE + timedelta(days=offset)
        rows.append(make_row(i + 1, d))

    # Inject a handful of exact duplicate rows to simulate portal export glitches
    for _ in range(40):
        rows.append(random.choice(rows).copy())

    os.makedirs(os.path.dirname(OUT_PATH), exist_ok=True)
    fieldnames = list(rows[0].keys())
    with open(OUT_PATH, "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)

    print(f"Generated {len(rows)} raw records -> {OUT_PATH}")


if __name__ == "__main__":
    generate()
