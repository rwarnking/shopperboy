from datetime import datetime
from uuid import uuid4

from tests.test_shopping import send, setup

pytest_plugins = ("tests.test_shopping",)


def create_recipe(client, **changes):
    data = {"name": "Apple bowl", "description": "A bowl", "instructions": "Mix",
            "servings": 2, "preparation_minutes": 5,
            "ingredients": [{"item_id": 1, "quantity": "500", "unit": "g"}]}
    response = send(client, "POST", "/api/v1/recipes", {**data, **changes})
    assert response.status_code == 201, response.get_json()
    return response.get_json()["recipe"]


def add_stock(client, quantity, unit="g"):
    response = send(client, "POST", "/api/v1/inventory/entries", {
        "request_key": str(uuid4()), "item_id": 1, "quantity": quantity, "unit": unit,
        "acquisition_date": "2026-01-01",
    })
    assert response.status_code == 201
    return response.get_json()["entry"]


def plan(client, recipe, day, people=2):
    response = send(client, "POST", "/api/v1/recipes/meals", {
        "recipe_id": recipe["id"], "date": day, "people": people,
    })
    assert response.status_code == 201, response.get_json()
    return response.get_json()["meal"]


def test_suggestions_planning_and_atomic_cooking(app):
    client = app.test_client()
    setup(client, "alice")
    recipe = create_recipe(client)
    stock = add_stock(client, "250")
    meal = plan(client, recipe, "2026-03-01")
    second = plan(client, recipe, "2026-03-02")
    requirements = client.get("/api/v1/recipes/planning").get_json()["requirements"]
    assert [(row["available"], row["missing"]) for row in requirements] == [
        ("250", "250"), ("0", "500")]
    assert client.get("/api/v1/inventory/entries").get_json()["entries"][0]["quantity"] == "250"
    shopping_list = send(client, "POST", "/api/v1/shopping/lists",
                         {"name": "Weekly"}).get_json()["list"]
    preview = send(client, "POST", "/api/v1/recipes/suggestions/preview",
                   {"scope": "planned"}).get_json()["suggestions"]
    assert [row["quantity"] for row in preview] == ["250", "500"]
    commit = {"scope": "planned", "list_id": shopping_list["id"],
              "expected": preview, "selected": [preview[0]["key"]],
              "request_key": str(uuid4())}
    path = "/api/v1/recipes/suggestions/commit"
    added = send(client, "POST", path, commit)
    assert added.status_code == 201
    assert send(client, "POST", path, commit).get_json() == added.get_json()
    assert len(client.get(f"/api/v1/shopping/lists/{shopping_list['id']}/items").get_json()[
        "items"]) == 1
    cook = {"request_key": str(uuid4()), "version": meal["version"],
            "selections": {str(recipe["ingredients"][0]["id"]): stock["id"]}}
    cooking_path = f"/api/v1/recipes/meals/{meal['id']}/cook"
    assert send(client, "POST", cooking_path, cook).status_code == 400
    assert client.get("/api/v1/inventory/entries").get_json()["entries"][0]["quantity"] == "250"
    assert send(client, "POST", f"/api/v1/inventory/entries/{stock['id']}/events", {
        "request_key": str(uuid4()), "version": stock["version"], "kind": "addition",
        "quantity": "250", "unit": "g",
    }).status_code == 200
    cooked = send(client, "POST", cooking_path, cook)
    assert cooked.status_code == 200
    assert send(client, "POST", cooking_path, cook).get_json() == cooked.get_json()
    assert client.get("/api/v1/inventory/entries").get_json()["entries"][0]["quantity"] == "0"
    assert send(client, "POST", cooking_path, {**cook, "request_key": str(uuid4())}).status_code == 409
    assert client.get("/api/v1/recipes/meals").get_json()["meals"][1]["id"] == second["id"]


