import os
from pathlib import Path

from flask import Flask, jsonify, send_from_directory
from flask_migrate import Migrate
from flask_sqlalchemy import SQLAlchemy


db = SQLAlchemy()
migrate = Migrate()


class Setting(db.Model):
    __tablename__ = "settings"

    key = db.Column(db.String(100), primary_key=True)
    value = db.Column(db.String(255), nullable=False)


def create_app(config=None):
    base_dir = Path(__file__).resolve().parent.parent
    frontend_dir = base_dir / "frontend" / "dist"
    (base_dir / "data").mkdir(parents=True, exist_ok=True)

    app = Flask(
        __name__,
        static_folder=str(frontend_dir),
        static_url_path="/",
    )
    app.config.from_mapping(
        SECRET_KEY=os.environ.get("SHOPPERBOY_SECRET_KEY", "development-only-change-me"),
        SQLALCHEMY_DATABASE_URI=os.environ.get(
            "DATABASE_URL",
            f"sqlite:///{base_dir / 'data' / 'shopperboy.db'}",
        ),
        SQLALCHEMY_TRACK_MODIFICATIONS=False,
        JSON_SORT_KEYS=False,
    )
    if config:
        app.config.update(config)

    db.init_app(app)
    migrate.init_app(app, db)

    @app.get("/api/v1/health")
    def health():
        db.session.execute(db.text("SELECT 1"))
        return jsonify(status="ok", database="ok")

    @app.get("/api/v1/info")
    def info():
        return jsonify(
            name="Shopperboy",
            version="0.1.0",
            api="v1",
        )

    @app.get("/", defaults={"path": ""})
    @app.get("/<path:path>")
    def frontend(path):
        if path.startswith("api/"):
            return jsonify(error="not_found"), 404
        target = frontend_dir / path
        if path and target.is_file():
            return send_from_directory(frontend_dir, path)
        if (frontend_dir / "index.html").is_file():
            return send_from_directory(frontend_dir, "index.html")
        return (
            "Frontend build not found. Run the frontend build before starting "
            "the production server.",
            503,
        )

    return app
