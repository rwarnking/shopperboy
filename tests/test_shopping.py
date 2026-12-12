from datetime import datetime

import pytest

from backend.app import create_app, db
from backend.catalog import Product
from backend.identity import User


@pytest.fixture
def app(tmp_path):
    app = create_app({
        "TESTING": True, "SECRET_KEY": "test-key",
        "SQLALCHEMY_DATABASE_URI": f"sqlite:///{tmp_path / 'shopping.db'}",
    })
    result = app.test_cli_runner().invoke(args=["db", "upgrade"])
    assert result.exit_code == 0, result.output
    with app.app_context():
        db.session.add(Product(name="Example apple", item_id=1))
        db.session.commit()
    return app


def send(client, method, path, data):
    token = client.get("/api/v1/auth/csrf").get_json()["csrf_token"]
    return client.open(path, method=method, json=data, headers={"X-CSRF-Token": token})


def setup(client, name):
    response = send(client, "POST", "/api/v1/auth/register", {
        "username": name, "password": "a sufficiently long password",
        "household_name": name, "timezone": "UTC",
    })
    assert response.status_code == 201
    user = response.get_json()["user"]
    account = send(client, "POST", "/api/v1/money/accounts", {
        "name": "Bank", "kind": "bank", "opening_amount": "100",
        "opening_date": "2026-01-01",
    }).get_json()["account"]
    category = send(client, "POST", "/api/v1/money/categories",
                    {"name": "Food"}).get_json()["category"]
    return user, account, category


def expense(client, account, category, day, clock=None):
    response = send(client, "POST", "/api/v1/money/transactions", {
        "kind": "expense", "account_id": account["id"], "category_id": category["id"],
        "amount": "10", "date": day, "time": clock, "description": "Groceries",
        "source": "Manual",
    })
    assert response.status_code == 201
    return response.get_json()["transaction"]


def test_list_quantities_completion_and_linked_purchase(app):
    client = app.test_client()
    _, account, category = setup(client, "alice")
    shopping_list = send(client, "POST", "/api/v1/shopping/lists",
                         {"name": "Weekly"}).get_json()["list"]
    path = f"/api/v1/shopping/lists/{shopping_list['id']}/items"
    item = {"item_id": 1, "product_id": None, "unit": "count",
            "quantity": "0.5", "note": "Fresh"}
    assert send(client, "POST", path, item).status_code == 400
    assert send(client, "POST", path, {**item, "unit": "package"}).status_code == 400
    created = send(client, "POST", path, {**item, "unit": "g", "quantity": "100.25"})
    assert created.status_code == 201
    entry = created.get_json()["item"]
    completed = send(client, "PATCH", f"/api/v1/shopping/items/{entry['id']}",
                     {**entry, "completed": True}).get_json()["item"]
    assert completed["completed_at"]
    assert len(client.get(path).get_json()["items"]) == 1
    assert client.get("/api/v1/money/transactions").get_json()["transactions"] == []
    reopened = send(client, "PATCH", f"/api/v1/shopping/items/{entry['id']}",
                    {**completed, "completed": False})
    assert reopened.get_json()["item"]["completed_at"] is None

    transaction = expense(client, account, category, "2026-01-02")
    data = {"transaction_id": transaction["id"], "product_id": 1,
            "shopping_item_id": entry["id"], "description": "Apple",
            "quantity": "50", "unit": "g", "unit_price": "1.20",
            "total": "3.00", "adjustment": "-0.20"}
    assert send(client, "POST", "/api/v1/shopping/purchases", data).status_code == 400
    result = send(client, "POST", "/api/v1/shopping/purchases",
                  {**data, "quantity": "100.25"})
    assert result.status_code == 201
    assert result.get_json()["purchase"]["total"] == "3.00"
    assert send(client, "POST", "/api/v1/shopping/purchases",
                {**data, "quantity": "100.25"}).status_code == 409
    assert send(client, "PATCH", f"/api/v1/money/transactions/{transaction['id']}",
                {**transaction, "kind": "income"}).status_code == 409
    latest = reopened.get_json()["item"]
    archived = send(client, "PATCH", f"/api/v1/shopping/items/{entry['id']}",
                    {**latest, "completed": False, "archived": True})
    assert archived.status_code == 200
    assert client.get(path).get_json()["items"] == []
    assert len(client.get(path + "?include_archived=1").get_json()["items"]) == 1
    assert client.get("/api/v1/shopping/purchases").get_json()["purchases"][0][
        "shopping_item_id"] == entry["id"]
    assert send(client, "PATCH", f"/api/v1/shopping/lists/{shopping_list['id']}",
                {**shopping_list, "archived": True}).status_code == 200
    assert client.get("/api/v1/shopping/lists").get_json()["lists"] == []
    assert len(client.get("/api/v1/shopping/lists?include_archived=1").get_json()["lists"]) == 1