def test_scaled_quantities_privacy_and_corrections(app):
    alice, bob = app.test_client(), app.test_client()
    setup(alice, "alice")
    setup(bob, "bobby")
    recipe = create_recipe(alice, ingredients=[{"item_id": 1, "quantity": "1", "unit": "count"}])
    assert send(alice, "POST", "/api/v1/recipes/meals", {
        "recipe_id": recipe["id"], "date": "2026-03-01", "people": 1,
    }).status_code == 400
    assert send(bob, "POST", "/api/v1/recipes/meals", {
        "recipe_id": recipe["id"], "date": "2026-03-01", "people": 2,
    }).status_code == 404
    stock = add_stock(alice, "1", "count")
    meal = plan(alice, recipe, "2026-03-01")
    assert send(alice, "POST", "/api/v1/recipes/meals", {
        "recipe_id": recipe["id"], "date": "2026-03-01", "people": 2,
    }).status_code == 409
    cooked = send(alice, "POST", f"/api/v1/recipes/meals/{meal['id']}/cook", {
        "request_key": str(uuid4()), "version": meal["version"],
        "selections": {str(recipe["ingredients"][0]["id"]): stock["id"]},
    }).get_json()["meal"]
    replacement = create_recipe(alice, name="Corrected recipe")
    corrected = send(alice, "PATCH", f"/api/v1/recipes/meals/{meal['id']}", {
        "version": cooked["version"], "recipe_id": replacement["id"],
        "date": "2026-03-02", "people": 3,
    })
    assert corrected.status_code == 200
    assert corrected.get_json()["meal"]["recipe_id"] == replacement["id"]
    assert corrected.get_json()["meal"]["snapshot"]["recipe"]["id"] == recipe["id"]
    assert len(alice.get(f"/api/v1/recipes/meals/{meal['id']}/revisions").get_json()["revisions"]) == 1
    assert alice.get("/api/v1/inventory/entries").get_json()["entries"][0]["quantity"] == "0"
    assert send(alice, "POST", f"/api/v1/recipes/{recipe['id']}/ratings",
                {"value": 8, "comment": "Nice"}).status_code == 200
    assert bob.get(f"/api/v1/recipes/{recipe['id']}/ratings").status_code == 404


def test_merge_conflicting_meals_preserves_archived_history(app):
    alice, bob = app.test_client(), app.test_client()
    setup(alice, "alice")
    setup(bob, "bobby")
    recipe_a, recipe_b = create_recipe(alice), create_recipe(bob)
    first = plan(alice, recipe_a, "2026-03-01")
    second = plan(bob, recipe_b, "2026-03-01")
    stock = add_stock(bob, "500")
    cooked = send(bob, "POST", f"/api/v1/recipes/meals/{second['id']}/cook", {
        "request_key": str(uuid4()), "version": second["version"],
        "selections": {str(recipe_b["ingredients"][0]["id"]): stock["id"]},
    })
    assert cooked.status_code == 200
    invitation = send(alice, "POST", "/api/v1/household/invitations",
                      {"username": "bobby"}).get_json()["invitation"]
    assert invitation["meal_conflicts"] == []
    conflict = bob.get("/api/v1/household/invitations").get_json()["invitations"][0][
        "meal_conflicts"][0]
    assert conflict["date"] == "2026-03-01"
    assert conflict["source_recipe"] == "Apple bowl" and conflict["target_cooked"]
    path = f"/api/v1/household/invitations/{invitation['id']}/accept"
    assert send(bob, "POST", path, {"household_name_from": "source"}).status_code == 409
    assert send(alice, "PATCH", f"/api/v1/recipes/meals/{first['id']}", {
        "version": first["version"], "recipe_id": recipe_a["id"],
        "date": "2026-03-01", "people": 4,
    }).status_code == 200
    assert send(bob, "POST", path, {"household_name_from": "source",
                                   "meal_choices": {"2026-03-01": "source"},
                                   "expected_meal_conflicts": [conflict]}).status_code == 409
    conflict = bob.get("/api/v1/household/invitations").get_json()["invitations"][0][
        "meal_conflicts"][0]
    assert send(bob, "POST", path, {"household_name_from": "source",
                                   "expected_meal_conflicts": [conflict]}).status_code == 400
    assert send(bob, "POST", path, {"household_name_from": "source",
                                   "meal_choices": {"2026-03-01": "source"},
                                   "expected_meal_conflicts": [conflict]}).status_code == 200
    active = bob.get("/api/v1/recipes/meals").get_json()["meals"]
    assert [meal["id"] for meal in active] == [first["id"]]
    all_meals = bob.get("/api/v1/recipes/meals?include_archived=1").get_json()["meals"]
    assert {meal["id"] for meal in all_meals} == {first["id"], second["id"]}
    archived = next(meal for meal in all_meals if meal["id"] == second["id"])
    assert archived["archived"] and archived["cooked_at"] and archived["snapshot"]["consumption"]
    assert bob.get("/api/v1/inventory/entries").get_json()["entries"][0]["quantity"] == "0"


