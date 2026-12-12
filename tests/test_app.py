from backend.app import create_app


def test_health_endpoint():
    app = create_app(
        {
            "TESTING": True,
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
            "SQLALCHEMY_DATABASE_URI": "sqlite:///:memory:",
        }
    )
    with app.test_client() as client:
        response = client.get("/api/v1/info")
        assert response.status_code == 200
        assert response.get_json()["version"] == "0.1.0"
