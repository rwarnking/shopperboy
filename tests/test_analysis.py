from datetime import datetime
from uuid import uuid4

from backend.app import db
from backend.inventory import InventoryEvent
from backend.recipes import Meal
from tests.test_media import activity, create
from tests.test_recipes import add_stock, create_recipe, plan
from tests.test_shopping import expense, send, setup


pytest_plugins = ("tests.test_shopping",)


def purchase(client, account, category, **changes):
    transaction = expense(client, account, category, "2026-03-01")
    data = {"transaction_id": transaction["id"], "product_id": 1,
            "description": "Apple", "quantity": "500", "unit": "g",
            "unit_price": "1.50", "total": "4.00", **changes}
    response = send(client, "POST", "/api/v1/shopping/purchases", data)
    assert response.status_code == 201
    return response.get_json()["purchase"], data


def test_aggregation_filters_and_private_data(app):
    alice, bob = app.test_client(), app.test_client()
    user, account, category = setup(alice, "alice")
    _, other_account, other_category = setup(bob, "bobby")
    bought, _ = purchase(alice, account, category)
    purchase(bob, other_account, other_category, total="99.00")
    movie = create(alice, "movie", "Film")
    assert activity(alice, movie, started_at="2026-03-02T12:00",
                    duration_minutes=34, progress_minutes=None)[0].status_code == 201
    assert send(alice, "POST", f"/api/v1/media/{movie['id']}/ratings", {"value": 8}).status_code == 200
    movie_bob = create(bob, "movie", "Other")
    assert activity(bob, movie_bob, started_at="2026-03-02T12:00",
                    duration_minutes=90, progress_minutes=None)[0].status_code == 201
    url = "/api/v1/analysis/overview?start=2026-03-01&end=2026-03-31"
    response = alice.get(url)
    assert response.status_code == 200, response.get_json()
    result = response.get_json()
    assert result["finance_categories"][0]["amount"] == "10.00"
    assert result["grocery_months"] == [{"month": "2026-03", "amount": "4.00", "count": 1}]
    assert result["media_activity"] == [{"kind": "movie", "sessions": 1, "minutes": 34}]
    assert result["media_ratings"] == [{"rating": 8, "count": 1}]
    assert result["consumption"] == []
    assert alice.get(url + "&user_id=99999").status_code == 404
    assert alice.get("/api/v1/analysis/overview?start=invalid&end=2026-03-31").status_code == 400
    products = alice.get("/api/v1/analysis/products?start=2026-03-01&end=2026-03-31").get_json()
    assert products["products"][0]["total_spent"] == "4.00"
    assert products["products"][0]["current_rating"] is None
    assert send(alice, "POST", "/api/v1/ratings", {
        "kind": "product", "target_id": 1, "value": 7,
    }).status_code == 200
    filtered = alice.get("/api/v1/analysis/products?start=2026-03-01&end=2026-03-31"
                         f"&category_id={bought['category_id']}").get_json()
    assert filtered["products"][0]["current_rating"] == 7
    assert alice.get("/api/v1/analysis/products?start=2026-04-01&end=2026-04-30").get_json()[
        "products"] == []
    assert alice.get("/api/v1/analysis/products?start=2026-03-01&end=2026-03-31"
                     "&minimum_count=2").get_json()["products"] == []
    assert bob.get(f"/api/v1/analysis/overview?user_id={user['id']}").status_code == 404
    assert app.test_client().get("/api/v1/analysis/dashboard").status_code == 401


