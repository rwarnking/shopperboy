from backend.app import create_app


def test_health_endpoint():
    app = create_app(
        {
            "TESTING": True,
            "SECRET_KEY": "test-key",
            "SQLALCHEMY_DATABASE_URI": "sqlite:///:memory:",
        }
    )
    with app.test_client() as client:
        response = client.get("/api/v1/health")
        assert response.status_code == 200
        assert response.get_json() == {"status": "ok", "database": "ok"}


def test_info_endpoint():
    app = create_app(
        {
            "TESTING": True,
            "SECRET_KEY": "test-key",
            "SQLALCHEMY_DATABASE_URI": "sqlite:///:memory:",
        }
    )
    with app.test_client() as client:
        response = client.get("/api/v1/info")
        assert response.status_code == 200
        assert response.get_json()["version"] == "0.10.0"


def test_frontend_routes_are_not_intercepted_by_static_handler():
    app = create_app(
        {
            "TESTING": True,
            "SECRET_KEY": "test-key",
            "SQLALCHEMY_DATABASE_URI": "sqlite:///:memory:",
        }
    )
    with app.test_client() as client:
        assert client.get("/login").status_code in (200, 503)
        assert client.get("/api/v1/unknown").status_code == 404
        assert client.get("/assets/missing.js").status_code == 404
