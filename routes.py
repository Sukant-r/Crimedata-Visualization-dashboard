"""
Module 3: Backend API & Data Processing
------------------------------------------
RESTful endpoints consumed by the frontend dashboard. All endpoints
accept optional query-string filters:

    start_date=YYYY-MM-DD
    end_date=YYYY-MM-DD
    crime_type=Theft
    neighborhood=Downtown
    category=violent|property|other

and return JSON.
"""

import datetime

from flask import Blueprint, jsonify, request
from sqlalchemy import func

from models import db
from models.database import Crime, run_integrity_check
from models.predictive import forecast_monthly_counts, detect_anomalies, correlation_matrix

api_bp = Blueprint("api", __name__, url_prefix="/api")


def _apply_filters(query):
    start_date = request.args.get("start_date")
    end_date = request.args.get("end_date")
    crime_type = request.args.get("crime_type")
    neighborhood = request.args.get("neighborhood")
    category = request.args.get("category")

    if start_date:
        query = query.filter(Crime.date >= datetime.date.fromisoformat(start_date))
    if end_date:
        query = query.filter(Crime.date <= datetime.date.fromisoformat(end_date))
    if crime_type:
        query = query.filter(Crime.crime_type == crime_type)
    if neighborhood:
        query = query.filter(Crime.neighborhood == neighborhood)
    if category:
        query = query.filter(Crime.category == category)
    return query


@api_bp.route("/health")
def health():
    return jsonify({"status": "ok", "time": datetime.datetime.utcnow().isoformat()})


@api_bp.route("/meta/filters")
def meta_filters():
    """Distinct values to populate frontend filter dropdowns."""
    crime_types = [r[0] for r in db.session.query(Crime.crime_type).distinct().order_by(Crime.crime_type)]
    neighborhoods = [r[0] for r in db.session.query(Crime.neighborhood).distinct().order_by(Crime.neighborhood)]
    categories = [r[0] for r in db.session.query(Crime.category).distinct().order_by(Crime.category)]
    date_bounds = db.session.query(func.min(Crime.date), func.max(Crime.date)).first()

    return jsonify({
        "crime_types": crime_types,
        "neighborhoods": neighborhoods,
        "categories": categories,
        "min_date": date_bounds[0].isoformat() if date_bounds[0] else None,
        "max_date": date_bounds[1].isoformat() if date_bounds[1] else None,
    })


@api_bp.route("/crimes")
def list_crimes():
    """Paginated, filterable list of individual crime records."""
    page = int(request.args.get("page", 1))
    per_page = min(int(request.args.get("per_page", 50)), 500)

    query = _apply_filters(Crime.query).order_by(Crime.date.desc())
    total = query.count()
    records = query.offset((page - 1) * per_page).limit(per_page).all()

    return jsonify({
        "total": total,
        "page": page,
        "per_page": per_page,
        "results": [r.to_dict() for r in records],
    })


@api_bp.route("/stats/summary")
def stats_summary():
    query = _apply_filters(Crime.query)
    total = query.count()
    arrests = query.filter(Crime.arrest_made == True).count()  # noqa: E712
    avg_severity = query.with_entities(func.avg(Crime.severity)).scalar() or 0
    top_type_row = (
        _apply_filters(Crime.query)
        .with_entities(Crime.crime_type, func.count(Crime.id).label("c"))
        .group_by(Crime.crime_type)
        .order_by(func.count(Crime.id).desc())
        .first()
    )
    top_neighborhood_row = (
        _apply_filters(Crime.query)
        .with_entities(Crime.neighborhood, func.count(Crime.id).label("c"))
        .group_by(Crime.neighborhood)
        .order_by(func.count(Crime.id).desc())
        .first()
    )

    return jsonify({
        "total_records": total,
        "arrest_count": arrests,
        "arrest_rate": round(arrests / total, 3) if total else 0,
        "avg_severity": round(float(avg_severity), 2),
        "top_crime_type": top_type_row[0] if top_type_row else None,
        "top_neighborhood": top_neighborhood_row[0] if top_neighborhood_row else None,
    })


@api_bp.route("/stats/by_type")
def stats_by_type():
    query = _apply_filters(Crime.query)
    rows = (
        query.with_entities(Crime.crime_type, func.count(Crime.id))
        .group_by(Crime.crime_type)
        .order_by(func.count(Crime.id).desc())
        .all()
    )
    return jsonify([{"crime_type": r[0], "count": r[1]} for r in rows])


@api_bp.route("/stats/by_category")
def stats_by_category():
    query = _apply_filters(Crime.query)
    rows = (
        query.with_entities(Crime.category, func.count(Crime.id))
        .group_by(Crime.category)
        .all()
    )
    return jsonify([{"category": r[0], "count": r[1]} for r in rows])


@api_bp.route("/stats/by_neighborhood")
def stats_by_neighborhood():
    query = _apply_filters(Crime.query)
    rows = (
        query.with_entities(Crime.neighborhood, func.count(Crime.id))
        .group_by(Crime.neighborhood)
        .order_by(func.count(Crime.id).desc())
        .all()
    )
    return jsonify([{"neighborhood": r[0], "count": r[1]} for r in rows])


@api_bp.route("/stats/by_time")
def stats_by_time():
    """Time series aggregated by month (or by hour-of-day if granularity=hour)."""
    granularity = request.args.get("granularity", "month")
    query = _apply_filters(Crime.query)

    if granularity == "hour":
        rows = (
            query.with_entities(Crime.hour, func.count(Crime.id))
            .group_by(Crime.hour)
            .order_by(Crime.hour)
            .all()
        )
        return jsonify([{"hour": r[0], "count": r[1]} for r in rows])

    if granularity == "weekday":
        rows = (
            query.with_entities(Crime.weekday, func.count(Crime.id))
            .group_by(Crime.weekday)
            .all()
        )
        order = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
        data = {r[0]: r[1] for r in rows}
        return jsonify([{"weekday": d, "count": data.get(d, 0)} for d in order])

    # default: monthly
    rows = (
        query.with_entities(Crime.year, Crime.month, func.count(Crime.id))
        .group_by(Crime.year, Crime.month)
        .order_by(Crime.year, Crime.month)
        .all()
    )
    return jsonify([
        {"period": f"{r[0]:04d}-{r[1]:02d}", "count": r[2]} for r in rows
    ])


@api_bp.route("/geo/heatmap")
def geo_heatmap():
    """Lightweight lat/lon list for the frontend heatmap layer (capped for performance)."""
    limit = min(int(request.args.get("limit", 3000)), 10000)
    query = _apply_filters(Crime.query)
    rows = query.with_entities(Crime.latitude, Crime.longitude, Crime.severity).limit(limit).all()
    return jsonify([{"lat": r[0], "lon": r[1], "weight": r[2]} for r in rows])


@api_bp.route("/predict/forecast")
def predict_forecast():
    crime_type = request.args.get("crime_type")
    neighborhood = request.args.get("neighborhood")
    horizon = int(request.args.get("horizon", 3))
    result = forecast_monthly_counts(crime_type=crime_type, neighborhood=neighborhood, horizon=horizon)
    return jsonify(result)


@api_bp.route("/predict/anomalies")
def predict_anomalies():
    crime_type = request.args.get("crime_type")
    neighborhood = request.args.get("neighborhood")
    result = detect_anomalies(crime_type=crime_type, neighborhood=neighborhood)
    return jsonify(result)


@api_bp.route("/predict/correlation")
def predict_correlation():
    return jsonify(correlation_matrix())


@api_bp.route("/system/integrity")
def system_integrity():
    return jsonify(run_integrity_check())
