"""Run an isolated disposable server for browser tests."""

import signal
from pathlib import Path
from tempfile import TemporaryDirectory

from backend.app import create_app, db


if __name__ == "__main__":
    def stop_server(_signal, _frame):
        raise SystemExit(0)

    signal.signal(signal.SIGTERM, stop_server)
    with TemporaryDirectory(prefix="shopperboy-browser-") as directory:
        app = create_app({
            "SECRET_KEY": "browser-test-secret",
            "SQLALCHEMY_DATABASE_URI": f"sqlite:///{Path(directory) / 'test.db'}",
        })
        with app.app_context():
            db.create_all()
        app.run(host="127.0.0.1", port=5151, use_reloader=False)