def test_recipe_cost_requires_trustworthy_purchase_provenance(app):
    client = app.test_client()
    _, account, category = setup(client, "alice")
    bought, data = purchase(client, account, category)
    stock = send(client, "POST", f"/api/v1/inventory/purchases/{bought['id']}", {
        "request_key": str(uuid4()),
    }).get_json()["entry"]
    recipe = create_recipe(client)
    meal = plan(client, recipe, "2026-03-01")
    result = send(client, "POST", f"/api/v1/recipes/meals/{meal['id']}/cook", {
        "request_key": str(uuid4()), "version": meal["version"],
        "selections": {str(recipe["ingredients"][0]["id"]): stock["id"]},
    })
    assert result.status_code == 200
    manual = add_stock(client, "500")
    second = plan(client, recipe, "2026-03-02")
    assert send(client, "POST", f"/api/v1/recipes/meals/{second['id']}/cook", {
        "request_key": str(uuid4()), "version": second["version"],
        "selections": {str(recipe["ingredients"][0]["id"]): manual["id"]},
    }).status_code == 200
    with app.app_context():
        db.session.get(Meal, meal["id"]).cooked_at = datetime(2026, 3, 5, 12)
        db.session.get(Meal, second["id"]).cooked_at = datetime(2026, 3, 6, 12)
        for event in db.session.execute(db.select(InventoryEvent)).scalars():
            event.created_at = datetime(2026, 3, 5, 12)
        db.session.commit()
    params = "?start=2026-03-01&end=2026-03-31"
    recipes = client.get("/api/v1/analysis/recipes" + params).get_json()["recipes"]
    assert len(recipes) == 1
    assert recipes[0]["cooked_count"] == 2
    assert recipes[0]["known_cost_count"] == 1
    assert recipes[0]["known_cost"] == "4.00"
    consumption = client.get("/api/v1/analysis/overview" + params).get_json()["consumption"]
    assert consumption == [{"unit": "g", "quantity": "1000"}]
    current = next(entry for entry in client.get("/api/v1/inventory/entries").get_json()["entries"]
                   if entry["id"] == stock["id"])
    added = send(client, "POST", f"/api/v1/inventory/entries/{stock['id']}/events", {
        "request_key": str(uuid4()), "version": current["version"],
        "kind": "addition", "quantity": "1", "unit": "g",
    })
    assert added.status_code == 200
    with app.app_context():
        event = db.session.execute(db.select(InventoryEvent).where(
            InventoryEvent.entry_id == stock["id"], InventoryEvent.kind == "addition"
        )).scalar_one()
        event.created_at = datetime(2026, 3, 4)
        db.session.commit()
    recipes = client.get("/api/v1/analysis/recipes" + params).get_json()["recipes"]
    assert recipes[0]["known_cost"] is None
    with app.app_context():
        event = db.session.execute(db.select(InventoryEvent).where(
            InventoryEvent.entry_id == stock["id"], InventoryEvent.kind == "addition"
        )).scalar_one()
        event.created_at = datetime(2026, 3, 7)
        db.session.commit()
    recipes = client.get("/api/v1/analysis/recipes" + params).get_json()["recipes"]
    assert recipes[0]["known_cost"] == "4.00"
    changed = send(client, "PATCH", f"/api/v1/shopping/purchases/{bought['id']}", {
        **data, "version": bought["version"], "total": "5.00",
    })
    assert changed.status_code == 200
    recipes = client.get("/api/v1/analysis/recipes" + params).get_json()["recipes"]
    assert recipes[0]["known_cost_count"] == 0
    assert recipes[0]["known_cost"] is None


def test_rated_recipe_without_cooking_and_media_local_day(app):
    client = app.test_client()
    user, _, _ = setup(client, "alice")
    recipe = create_recipe(client)
    assert send(client, "POST", f"/api/v1/recipes/{recipe['id']}/ratings",
                {"value": 7}).status_code == 200
    with app.app_context():
        from backend.identity import User

        db.session.get(User, user["id"]).timezone = "America/Los_Angeles"
        db.session.commit()
    movie = create(client, "movie", "Film")
    assert activity(client, movie, started_at="2026-03-01T23:30",
                    duration_minutes=25, progress_minutes=None)[0].status_code == 201
    params = "?start=2026-03-01&end=2026-03-01"
    result = client.get("/api/v1/analysis/recipes" + params).get_json()["recipes"]
    assert result == [{"id": recipe["id"], "name": recipe["name"], "cooked_count": 0,
                       "known_cost_count": 0, "known_cost": None, "current_rating": 7}]
    overview = client.get("/api/v1/analysis/overview" + params).get_json()
    assert overview["media_activity"] == [{"kind": "movie", "sessions": 1, "minutes": 25}]
    assert client.get("/api/v1/analysis/overview?start=2026-03-02&end=2026-03-02").get_json()[
        "media_activity"] == []


def test_consumption_keeps_incompatible_units_separate(app):
    client = app.test_client()
    setup(client, "alice")
    for unit in ("kg", "l", "count", "package"):
        entry = add_stock(client, "1", unit)
        response = send(client, "POST", f"/api/v1/inventory/entries/{entry['id']}/events", {
            "request_key": str(uuid4()), "version": entry["version"],
            "kind": "consumption", "quantity": "1", "unit": unit,
        })
        assert response.status_code == 200
    with app.app_context():
        for event in db.session.execute(db.select(InventoryEvent).where(
            InventoryEvent.kind == "consumption"
        )).scalars():
            event.created_at = datetime(2026, 3, 5, 12)
        db.session.commit()
    result = client.get("/api/v1/analysis/overview?start=2026-03-01&end=2026-03-31").get_json()
    assert result["consumption"] == [
        {"unit": "count", "quantity": "1"}, {"unit": "g", "quantity": "1000"},
        {"unit": "ml", "quantity": "1000"}, {"unit": "package", "quantity": "1"},
    ]
