import pytest

from backend.app import create_app, db
from backend.identity import Household, MainAdmin, User


@pytest.fixture
def app(tmp_path):
    app = create_app({
        "TESTING": True,
        "SECRET_KEY": "test-key",
        "SQLALCHEMY_DATABASE_URI": f"sqlite:///{tmp_path / 'test.db'}",
    })
    with app.app_context():
        db.create_all()
    return app


def send(client, method, path, data=None):
    token = client.get("/api/v1/auth/csrf").get_json()["csrf_token"]
    return client.open(path, method=method, json=data, headers={"X-CSRF-Token": token})


def register(client, name):
    response = send(client, "POST", "/api/v1/auth/register", {
        "username": name,
        "password": "a sufficiently long password",
        "household_name": f"{name} household",
        "timezone": "Europe/Berlin",
    })
    assert response.status_code == 201
    return response.get_json()["user"]


def test_authentication_csrf_logout_and_timezones(app):
    client = app.test_client()
    assert client.get("/api/v1/household").status_code == 401
    assert client.post("/api/v1/auth/register", json={}).status_code == 403
    oversized = send(client, "POST", "/api/v1/auth/register", {"password": "x" * 70000})
    assert oversized.status_code == 413
    assert oversized.get_json()["error"]["message"]
    user = register(client, "alice")
    other = app.test_client()
    other_token = other.get("/api/v1/auth/csrf").get_json()["csrf_token"]
    assert client.patch(
        "/api/v1/account", json={"timezone": "UTC"},
        headers={"X-CSRF-Token": other_token},
    ).status_code == 403
    assert client.get("/api/v1/auth/me").get_json()["user"]["id"] == user["id"]
    assert send(client, "PATCH", "/api/v1/account", {"timezone": "Invalid/Zone"}).status_code == 400
    assert send(client, "PATCH", "/api/v1/account", {"timezone": "UTC"}).status_code == 200
    old_cookie = client.get_cookie("session")
    assert send(client, "POST", "/api/v1/auth/logout").status_code == 200
    client.set_cookie("session", old_cookie.value)
    assert client.get("/api/v1/auth/me").status_code == 401
    assert send(client, "POST", "/api/v1/auth/login", {
        "username": "alice", "password": "incorrect",
    }).status_code == 401
    assert send(client, "POST", "/api/v1/auth/login", {
        "username": "alice", "password": "a sufficiently long password",
    }).status_code == 200
    with app.app_context():
        stored = db.session.get(User, user["id"])
        assert stored.password_hash.startswith("$argon2")
        assert stored.timezone == "UTC"


def test_household_merge_isolation_and_roles(app):
    alice = app.test_client()
    bob = app.test_client()
    outsider = app.test_client()
    alice_user = register(alice, "alice")
    bob_user = register(bob, "bobby")
    outsider_user = register(outsider, "other")
    assert send(alice, "PATCH", f"/api/v1/household/members/{outsider_user['id']}",
                {"role": "read-only"}).status_code == 404
    assert send(alice, "POST", "/api/v1/household/invitations",
                {"username": "other"}).status_code == 201
    invite = send(alice, "POST", "/api/v1/household/invitations", {"username": "bobby"})
    assert invite.status_code == 201
    invite_id = invite.get_json()["invitation"]["id"]
    assert send(outsider, "POST", f"/api/v1/household/invitations/{invite_id}/accept",
                {"household_name_from": "source"}).status_code == 404
    assert send(bob, "POST", f"/api/v1/household/invitations/{invite_id}/accept",
                {}).status_code == 400
    assert send(bob, "POST", f"/api/v1/household/invitations/{invite_id}/accept",
                {"household_name_from": "source"}).status_code == 200
    assert send(bob, "POST", f"/api/v1/household/invitations/{invite_id}/accept",
                {"household_name_from": "source"}).status_code == 409
    members = bob.get("/api/v1/household").get_json()
    assert members["household"]["name"] == "alice household"
    assert {m["id"] for m in members["members"]} == {alice_user["id"], bob_user["id"]}
    assert len(outsider.get("/api/v1/household").get_json()["members"]) == 1
    pending = outsider.get("/api/v1/household/invitations").get_json()["invitations"]
    assert len(pending) == 1
    assert pending[0]["source"]["id"] == bob_user["household"]["id"]
    assert send(bob, "PATCH", f"/api/v1/household/members/{alice_user['id']}",
                {"role": "read-only"}).status_code == 200
    assert send(alice, "POST", "/api/v1/household/invitations",
                {"username": "other"}).status_code == 403
    assert send(alice, "PATCH", f"/api/v1/household/members/{alice_user['id']}",
                {"role": "read-and-write"}).status_code == 403
    assert send(alice, "PATCH", "/api/v1/account", {"timezone": "UTC"}).status_code == 200
    with app.app_context():
        assert db.session.get(Household, alice_user["household"]["id"]).merged_into_id == bob_user["household"]["id"]


