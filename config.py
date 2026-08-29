"""
Central configuration for the Crime Data Visualization Platform.

NOTE ON DATABASE CHOICE:
The project brief specifies PostgreSQL + PostGIS for production-grade
geospatial storage. This reference build uses SQLite by default so that
the project is truly "zero-setup, ready to run" without requiring a
separate database server to be installed/configured first.

The code is written against the SQLAlchemy ORM only (no raw PostGIS
functions), so switching to PostgreSQL later is a one-line change:
just set the CRIME_DB_URL environment variable, e.g.

    export CRIME_DB_URL="postgresql://user:pass@localhost:5432/crimedb"

and (optionally) enable the PostGIS extension in that database.
"""

import os

BASE_DIR = os.path.abspath(os.path.dirname(__file__))


class Config:
    # Falls back to a local SQLite file if no external DB URL is provided.
    SQLALCHEMY_DATABASE_URI = os.environ.get(
        "CRIME_DB_URL", f"sqlite:///{os.path.join(BASE_DIR, 'instance', 'crime_data.db')}"
    )
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    JSON_SORT_KEYS = False

    RAW_DATA_CSV = os.path.join(BASE_DIR, "data", "raw_crime_data.csv")

    # Forecasting settings
    FORECAST_HORIZON_MONTHS = 3
    ANOMALY_Z_THRESHOLD = 2.0
