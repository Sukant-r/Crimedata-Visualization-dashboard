# Crime Data Visualization Platform

An interactive, web-based platform for exploring crime data: filterable
maps and charts, KPI summaries, and simple predictive analytics
(trend forecasting + anomaly detection). Built as a 5-module system per
the project brief.

This build is **self-contained and ready to run** — it ships with a
realistic synthetic dataset and auto-runs the ETL pipeline on first
launch, so there's no external API key or database server to configure
before you can see it working. Swap in a real data source later (see
"Using real data" below) without changing the API or frontend.

## Quick start

**Requirements:** Python 3.9+ (any OS).

### Option A — one command

```bash
# macOS / Linux
./run.sh

# Windows
run.bat
```

### Option B — manual

```bash
python -m venv venv
source venv/bin/activate        # Windows: venv\Scripts\activate
pip install -r requirements.txt
python app.py
```

Then open **http://127.0.0.1:5000** in your browser.

The first launch will:
1. Generate a synthetic ~9,000-record raw crime dataset (`data/raw_crime_data.csv`) styled like a real city open-data export.
2. Run the ETL pipeline to clean/standardize it and load it into `instance/crime_data.db` (SQLite).
3. Start the Flask app serving the API + dashboard.

Subsequent launches reuse the existing database (no re-generation).

## Project structure

```
crime_dashboard/
├── app.py                   # Flask app entrypoint (wires all modules together)
├── config.py                 # Central configuration (DB URL, paths, thresholds)
├── requirements.txt
├── run.sh / run.bat           # One-command setup + launch
│
├── scripts/
│   └── generate_data.py       # Simulates a raw public-data export (Module 1 input)
│
├── etl/
│   └── etl_pipeline.py        # MODULE 1: Extract -> Transform -> Load
│
├── models/
│   ├── database.py            # MODULE 2: SQLAlchemy schema, backups, integrity checks
│   └── predictive.py          # MODULE 4: forecasting + anomaly detection
│
├── api/
│   └── routes.py              # MODULE 3: REST API (filter/aggregate endpoints)
│
├── templates/index.html        # MODULE 5: Dashboard UI
├── static/css/style.css
├── static/js/dashboard.js       # Fetches API data, renders charts/map
│
├── data/raw_crime_data.csv      # Generated raw source data (created on first run)
└── instance/crime_data.db        # SQLite database (created on first run)
```

## The 5 modules

1. **Data Ingestion & ETL** (`etl/etl_pipeline.py`) — reads the raw CSV
   (stand-in for a public API/portal pull), trims/standardizes text,
   parses dates, drops invalid/duplicate rows, derives year/month/day/
   hour/weekday/category fields, then bulk-loads into the database.
   Logs every run to an `ingest_logs` table for auditability.
2. **Data Storage & Management** (`models/database.py`) — relational
   schema (`crimes` table) with indexed temporal/categorical columns and
   lat/lon for geospatial queries, plus `run_integrity_check()` and
   `backup_database()` helpers.
3. **Backend API & Data Processing** (`api/routes.py`) — REST endpoints
   for filtering (date range, crime type, neighborhood, category) and
   aggregating (by type/category/neighborhood/time/hour/weekday),
   a paginated record list, a heatmap endpoint, and integrity/health
   endpoints.
4. **Analytics & Predictive Modeling** (`models/predictive.py`) —
   linear-regression trend forecasting of monthly crime counts (overall
   or per crime type/neighborhood), z-score based anomaly detection on
   daily counts, and a neighborhood correlation matrix.
5. **Interactive Visualization Dashboard** (`templates/`, `static/`) —
   responsive single-page dashboard: KPI cards, a Leaflet geospatial
   heatmap, Chart.js trend/bar/donut charts, a forecast chart with
   trend labeling, an anomaly list, and a paginated, filterable record
   table.

## API reference (all under `/api`)

| Endpoint | Description |
|---|---|
| `GET /api/meta/filters` | Distinct crime types / neighborhoods / categories / date bounds |
| `GET /api/crimes` | Paginated record list (filters: `start_date`, `end_date`, `crime_type`, `neighborhood`, `category`, `page`, `per_page`) |
| `GET /api/stats/summary` | Total, arrest rate, avg severity, top type/area |
| `GET /api/stats/by_type` | Counts grouped by crime type |
| `GET /api/stats/by_category` | Counts grouped by category |
| `GET /api/stats/by_neighborhood` | Counts grouped by neighborhood |
| `GET /api/stats/by_time?granularity=month\|hour\|weekday` | Time-series counts |
| `GET /api/geo/heatmap?limit=3000` | Lat/lon/weight points for the map |
| `GET /api/predict/forecast?crime_type=&neighborhood=&horizon=3` | Monthly forecast |
| `GET /api/predict/anomalies?crime_type=&neighborhood=` | Anomalous days (z-score) |
| `GET /api/predict/correlation` | Neighborhood correlation matrix |
| `GET /api/system/integrity` | Data integrity check report |

All list/stat endpoints accept the same filter query params.

## Using real data

Replace the synthetic source with a live feed by editing
`etl/etl_pipeline.py`'s `extract()` step to pull from a real open-data
API (e.g. a city's Socrata/ArcGIS crime-data endpoint) instead of
reading `data/raw_crime_data.csv`, as long as it's mapped to these raw
columns before `transform()`: `date, time, primary_type, description,
neighborhood, city, latitude, longitude, arrest, severity_raw`. Then
re-run:

```bash
python -m etl.etl_pipeline
```

## Switching to PostgreSQL + PostGIS

By default the app uses SQLite (`instance/crime_data.db`) for
zero-setup portability. To use PostgreSQL instead:

```bash
pip install psycopg2-binary
export CRIME_DB_URL="postgresql://user:pass@localhost:5432/crimedb"
python app.py
```

The schema is plain SQLAlchemy (no PostGIS-specific types), so it works
unchanged against PostgreSQL; add PostGIS geometry columns later via
GeoAlchemy2 if you need true spatial indexing/queries.

## Notes on the demo dataset

`scripts/generate_data.py` creates a 3-year synthetic dataset for a
fictional city ("Springfield") with realistic seasonal/weekly patterns
and an intentional upward trend in theft and downward trend in
vandalism, so the forecasting module has a real signal to detect. It
also injects messy data (inconsistent casing, missing values, duplicate
rows) so the ETL step has genuine cleaning work to do — this is for
demonstration only and does not represent any real jurisdiction.
