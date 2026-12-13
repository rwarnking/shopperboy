import os
from datetime import timedelta
from pathlib import Path

from flask import Flask, jsonify, request, send_from_directory
from flask_migrate import Migrate
from flask_sqlalchemy import SQLAlchemy
from sqlalchemy import event
from sqlalchemy.engine import Engine
from werkzeug.exceptions import HTTPException
from werkzeug.routing import IntegerConverter


db = SQLAlchemy()
migrate = Migrate()
MAX_ID = 2**63 - 1
CONTENT_SECURITY_POLICY = (
    "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
    "img-src 'self' data:; base-uri 'self'; form-action 'self'; frame-ancestors 'none'"
)


class BoundedIntegerConverter(IntegerConverter):
    """Reject IDs that SQLite cannot represent instead of failing in the query."""

    def __init__(self, map, fixed_digits=0, min=None, max=None, signed=False):
        super().__init__(map, fixed_digits, min, MAX_ID if max is None else max, signed)


@event.listens_for(Engine, "connect")
def enable_sqlite_foreign_keys(connection, _record):
    if connection.__class__.__module__ == "sqlite3":
        cursor = connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()


class Setting(db.Model):
    __tablename__ = "settings"

    key = db.Column(db.String(100), primary_key=True)
    value = db.Column(db.String(255), nullable=False)


def create_app(config=None):
    base_dir = Path(__file__).resolve().parent.parent
    frontend_dir = base_dir / "frontend" / "dist"
    (base_dir / "data").mkdir(parents=True, exist_ok=True)

    app = Flask(__name__, static_folder=None)
    app.config.from_mapping(
        SECRET_KEY=os.environ.get("SHOPPERBOY_SECRET_KEY"),
        SQLALCHEMY_DATABASE_URI=os.environ.get(
            "DATABASE_URL",
            f"sqlite:///{base_dir / 'data' / 'shopperboy.db'}",
        ),
        SQLALCHEMY_TRACK_MODIFICATIONS=False,
        MAX_CONTENT_LENGTH=65536,
        JSON_SORT_KEYS=False,
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
        SESSION_COOKIE_SECURE=os.environ.get("SESSION_COOKIE_SECURE", "false").lower()
        == "true",
        PERMANENT_SESSION_LIFETIME=timedelta(days=30),
    )
    if config:
        app.config.update(config)
    if not app.config["SECRET_KEY"]:
        raise RuntimeError("SHOPPERBOY_SECRET_KEY must be configured.")

    app.url_map.converters["int"] = BoundedIntegerConverter
    db.init_app(app)
    migrate.init_app(app, db)
    from backend.analysis import analysis
    from backend.catalog import catalog
    from backend.identity import bootstrap_main_admin, identity, protect_requests
    from backend.inventory import inventory
    from backend.media import media
    from backend.money import money
    from backend.recurring import recurring
    from backend.recipes import recipes
    from backend.receipts import receipts
    from backend.shopping import shopping

    @app.before_request
    def receipt_upload_limit():
        if request.path == "/api/v1/receipts/extract" and request.method == "POST":
            request.max_content_length = 10 * 1024 * 1024

    app.before_request(protect_requests)
    app.register_blueprint(identity)
    app.register_blueprint(catalog)
    app.register_blueprint(analysis)
    app.register_blueprint(money)
    app.register_blueprint(recurring)
    app.register_blueprint(shopping)
    app.register_blueprint(inventory)
    app.register_blueprint(media)
    app.register_blueprint(recipes)
    app.register_blueprint(receipts)
    app.cli.add_command(bootstrap_main_admin)

    @app.errorhandler(HTTPException)
    def http_error(error):
        if request.path == "/api" or request.path.startswith("/api/"):
            return jsonify(error={"message": error.description}), error.code
        return error

    @app.errorhandler(OverflowError)
    def number_out_of_range(_error):
        # Oversized integers in query strings or JSON bodies cannot be bound to SQLite.
        return jsonify(error={"message": "A number is outside the supported range."}), 400

    @app.after_request
    def security_headers(response):
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "same-origin")
        response.headers.setdefault("Content-Security-Policy", CONTENT_SECURITY_POLICY)
        if request.path.startswith("/api/"):
            response.headers.setdefault("Cache-Control", "no-store")
        return response

    @app.get("/api/v1/health")
    def health():
        db.session.execute(db.text("SELECT 1"))
        return jsonify(status="ok", database="ok")

    @app.get("/api/v1/info")
    def info():
        return jsonify(
            name="Shopperboy",
            version="0.11.0",
            api="v1",
        )

    @app.get("/", defaults={"path": ""})
    @app.get("/<path:path>")
    def frontend(path):
        if path == "api" or path.startswith("api/"):
            return jsonify(error={"message": "Endpoint not found."}), 404
        target = frontend_dir / path
        if path and target.is_file():
            return send_from_directory(frontend_dir, path)
        if path.startswith("assets/"):
            return "Asset not found.", 404
        if (frontend_dir / "index.html").is_file():
            return send_from_directory(frontend_dir, "index.html")
        return (
            "Frontend build not found. Run the frontend build before starting "
            "the production server.",
            503,
        )

    return app
