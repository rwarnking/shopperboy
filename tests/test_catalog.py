from datetime import datetime, timedelta

import pytest

from backend.app import create_app, db
from backend.catalog import GroceryItem, RatingEntry, RatingObservation
from backend.identity import User


@pytest.fixture
def app(tmp_path):
    app = create_app({
        "TESTING": True,
        "SECRET_KEY": "test-key",
        "SQLALCHEMY_DATABASE_URI": f"sqlite:///{tmp_path / 'catalog.db'}",
    })
    result = app.test_cli_runner().invoke(args=["db", "upgrade"])
    assert result.exit_code == 0, result.output
    return app


def send(client, method, path, data=None):
    token = client.get("/api/v1/auth/csrf").get_json()["csrf_token"]
    return client.open(path, method=method, json=data, headers={"X-CSRF-Token": token})


def register(client, name):
    response = send(client, "POST", "/api/v1/auth/register", {
        "username": name, "password": "a sufficiently long password",
        "household_name": f"{name} household", "timezone": "Europe/Berlin",
    })
    assert response.status_code == 201
    return response.get_json()["user"]


def propose(client, operation="create", name="New fruit", target_id=None):
    data = {"kind": "item", "operation": operation, "data": {"name": name, "category_id": 1}}
    if target_id is not None:
        data["target_id"] = target_id
    return send(client, "POST", "/api/v1/catalog/proposals", data)


def test_seed_and_migration_round_trip(app):
    client = app.test_client()
    assert client.get("/api/v1/catalog/items").status_code == 401
    register(client, "alice")
    categories = client.get("/api/v1/catalog/categories").get_json()["categories"]
    items = client.get("/api/v1/catalog/items").get_json()["items"]
    assert len(categories) == 8
    assert len(items) == 44
    assert {"Apple", "Cola", "Canned tomatoes"} <= {item["name"] for item in items}
    runner = app.test_cli_runner()
    check = runner.invoke(args=["db", "check"])
    assert check.exit_code == 0, check.output
    result = runner.invoke(args=["db", "downgrade", "20261212_0002"])
    assert result.exit_code == 0, result.output
    result = runner.invoke(args=["db", "upgrade"])
    assert result.exit_code == 0, result.output
    with app.app_context():
        assert db.session.query(User).count() == 1
        assert db.session.query(GroceryItem).count() == 44


def test_proposals_review_conflict_and_permissions(app):
    admin, user = app.test_client(), app.test_client()
    register(admin, "admin")
    user_data = register(user, "alice")
    assert app.test_cli_runner().invoke(args=["bootstrap-main-admin", "admin"]).exit_code == 0
    assert user.post("/api/v1/catalog/proposals", json={}).status_code == 403
    assert send(user, "POST", "/api/v1/catalog/categories", {"name": "New"}).status_code == 403
    created = propose(user).get_json()["proposal"]
    assert not user.get("/api/v1/catalog/items?q=New%20fruit").get_json()["items"]
    assert admin.get("/api/v1/catalog/proposals").get_json()["proposals"] == []
    assert user.get("/api/v1/catalog/proposals?scope=all").status_code == 403
    assert send(user, "POST", f"/api/v1/catalog/proposals/{created['id']}/review",
                {"decision": "accept"}).status_code == 403
    result = send(admin, "POST", f"/api/v1/catalog/proposals/{created['id']}/review",
                  {"decision": "accept"})
    assert result.status_code == 200
    assert result.get_json()["proposal"]["status"] == "accepted"
    assert send(admin, "POST", f"/api/v1/catalog/proposals/{created['id']}/review",
                {"decision": "accept"}).status_code == 409
    target = result.get_json()["proposal"]["resolved_id"]
    first = propose(user, "update", "First", target).get_json()["proposal"]
    second = propose(user, "update", "Second", target).get_json()["proposal"]
    assert send(admin, "POST", f"/api/v1/catalog/proposals/{first['id']}/review",
                {"decision": "accept"}).status_code == 200
    assert send(admin, "POST", f"/api/v1/catalog/proposals/{second['id']}/review",
                {"decision": "accept"}).status_code == 409
    assert send(admin, "POST", f"/api/v1/catalog/proposals/{second['id']}/review",
                {"decision": "resolve", "resolved_id": target}).status_code == 200
    assert user.get(f"/api/v1/catalog/items/{target}").get_json()["item"]["name"] == "First"
    rejected = propose(user, name="Rejected").get_json()["proposal"]
    assert send(admin, "POST", f"/api/v1/catalog/proposals/{rejected['id']}/review",
                {"decision": "reject"}).status_code == 200
    assert not user.get("/api/v1/catalog/items?q=Rejected").get_json()["items"]
    with app.app_context():
        db.session.get(User, user_data["id"]).role = "read-only"
        db.session.commit()
    assert propose(user, name="Read-only proposal").status_code == 201
    assert send(user, "POST", "/api/v1/ratings",
                {"kind": "item", "target_id": target, "value": 5}).status_code == 403


