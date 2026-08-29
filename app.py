"""
Crime Data Visualization Platform - main application entrypoint.

Wires together:
  Module 1: ETL           (etl/etl_pipeline.py)
  Module 2: Storage        (models/database.py)
  Module 3: Backend API     (api/routes.py)
  Module 4: Predictive      (models/predictive.py, exposed via api/routes.py)
  Module 5: Dashboard UI    (templates/index.html + static/)

Run:
    python app.py
Then open http://127.0.0.1:5000 in a browser.
"""

import os

from flask import Flask, render_template
from flask_cors import CORS

from config import Config, BASE_DIR
from models import db
from models.database import Crime
from api.routes import api_bp


def create_app():
    app = Flask(__name__)
    app.config.from_object(Config)

    os.makedirs(os.path.join(BASE_DIR, "instance"), exist_ok=True)

    CORS(app)
    db.init_app(app)
    app.register_blueprint(api_bp)

    with app.app_context():
        db.create_all()
        # Auto-run the ETL pipeline on first launch if the DB is empty,
        # so the project is genuinely "ready to run" out of the box.
        if Crime.query.count() == 0:
            _bootstrap_data(app)

    @app.route("/")
    def index():
        return render_template("index.html")

    return app


def _bootstrap_data(app):
    from config import Config as Cfg
    from scripts.generate_data import generate, OUT_PATH
    from etl.etl_pipeline import run_etl

    if not os.path.exists(Cfg.RAW_DATA_CSV):
        print("No raw data found - generating synthetic sample dataset...")
        generate()
    print("Database is empty - running ETL pipeline to populate it...")
    run_etl(app=app)


app = create_app()

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port, debug=True)