def test_price_privacy_corrections_and_units(app):
    alice, bob = app.test_client(), app.test_client()
    _, a, cat_a = setup(alice, "alice")
    _, b, cat_b = setup(bob, "bobby")
    trans_a, trans_b = expense(alice, a, cat_a, "2026-01-02"), expense(bob, b, cat_b, "2026-01-03")
    data = {"transaction_id": trans_a["id"], "product_id": 1, "shopping_item_id": None,
            "description": "Apple", "quantity": "2", "unit": "count",
            "unit_price": "1.00", "total": "1.80", "adjustment": "-0.20"}
    purchase = send(alice, "POST", "/api/v1/shopping/purchases", data).get_json()["purchase"]
    assert send(alice, "POST", "/api/v1/shopping/purchases",
                {**data, "unit": "kg", "quantity": "0.5", "unit_price": "5"}).status_code == 201
    assert send(bob, "POST", "/api/v1/shopping/purchases",
                {**data, "transaction_id": trans_b["id"], "unit_price": "99"}).status_code == 201
    prices = alice.get("/api/v1/shopping/products/1/prices").get_json()
    assert [(group["unit"], group["average"]) for group in prices["summaries"]] == [
        ("count", "1.00"), ("kg", "5.00")
    ]
    assert len(prices["purchases"]) == 2
    assert send(bob, "PATCH", f"/api/v1/shopping/purchases/{purchase['id']}",
                {**data, "version": purchase["version"]}).status_code == 404
    changed = send(alice, "PATCH", f"/api/v1/shopping/purchases/{purchase['id']}",
                   {**data, "total": "2.00", "version": purchase["version"]})
    assert changed.status_code == 200
    history = alice.get(f"/api/v1/shopping/purchases/{purchase['id']}/revisions").get_json()
    assert history["revisions"][0]["previous"]["total"] == "1.80"
    with app.app_context():
        db.session.get(Product, 1).active = False
        db.session.commit()
    assert send(alice, "PATCH", f"/api/v1/shopping/purchases/{purchase['id']}", {
        **data, "total": "2.50", "version": changed.get_json()["purchase"]["version"],
    }).status_code == 200
    with app.app_context():
        db.session.get(User, 1).role = "read-only"
        db.session.commit()
    assert send(alice, "POST", "/api/v1/shopping/lists", {"name": "Forbidden"}).status_code == 403


def test_purchase_time_ratings_and_unknown_date_only(app, monkeypatch):
    alice = app.test_client()
    user, account, category = setup(alice, "alice")
    monkeypatch.setattr("backend.catalog.now", lambda: datetime(2026, 1, 2, 10))
    rating = {"kind": "product", "target_id": 1, "value": 4}
    assert send(alice, "POST", "/api/v1/ratings", rating).status_code == 200
    monkeypatch.setattr("backend.catalog.now", lambda: datetime(2026, 1, 2, 10, 30))
    assert send(alice, "POST", "/api/v1/ratings", {**rating, "value": 8}).status_code == 200
    first = expense(alice, account, category, "2026-01-02", "10:15")
    unknown = expense(alice, account, category, "2026-01-02")
    later = expense(alice, account, category, "2026-01-03")
    base = {"product_id": 1, "shopping_item_id": None, "description": "Apple",
            "quantity": "1", "unit": "count", "unit_price": "2.00", "total": "2.00"}
    for transaction in (first, unknown, later):
        assert send(alice, "POST", "/api/v1/shopping/purchases",
                    {**base, "transaction_id": transaction["id"]}).status_code == 201
    result = alice.get("/api/v1/shopping/price-rating?minimum_count=3").get_json()
    assert [(row["date"], row["rating"]) for row in result["observations"]] == [
        ("2026-01-03", 8), ("2026-01-02", 4)
    ]
    assert alice.get("/api/v1/shopping/price-rating?minimum_count=4").get_json()["observations"] == []
    other = app.test_client()
    setup(other, "bobby")
    assert other.get(f"/api/v1/shopping/price-rating?user_id={user['id']}").status_code == 404


def test_merge_preserves_lists_purchases_and_price_history(app):
    alice, bob = app.test_client(), app.test_client()
    _, account, category = setup(alice, "alice")
    setup(bob, "bobby")
    shopping_list = send(alice, "POST", "/api/v1/shopping/lists",
                         {"name": "Weekly"}).get_json()["list"]
    transaction = expense(alice, account, category, "2026-01-02")
    purchase = send(alice, "POST", "/api/v1/shopping/purchases", {
        "transaction_id": transaction["id"], "product_id": 1, "description": "Apple",
        "quantity": "1", "unit": "count", "unit_price": "1", "total": "1",
    })
    assert purchase.status_code == 201
    invitation = send(alice, "POST", "/api/v1/household/invitations",
                      {"username": "bobby"}).get_json()["invitation"]
    accepted = send(bob, "POST", f"/api/v1/household/invitations/{invitation['id']}/accept",
                    {"household_name_from": "source"})
    assert accepted.status_code == 200
    assert bob.get("/api/v1/shopping/lists").get_json()["lists"][0]["id"] == shopping_list["id"]
    assert bob.get("/api/v1/shopping/products/1/prices").get_json()["total_spent"] == "1.00"
    assert bob.get("/api/v1/shopping/purchases").get_json()["purchases"][0][
        "id"] == purchase.get_json()["purchase"]["id"]
