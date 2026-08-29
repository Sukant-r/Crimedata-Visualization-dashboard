"""
Module 2: Data Storage & Management
------------------------------------
Defines the relational schema used to store cleaned, standardized crime
records (structured fields + latitude/longitude for geospatial queries),
plus helper functions for backups and integrity checks.

If run against PostgreSQL with the PostGIS extension enabled, the
`latitude`/`longitude` columns here could be replaced with a single
`geometry(Point, 4326)` column (via GeoAlchemy2) without changing any
of the API/analytics layers, since they only ever consume lat/lon pairs.
"""

import datetime
import os
import shutil

from models import db


class Crime(db.Model):
    __tablename__ = "crimes"

    id = db.Column(db.Integer, primary_key=True)

    # Temporal fields (kept denormalized/pre-computed for fast filtering & aggregation)
    date = db.Column(db.Date, nullable=False, index=True)
    time = db.Column(db.String(8), nullable=False)  # HH:MM:SS
    year = db.Column(db.Integer, nullable=False, index=True)
    month = db.Column(db.Integer, nullable=False, index=True)
    day = db.Column(db.Integer, nullable=False)
    hour = db.Column(db.Integer, nullable=False, index=True)
    weekday = db.Column(db.String(10), nullable=False)

    # Categorical fields
    crime_type = db.Column(db.String(64), nullable=False, index=True)
    category = db.Column(db.String(32), nullable=False, index=True)  # violent / property / other
    description = db.Column(db.String(256))
    severity = db.Column(db.Integer, nullable=False)  # 1 (minor) - 5 (severe)
    arrest_made = db.Column(db.Boolean, default=False)

    # Location fields (geospatial)
    neighborhood = db.Column(db.String(64), nullable=False, index=True)
    city = db.Column(db.String(64), nullable=False, default="Springfield")
    latitude = db.Column(db.Float, nullable=False)
    longitude = db.Column(db.Float, nullable=False)

    created_at = db.Column(db.DateTime, default=datetime.datetime.utcnow)

    def to_dict(self):
        return {
            "id": self.id,
            "date": self.date.isoformat(),
            "time": self.time,
            "year": self.year,
            "month": self.month,
            "day": self.day,
            "hour": self.hour,
            "weekday": self.weekday,
            "crime_type": self.crime_type,
            "category": self.category,
            "description": self.description,
            "severity": self.severity,
            "arrest_made": self.arrest_made,
            "neighborhood": self.neighborhood,
            "city": self.city,
            "latitude": self.latitude,
            "longitude": self.longitude,
        }


class IngestLog(db.Model):
    """Tracks each ETL run for auditability / integrity checks."""

    __tablename__ = "ingest_logs"

    id = db.Column(db.Integer, primary_key=True)
    run_at = db.Column(db.DateTime, default=datetime.datetime.utcnow)
    source_file = db.Column(db.String(256))
    rows_read = db.Column(db.Integer)
    rows_loaded = db.Column(db.Integer)
    rows_rejected = db.Column(db.Integer)
    status = db.Column(db.String(16))  # success / failed
    notes = db.Column(db.Text)


def run_integrity_check():
    """Basic integrity checks: null coordinates, invalid severities, future dates."""
    issues = []

    bad_coords = Crime.query.filter(
        (Crime.latitude == None) | (Crime.longitude == None)  # noqa: E711
    ).count()
    if bad_coords:
        issues.append(f"{bad_coords} records with missing coordinates")

    bad_severity = Crime.query.filter(
        (Crime.severity < 1) | (Crime.severity > 5)
    ).count()
    if bad_severity:
        issues.append(f"{bad_severity} records with out-of-range severity")

    future_dates = Crime.query.filter(Crime.date > datetime.date.today()).count()
    if future_dates:
        issues.append(f"{future_dates} records with future dates")

    total = Crime.query.count()
    return {
        "total_records": total,
        "issues_found": len(issues),
        "issues": issues,
        "status": "OK" if not issues else "WARNING",
    }


def backup_database(sqlite_path, backup_dir):
    """Simple file-copy backup for the SQLite dev database."""
    os.makedirs(backup_dir, exist_ok=True)
    if not os.path.exists(sqlite_path):
        return None
    timestamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    backup_path = os.path.join(backup_dir, f"crime_data_backup_{timestamp}.db")
    shutil.copy2(sqlite_path, backup_path)
    return backup_path