def test_category_management_and_product(app):
    admin = app.test_client()
    register(admin, "admin")
    assert app.test_cli_runner().invoke(args=["bootstrap-main-admin", "admin"]).exit_code == 0
    new = send(admin, "POST", "/api/v1/catalog/categories", {"name": "New category"})
    category_id = new.get_json()["category"]["id"]
    assert send(admin, "PATCH", f"/api/v1/catalog/categories/{category_id}",
                {"name": "Renamed"}).status_code == 200
    assert send(admin, "POST", f"/api/v1/catalog/categories/{category_id}/retire").status_code == 200
    assert send(admin, "POST", f"/api/v1/catalog/categories/{category_id}/merge",
                {"target_id": 1}).status_code == 200
    product = send(admin, "POST", "/api/v1/catalog/proposals", {
        "kind": "product", "operation": "create",
        "data": {"name": "Example apple", "item_id": 1, "brand": "Example"},
    }).get_json()["proposal"]
    assert not admin.get("/api/v1/catalog/products").get_json()["products"]
    accepted = send(admin, "POST", f"/api/v1/catalog/proposals/{product['id']}/review",
                    {"decision": "accept"})
    assert accepted.status_code == 200
    products = admin.get("/api/v1/catalog/products?item_id=1").get_json()["products"]
    assert products[0]["brand"] == "Example"
    assert send(admin, "POST", "/api/v1/ratings",
                {"kind": "product", "target_id": products[0]["id"], "value": 10}).status_code == 200


def test_rating_window_privacy_and_merge(app, monkeypatch):
    alice, bob, outsider = app.test_client(), app.test_client(), app.test_client()
    alice_user = register(alice, "alice")
    bob_user = register(bob, "bobby")
    register(outsider, "other")
    data = {"kind": "item", "target_id": 1, "value": 0}
    for bad in (-1, 11, 1.5, True, "5"):
        assert send(alice, "POST", "/api/v1/ratings", {**data, "value": bad}).status_code == 400
    base = datetime(2026, 1, 1, 12)
    monkeypatch.setattr("backend.catalog.now", lambda: base)
    assert send(alice, "POST", "/api/v1/ratings", data).status_code == 200
    monkeypatch.setattr("backend.catalog.now", lambda: base + timedelta(minutes=59))
    assert send(alice, "POST", "/api/v1/ratings", {**data, "value": 10}).status_code == 200
    monkeypatch.setattr("backend.catalog.now", lambda: base + timedelta(minutes=118))
    assert send(alice, "POST", "/api/v1/ratings", {**data, "value": 9}).status_code == 200
    assert send(alice, "PATCH", "/api/v1/account", {"timezone": "UTC"}).status_code == 200
    monkeypatch.setattr("backend.catalog.now", lambda: base + timedelta(minutes=178))
    assert send(alice, "POST", "/api/v1/ratings", {**data, "value": 8}).status_code == 200
    assert send(bob, "POST", "/api/v1/ratings", {**data, "value": 3}).status_code == 200
    url = f"/api/v1/ratings?kind=item&target_id=1&user_id={alice_user['id']}"
    assert bob.get(url).status_code == 404
    invitation = send(alice, "POST", "/api/v1/household/invitations",
                      {"username": "bobby"}).get_json()["invitation"]
    assert send(bob, "POST", f"/api/v1/household/invitations/{invitation['id']}/accept",
                {"household_name_from": "source"}).status_code == 200
    history = bob.get(url).get_json()["history"]
    assert [entry["value"] for entry in history] == [8, 9]
    assert history[0]["created_timezone"] == "UTC"
    assert history[1]["created_timezone"] == "Europe/Berlin"
    assert alice.get(f"/api/v1/ratings?kind=item&target_id=1&user_id={bob_user['id']}").get_json()["history"][0]["value"] == 3
    assert outsider.get(url).status_code == 404
    with app.app_context():
        assert db.session.query(RatingEntry).count() == 3
        assert [o.value for o in db.session.query(RatingObservation).filter_by(
            rating_id=1).order_by(RatingObservation.id)] == [0, 10, 9, 8]