def test_oversized_numbers_are_rejected_cleanly_and_headers_are_set(app):
    client = app.test_client()
    register(client, "alice")
    huge = 10**30
    assert client.get(f"/api/v1/media/{huge}").status_code == 404
    for path in (
        f"/api/v1/analysis/overview?user_id={huge}",
        f"/api/v1/catalog/items?category_id={huge}",
        f"/api/v1/catalog/items?page={huge}",
        f"/api/v1/media?parent_id={huge}",
    ):
        response = client.get(path)
        assert response.status_code == 400, path
        assert response.get_json()["error"]["message"]
    assert send(client, "PATCH", f"/api/v1/household/members/{huge}",
                {"role": "read-only"}).status_code == 404
    response = client.get("/api/v1/household")
    assert response.headers["X-Content-Type-Options"] == "nosniff"
    assert response.headers["X-Frame-Options"] == "DENY"
    assert "frame-ancestors 'none'" in response.headers["Content-Security-Policy"]
    assert response.headers["Cache-Control"] == "no-store"


def test_bootstrap_and_admin_permissions(app):
    alice, bob, other = app.test_client(), app.test_client(), app.test_client()
    alice_user = register(alice, "alice")
    bob_user = register(bob, "bobby")
    other_user = register(other, "other")
    runner = app.test_cli_runner()
    assert runner.invoke(args=["bootstrap-main-admin", "alice"]).exit_code == 0
    assert runner.invoke(args=["bootstrap-main-admin", "bobby"]).exit_code != 0
    assert send(alice, "PATCH", f"/api/v1/admin/users/{bob_user['id']}",
                {"is_admin": True}).status_code == 200
    assert send(bob, "PATCH", f"/api/v1/admin/users/{other_user['id']}",
                {"is_admin": True}).status_code == 403
    assert send(bob, "PATCH", f"/api/v1/household/members/{other_user['id']}",
                {"role": "read-only"}).status_code == 404
    assert send(alice, "PATCH", f"/api/v1/admin/users/{alice_user['id']}",
                {"is_admin": False}).status_code == 400
    assert len(bob.get("/api/v1/household").get_json()["members"]) == 1
    with app.app_context():
        assert db.session.get(MainAdmin, 1).user_id == alice_user["id"]


def test_upgrade_preserves_existing_database(tmp_path):
    app = create_app({
        "TESTING": True,
        "SECRET_KEY": "test-key",
        "SQLALCHEMY_DATABASE_URI": f"sqlite:///{tmp_path / 'upgrade.db'}",
    })
    runner = app.test_cli_runner()
    result = runner.invoke(args=["db", "upgrade", "20261212_0001"])
    assert result.exit_code == 0, result.output
    with app.app_context():
        db.session.execute(db.text("INSERT INTO settings (key, value) VALUES ('old', 'data')"))
        db.session.commit()
    result = runner.invoke(args=["db", "upgrade"])
    assert result.exit_code == 0, result.output
    with app.app_context():
        assert db.session.execute(db.text("SELECT value FROM settings WHERE key='old'")).scalar_one() == "data"
        assert db.session.execute(db.text("SELECT version_num FROM alembic_version")).scalar_one() == "20261212_0010"
