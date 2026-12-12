import io
from subprocess import CompletedProcess
from uuid import uuid4

import pytest
from PIL import Image, ImageDraw, ImageFont

from backend.app import create_app, db
from backend.catalog import Product
from backend.receipt_ocr import parse_receipt


@pytest.fixture
def app(tmp_path):
    app = create_app({
        "TESTING": True, "SECRET_KEY": "test-key",
        "SQLALCHEMY_DATABASE_URI": f"sqlite:///{tmp_path / 'receipts.db'}",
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


def register(client, name):
    response = send(client, "POST", "/api/v1/auth/register", {
        "username": name, "password": "a sufficiently long password",
        "household_name": name, "timezone": "UTC",
    })
    assert response.status_code == 201
    account = send(client, "POST", "/api/v1/money/accounts", {
        "name": "Cash", "kind": "cash", "opening_amount": "100",
        "opening_date": "2026-01-01",
    }).get_json()["account"]
    category = send(client, "POST", "/api/v1/money/categories",
                    {"name": "Food"}).get_json()["category"]
    return account["id"], category["id"]


def line(**overrides):
    return {"description": "Apple", "quantity": "2", "unit": "count",
            "total": "3.00", "unit_price": "1.50", "product_id": 1,
            "category_id": 1, "inventory": True, **overrides}


def receipt(account, category, **overrides):
    return {"request_key": str(uuid4()), "account_id": account, "category_id": category,
            "store": "Shop", "date": "2026-01-03", "total": "5.00",
            "lines": [line()], **overrides}


def test_confirmation_atomic_retry_and_household_privacy(app, monkeypatch):
    alice, bob = app.test_client(), app.test_client()
    account, category = register(alice, "alice")
    register(bob, "bobby")
    data = receipt(account, category)
    invalid = {**data, "total": "2.99"}
    assert send(alice, "POST", "/api/v1/receipts/confirm", invalid).status_code == 400
    assert alice.get("/api/v1/money/transactions").get_json()["transactions"] == []

    def fail_record(*args):
        raise RuntimeError("simulated failure")

    with monkeypatch.context() as patch:
        patch.setattr("backend.receipts.record", fail_record)
        with pytest.raises(RuntimeError, match="simulated failure"):
            send(alice, "POST", "/api/v1/receipts/confirm", data)
    assert alice.get("/api/v1/money/transactions").get_json()["transactions"] == []
    assert alice.get("/api/v1/inventory/entries").get_json()["entries"] == []
    result = send(alice, "POST", "/api/v1/receipts/confirm", data)
    assert result.status_code == 201
    assert result.get_json()["unitemized"] == "2.00"
    assert send(alice, "POST", "/api/v1/receipts/confirm", data).get_json()[
        "transaction_id"] == result.get_json()["transaction_id"]
    assert send(alice, "POST", "/api/v1/receipts/confirm", {
        **data, "total": "6.00",
    }).status_code == 409
    assert send(bob, "POST", "/api/v1/receipts/confirm", data).status_code == 409
    assert bob.get("/api/v1/receipts").get_json()["receipts"] == []
    assert len(alice.get("/api/v1/money/transactions").get_json()["transactions"]) == 1
    assert len(alice.get("/api/v1/inventory/entries").get_json()["entries"]) == 1


def test_product_proposal_resolution_and_deferred_inventory(app):
    admin, alice = app.test_client(), app.test_client()
    register(admin, "admin")
    account, category = register(alice, "alice")
    assert app.test_cli_runner().invoke(args=["bootstrap-main-admin", "admin"]).exit_code == 0
    proposal = send(alice, "POST", "/api/v1/catalog/proposals", {
        "kind": "product", "operation": "create",
        "data": {"name": "Apple brand", "item_id": 1},
    }).get_json()["proposal"]
    unknown = line(product_id=None, proposal_id=proposal["id"], category_id=2)
    assert send(alice, "POST", "/api/v1/receipts/confirm",
                receipt(account, category, lines=[unknown])).status_code == 400
    unknown["inventory"] = False
    result = send(alice, "POST", "/api/v1/receipts/confirm",
                  receipt(account, category, lines=[unknown]))
    assert result.status_code == 201
    assert admin.get("/api/v1/receipts").get_json()["receipts"] == []
    review = send(admin, "POST", f"/api/v1/catalog/proposals/{proposal['id']}/review",
                  {"decision": "accept"})
    assert review.status_code == 200
    item = alice.get("/api/v1/receipts").get_json()["receipts"][0]["lines"][0]
    assert item["product_id"] == review.get_json()["proposal"]["resolved_id"]
    assert item["category_id"] == 2
    assert item["total"] == "3.00"
    added = send(alice, "POST", f"/api/v1/inventory/purchases/{item['id']}", {
        "request_key": str(uuid4()), "location": "pantry",
    })
    assert added.status_code == 201


def test_rejection_later_resolution_and_manual_override(app):
    admin, alice = app.test_client(), app.test_client()
    register(admin, "admin")
    account, category = register(alice, "alice")
    assert app.test_cli_runner().invoke(args=["bootstrap-main-admin", "admin"]).exit_code == 0

    def propose(name):
        return send(alice, "POST", "/api/v1/catalog/proposals", {
            "kind": "product", "operation": "create",
            "data": {"name": name, "item_id": 1},
        }).get_json()["proposal"]["id"]

    first = propose("Rejected apple")
    data = receipt(account, category, lines=[
        line(product_id=None, inventory=False, proposal_id=first),
    ])
    assert send(alice, "POST", "/api/v1/receipts/confirm", data).status_code == 201
    assert send(admin, "POST", f"/api/v1/catalog/proposals/{first}/review",
                {"decision": "reject"}).status_code == 200
    purchase = alice.get("/api/v1/receipts").get_json()["receipts"][0]["lines"][0]
    assert purchase["product_id"] is None
    assert purchase["proposal_status"] == "rejected"
    second = propose("Replacement apple")
    assert send(alice, "POST", f"/api/v1/receipts/purchases/{purchase['id']}/proposal",
                {"proposal_id": second}).status_code == 200
    assert send(admin, "POST", f"/api/v1/catalog/proposals/{second}/review",
                {"decision": "resolve", "resolved_id": 1}).status_code == 200
    purchase = alice.get("/api/v1/receipts").get_json()["receipts"][0]["lines"][0]
    assert purchase["product_id"] == 1
    assert purchase["total"] == "3.00"

    third = propose("Later apple")
    data = receipt(account, category, lines=[
        line(product_id=None, inventory=False, proposal_id=third),
    ])
    assert send(alice, "POST", "/api/v1/receipts/confirm", data).status_code == 201
    purchase = alice.get("/api/v1/receipts").get_json()["receipts"][0]["lines"][0]
    assert send(alice, "PATCH", f"/api/v1/shopping/purchases/{purchase['id']}", {
        **purchase, "product_id": 1,
    }).status_code == 200
    assert send(admin, "POST", f"/api/v1/catalog/proposals/{third}/review",
                {"decision": "accept"}).status_code == 200
    purchase = alice.get("/api/v1/receipts").get_json()["receipts"][0]["lines"][0]
    assert purchase["product_id"] == 1


def test_receipts_move_with_household_merge(app):
    alice, bob = app.test_client(), app.test_client()
    account, category = register(alice, "alice")
    register(bob, "bobby")
    data = receipt(account, category)
    assert send(alice, "POST", "/api/v1/receipts/confirm", data).status_code == 201
    invitation = send(alice, "POST", "/api/v1/household/invitations",
                      {"username": "bobby"}).get_json()["invitation"]
    assert send(bob, "POST", f"/api/v1/household/invitations/{invitation['id']}/accept",
                {"household_name_from": "source"}).status_code == 200
    assert len(bob.get("/api/v1/receipts").get_json()["receipts"]) == 1
    assert send(bob, "POST", "/api/v1/receipts/confirm", data).status_code == 200
    assert len(bob.get("/api/v1/inventory/entries").get_json()["entries"]) == 1


def test_local_ocr_invalid_and_oversized_images(app, tmp_path, monkeypatch):
    client = app.test_client()
    register(client, "alice")
    monkeypatch.setenv("TMPDIR", str(tmp_path))
    before = set(tmp_path.iterdir())
    token = client.get("/api/v1/auth/csrf").get_json()["csrf_token"]
    headers = {"X-CSRF-Token": token, "Content-Type": "image/png"}
    assert client.post("/api/v1/receipts/extract", data=b"bad", headers=headers).status_code == 400
    assert client.post("/api/v1/receipts/extract", data=b"x" * (10 * 1024 * 1024 + 1),
                       headers=headers).status_code == 413
    image = Image.new("RGB", (900, 200), "white")
    draw = ImageDraw.Draw(image)
    font = ImageFont.load_default(size=54)
    draw.text((10, 10), "SHOP", fill="black", font=font)
    draw.text((10, 80), "TOTAL 12.34", fill="black", font=font)
    data = io.BytesIO()
    image.save(data, format="PNG")
    encoded = data.getvalue()
    exact_limit = encoded + b"\0" * (10 * 1024 * 1024 - len(encoded))
    response = client.post("/api/v1/receipts/extract", data=exact_limit, headers=headers)
    assert response.status_code == 200, response.get_json()
    assert response.get_json()["proposal"]["total"] == "12.34"
    monkeypatch.setattr("backend.receipt_ocr.subprocess.run", lambda *args, **kwargs:
                        CompletedProcess(args=[], returncode=1, stdout=b"", stderr=b"failure"))
    assert client.post("/api/v1/receipts/extract", data=encoded, headers=headers).status_code == 422
    assert set(tmp_path.iterdir()) == before


def test_german_and_english_extraction_proposals():
    german = parse_receipt("Markt\n03.12.2026\nApfel 2,50\nGesamt 4,75")
    assert german["date"] == "2026-12-03"
    assert german["total"] == "4.75"
    assert german["lines"][0]["total"] == "2.50"
    english = parse_receipt("Shop\n12/31/2026\nApple 2.50\nTotal 4.75")
    assert english["date"] == "2026-12-31"
    assert english["total"] == "4.75"