def test_cooking_multiple_ingredients_is_atomic_and_ambiguous(app):
    client = app.test_client()
    setup(client, "alice")
    recipe = create_recipe(client, ingredients=[
        {"item_id": 1, "quantity": "200", "unit": "g"},
        {"item_id": 1, "quantity": "200", "unit": "g"},
    ])
    first, second = add_stock(client, "300"), add_stock(client, "100")
    meal = plan(client, recipe, "2026-03-01")
    ingredients = recipe["ingredients"]
    path = f"/api/v1/recipes/meals/{meal['id']}/cook"
    data = {"request_key": str(uuid4()), "version": meal["version"],
            "selections": {str(ingredients[0]["id"]): first["id"],
                           str(ingredients[1]["id"]): second["id"]}}
    preview = client.get(f"/api/v1/recipes/meals/{meal['id']}/preview").get_json()
    assert len(preview["requirements"][0]["candidates"]) == 2
    assert send(client, "POST", path, {**data, "selections": {}}).status_code == 400
    assert send(client, "POST", path, data).status_code == 400
    stock = client.get("/api/v1/inventory/entries").get_json()["entries"]
    assert {row["quantity"] for row in stock} == {"300", "100"}
    assert all(len(client.get(f"/api/v1/inventory/entries/{row['id']}/events").get_json()[
        "events"]) == 1 for row in stock)
    assert client.get("/api/v1/recipes/meals").get_json()["meals"][0]["cooked_at"] is None


def test_suggestions_reject_stale_stock_and_related_recipe_privacy(app):
    alice, bob = app.test_client(), app.test_client()
    setup(alice, "alice")
    setup(bob, "bobby")
    recipe = create_recipe(alice)
    plan(alice, recipe, "2026-03-01")
    stock = add_stock(alice, "250")
    shopping_list = send(alice, "POST", "/api/v1/shopping/lists",
                         {"name": "Weekly"}).get_json()["list"]
    preview = send(alice, "POST", "/api/v1/recipes/suggestions/preview",
                   {"scope": "planned"}).get_json()["suggestions"]
    assert alice.get("/api/v1/recipes?product_id=1").get_json()["recipes"][0]["id"] == recipe["id"]
    assert bob.get("/api/v1/recipes?product_id=1").get_json()["recipes"] == []
    assert send(alice, "POST", f"/api/v1/inventory/entries/{stock['id']}/events", {
        "request_key": str(uuid4()), "version": stock["version"], "kind": "addition",
        "quantity": "250", "unit": "g",
    }).status_code == 200
    assert send(alice, "POST", "/api/v1/recipes/suggestions/commit", {
        "scope": "planned", "list_id": shopping_list["id"], "expected": preview,
        "selected": [preview[0]["key"]], "request_key": str(uuid4()),
    }).status_code == 409
    assert alice.get(f"/api/v1/shopping/lists/{shopping_list['id']}/items").get_json()["items"] == []


def test_recipe_rating_history_is_personal_and_groups_recent_edits(app, monkeypatch):
    alice = app.test_client()
    setup(alice, "alice")
    recipe = create_recipe(alice)
    path = f"/api/v1/recipes/{recipe['id']}/ratings"
    monkeypatch.setattr("backend.recipes.now", lambda: datetime(2026, 1, 1, 10))
    assert send(alice, "POST", path, {"value": 0}).status_code == 200
    assert send(alice, "POST", path, {"value": 11}).status_code == 400
    monkeypatch.setattr("backend.recipes.now", lambda: datetime(2026, 1, 1, 10, 30))
    assert send(alice, "POST", path, {"value": 10}).status_code == 200
    assert [row["value"] for row in alice.get(path).get_json()["history"]] == [10]
    monkeypatch.setattr("backend.recipes.now", lambda: datetime(2026, 1, 1, 11, 30))
    assert send(alice, "POST", path, {"value": 8}).status_code == 200
    assert [row["value"] for row in alice.get(path).get_json()["history"]] == [8, 10]
