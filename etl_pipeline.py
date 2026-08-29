"""
Module 1: Data Ingestion & ETL
--------------------------------
Extract  -> read raw crime data from a CSV export (stand-in for a public
            API / government open-data portal pull).
Transform-> clean & standardize (trim whitespace, normalize casing,
            parse dates/times, drop invalid/duplicate rows, derive
            year/month/day/hour/weekday and a coarse category).
Load     -> bulk-insert the cleaned records into the relational database
            defined in models/database.py, and record an IngestLog entry.

Run standalone:  python -m etl.etl_pipeline
"""

import datetime
import sys
import os

import pandas as pd

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from config import Config
from models import db
from models.database import Crime, IngestLog

CATEGORY_MAP = {
    "theft": "property",
    "burglary": "property",
    "motor vehicle theft": "property",
    "vandalism": "property",
    "assault": "violent",
    "robbery": "violent",
    "homicide": "violent",
    "drug offense": "other",
    "fraud": "other",
    "public disorder": "other",
}

SEVERITY_DEFAULT = 2


def extract(csv_path=None):
    """Extract step: load the raw source file into a DataFrame."""
    csv_path = csv_path or Config.RAW_DATA_CSV
    if not os.path.exists(csv_path):
        raise FileNotFoundError(
            f"Raw data file not found at {csv_path}. "
            "Run `python scripts/generate_data.py` first (or point this at a real source)."
        )
    df = pd.read_csv(csv_path, dtype=str)
    return df


def transform(df: pd.DataFrame):
    """Transform step: clean, standardize, validate, and enrich the data."""
    rows_read = len(df)

    df = df.copy()

    # --- Standardize text fields ---
    df["primary_type"] = df["primary_type"].astype(str).str.strip().str.title()
    df["neighborhood"] = df["neighborhood"].astype(str).str.strip().str.title()
    df["city"] = df["city"].astype(str).str.strip().str.title()
    df["description"] = df["description"].fillna("").astype(str).str.strip()
    df.loc[df["description"] == "", "description"] = (
        df["primary_type"] + " reported in " + df["neighborhood"]
    )

    # --- Parse date/time ---
    df["date_parsed"] = pd.to_datetime(df["date"], errors="coerce")
    df["time"] = df["time"].fillna("00:00:00").astype(str).str.strip()

    # --- Coerce numeric fields ---
    df["latitude"] = pd.to_numeric(df["latitude"], errors="coerce")
    df["longitude"] = pd.to_numeric(df["longitude"], errors="coerce")
    df["severity_raw"] = pd.to_numeric(df["severity_raw"], errors="coerce")

    # --- Drop invalid rows: missing date, missing coords, unparseable severity ---
    before = len(df)
    df = df.dropna(subset=["date_parsed", "latitude", "longitude"])
    rows_dropped_missing = before - len(df)

    # --- Deduplicate exact-duplicate records ---
    before = len(df)
    df = df.drop_duplicates(
        subset=["date", "time", "primary_type", "neighborhood", "latitude", "longitude"]
    )
    rows_dropped_dupes = before - len(df)

    # --- Clip out-of-range coordinates (basic sanity bound around the city) ---
    df = df[df["latitude"].between(-90, 90) & df["longitude"].between(-180, 180)]

    # --- Fill / clamp severity ---
    df["severity_raw"] = df["severity_raw"].fillna(SEVERITY_DEFAULT).clip(1, 5).astype(int)

    # --- Derive temporal fields ---
    df["year"] = df["date_parsed"].dt.year
    df["month"] = df["date_parsed"].dt.month
    df["day"] = df["date_parsed"].dt.day
    df["weekday"] = df["date_parsed"].dt.day_name()
    df["hour"] = df["time"].str.slice(0, 2).astype(int)

    # --- Derive category from crime type ---
    df["category"] = (
        df["primary_type"].str.lower().map(CATEGORY_MAP).fillna("other")
    )

    # --- Standardize arrest flag ---
    df["arrest_made"] = df["arrest"].astype(str).str.upper().eq("Y")

    rows_loaded = len(df)
    stats = {
        "rows_read": rows_read,
        "rows_dropped_missing": rows_dropped_missing,
        "rows_dropped_dupes": rows_dropped_dupes,
        "rows_loaded": rows_loaded,
        "rows_rejected": rows_read - rows_loaded,
    }
    return df, stats


def load(df: pd.DataFrame, stats: dict, source_file: str, app=None):
    """Load step: bulk insert cleaned rows into the database."""
    from sqlalchemy import delete

    def _do_load():
        # Clear existing data for a clean re-run (idempotent ETL for the demo)
        db.session.execute(delete(Crime))
        db.session.commit()

        objects = []
        for _, r in df.iterrows():
            objects.append(
                Crime(
                    date=r["date_parsed"].date(),
                    time=r["time"],
                    year=int(r["year"]),
                    month=int(r["month"]),
                    day=int(r["day"]),
                    hour=int(r["hour"]),
                    weekday=r["weekday"],
                    crime_type=r["primary_type"],
                    category=r["category"],
                    description=r["description"][:256],
                    severity=int(r["severity_raw"]),
                    arrest_made=bool(r["arrest_made"]),
                    neighborhood=r["neighborhood"],
                    city=r["city"],
                    latitude=float(r["latitude"]),
                    longitude=float(r["longitude"]),
                )
            )
        db.session.bulk_save_objects(objects)
        db.session.commit()

        log = IngestLog(
            run_at=datetime.datetime.utcnow(),
            source_file=source_file,
            rows_read=stats["rows_read"],
            rows_loaded=stats["rows_loaded"],
            rows_rejected=stats["rows_rejected"],
            status="success",
            notes=str(stats),
        )
        db.session.add(log)
        db.session.commit()

    if app is not None:
        with app.app_context():
            _do_load()
    else:
        _do_load()


def run_etl(app=None, csv_path=None):
    """Full ETL orchestration: extract -> transform -> load."""
    csv_path = csv_path or Config.RAW_DATA_CSV
    df_raw = extract(csv_path)
    df_clean, stats = transform(df_raw)
    load(df_clean, stats, source_file=os.path.basename(csv_path), app=app)
    print(f"ETL complete: {stats}")
    return stats


if __name__ == "__main__":
    # Standalone run: build a minimal app context so db.session works.
    from flask import Flask
    from config import BASE_DIR

    flask_app = Flask(__name__)
    flask_app.config.from_object(Config)
    os.makedirs(os.path.join(BASE_DIR, "instance"), exist_ok=True)
    db.init_app(flask_app)
    with flask_app.app_context():
        db.create_all()
    run_etl(app=flask_app)
