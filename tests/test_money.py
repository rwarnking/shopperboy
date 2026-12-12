from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest

from backend.app import create_app, db
from backend.identity import User


@pytest.fixture
def app(tmp_path):
    app = create_app({
        "TESTING": True, "SECRET_KEY": "test-key",
        "SQLALCHEMY_DATABASE_URI": f"sqlite:///{tmp_path / 'money.db'}",
    })
    with app.app_context():
        db.create_all()
    return app


def send(client, method, path, data=None):
    token = client.get("/api/v1/auth/csrf").get_json()["csrf_token"]
    return client.open(path, method=method, json=data, headers={"X-CSRF-Token": token})


def register(client, name):
    response = send(client, "POST", "/api/v1/auth/register", {
        "username": name, "password": "a sufficiently long password",
        "household_name": f"{name} home", "timezone": "Europe/Berlin",
    })
    assert response.status_code == 201
    return response.get_json()["user"]


def account(client, name, kind, amount="0", day="2026-01-01"):
    response = send(client, "POST", "/api/v1/money/accounts", {
        "name": name, "kind": kind, "opening_amount": amount, "opening_date": day,
    })
    assert response.status_code == 201, response.get_json()
    return response.get_json()["account"]


def category(client, name="General"):
    return send(client, "POST", "/api/v1/money/categories",
                {"name": name}).get_json()["category"]


def transaction(client, account_id, category_id, kind, amount, day, **extra):
    data = {"account_id": account_id, "category_id": category_id, "kind": kind,
            "amount": amount, "date": day, "description": "Entry", "source": "Manual",
            **extra}
    return send(client, "POST", "/api/v1/money/transactions", data)


def test_opening_dates_transfers_savings_and_comparisons(app):
    client = app.test_client()
    register(client, "alice")
    bank = account(client, "Bank", "bank", "100")
    cash = account(client, "Cash", "cash")
    cat = category(client)
    assert transaction(client, bank["id"], cat["id"], "expense", "10",
                       "2025-12-31").status_code == 201
    assert transaction(client, bank["id"], cat["id"], "expense", "10",
                       "2026-01-01").status_code == 201
    assert transaction(client, bank["id"], cat["id"], "income", "50",
                       "2026-01-02", time="09:30").status_code == 201
    transfer = send(client, "POST", "/api/v1/money/transfers", {
        "source_account_id": bank["id"], "destination_account_id": cash["id"],
        "amount": "20", "date": "2026-01-03",
    })
    assert transfer.status_code == 201
    assert transaction(client, cash["id"], cat["id"], "expense", "5",
                       "2026-01-04").status_code == 201
    overview = client.get("/api/v1/money/overview?start=2026-01-01&end=2026-01-31").get_json()
    assert overview["period"]["income"] == "50.00"
    assert overview["period"]["expenses"] == "15.00"
    assert overview["period"]["savings"] == "35.00"
    assert overview["balance"] == "135.00"
    assert [a["balance"] for a in overview["accounts"]] == ["120.00", "15.00"]
    assert overview["previous"]["period"]["savings"] == "-10.00"
    assert overview["previous"]["percent_change"]["income"] is None
    assert overview["year_over_year"] is None
    transfer_data = transfer.get_json()["transfer"]
    corrected = send(client, "PATCH", f"/api/v1/money/transfers/{transfer_data['id']}",
                     {**transfer_data, "amount": "30"})
    assert corrected.status_code == 200
    after = client.get("/api/v1/money/overview?start=2026-01-01&end=2026-01-31").get_json()
    assert [a["balance"] for a in after["accounts"]] == ["110.00", "25.00"]
    assert after["balance"] == "135.00"
    assert after["period"]["savings"] == "35.00"
    history = client.get(f"/api/v1/money/transfers/{transfer_data['id']}/revisions").get_json()
    assert history["revisions"][0]["previous"]["amount"] == "20.00"
    before_opening = client.get(
        "/api/v1/money/overview?start=2025-12-01&end=2025-12-31"
    ).get_json()
    assert before_opening["balance"] is None
    assert before_opening["period"]["savings"] == "-10.00"
    assert before_opening["period"]["savings_rate"] is None
    assert client.get("/api/v1/money/transactions").get_json()["transactions"][1]["time"] == "09:30:00"


def test_validation_corrections_and_household_isolation(app):
    alice, bob = app.test_client(), app.test_client()
    user = register(alice, "alice")
    register(bob, "bobby")
    bank = account(alice, "Credit", "credit", "-10.005")
    assert bank["opening_amount"] == "-10.01"
    cat = category(alice)
    for bad in (-1, "-0.001", True, "NaN", "1.1234567"):
        assert transaction(alice, bank["id"], cat["id"], "expense", bad,
                           "2026-01-01").status_code == 400
    assert transaction(bob, bank["id"], cat["id"], "expense", "1",
                       "2026-01-01").status_code == 404
    assert send(bob, "PATCH", "/api/v1/money/default-payment",
                {"account_id": bank["id"]}).status_code == 404
    assert not bob.get("/api/v1/money/accounts").get_json()["accounts"]
    entry = transaction(alice, bank["id"], cat["id"], "expense", "1.005",
                        "2026-01-01").get_json()["transaction"]
    assert entry["amount"] == "1.01"
    assert send(alice, "PATCH", "/api/v1/account", {"timezone": "UTC"}).status_code == 200
    update = {**entry, "amount": "2", "description": "Correction"}
    corrected = send(alice, "PATCH", f"/api/v1/money/transactions/{entry['id']}", update)
    assert corrected.status_code == 200
    assert corrected.get_json()["transaction"]["timezone"] == "Europe/Berlin"
    assert send(alice, "PATCH", f"/api/v1/money/transactions/{entry['id']}", update).status_code == 409
    revisions = alice.get(f"/api/v1/money/transactions/{entry['id']}/revisions").get_json()
    assert revisions["revisions"][0]["previous"]["amount"] == "1.01"
    assert len(revisions["revisions"]) == 1
    corrected_account = send(alice, "PATCH", f"/api/v1/money/accounts/{bank['id']}",
                             {**bank, "opening_amount": "-20.00"})
    assert corrected_account.status_code == 200
    assert send(alice, "PATCH", f"/api/v1/money/accounts/{bank['id']}", bank).status_code == 409
    assert alice.get(f"/api/v1/money/accounts/{bank['id']}/revisions").get_json()[
        "revisions"][0]["previous"]["opening_amount"] == "-10.01"
    assert bob.get(f"/api/v1/money/transactions/{entry['id']}/revisions").status_code == 404
    with app.app_context():
        db.session.get(User, user["id"]).role = "read-only"
        db.session.commit()
    assert send(alice, "POST", "/api/v1/money/categories", {"name": "No"}).status_code == 403
    assert send(alice, "PATCH", f"/api/v1/money/transactions/{entry['id']}", update).status_code == 403


def test_merge_preserves_ledgers_and_requires_default_choice(app):
    alice, bob = app.test_client(), app.test_client()
    register(alice, "alice")
    register(bob, "bobby")
    a = account(alice, "Alice cash", "cash", "10")
    b = account(bob, "Bob cash", "cash", "20")
    for client, selected in ((alice, a), (bob, b)):
        assert send(client, "PATCH", "/api/v1/money/default-payment",
                    {"account_id": selected["id"]}).status_code == 200
    invitation = send(alice, "POST", "/api/v1/household/invitations",
                      {"username": "bobby"}).get_json()["invitation"]
    assert bob.get("/api/v1/household/invitations").get_json()["invitations"][0]["needs_default_choice"]
    url = f"/api/v1/household/invitations/{invitation['id']}/accept"
    assert send(bob, "POST", url, {"household_name_from": "source"}).status_code == 400
    assert send(bob, "POST", url, {
        "household_name_from": "source", "default_payment_from": "source",
    }).status_code == 200
    assert bob.get("/api/v1/money/default-payment").get_json()["account_id"] == a["id"]
    overview = bob.get("/api/v1/money/overview?start=2026-01-01&end=2026-01-31").get_json()
    assert overview["balance"] == "30.00"
    assert len(overview["accounts"]) == 2
    assert len(alice.get("/api/v1/money/accounts").get_json()["accounts"]) == 2


def test_timezones_and_unknown_opening_boundary(app):
    client = app.test_client()
    register(client, "alice")
    bank = account(client, "Bank", "bank", "100")
    cat = category(client)
    assert send(client, "PATCH", "/api/v1/account", {"timezone": "America/New_York"}).status_code == 200
    assert transaction(client, bank["id"], cat["id"], "expense", "10",
                       "2025-12-31", time="20:00").status_code == 201
    assert transaction(client, bank["id"], cat["id"], "expense", "1",
                       "2026-03-08", time="02:30").status_code == 400
    assert transaction(client, bank["id"], cat["id"], "expense", "1",
                       "2026-11-01", time="01:30").status_code == 400
    result = client.get("/api/v1/money/overview?start=2026-01-01&end=2026-01-31").get_json()
    assert result["balance"] == "90.00"
    uncertain = transaction(client, bank["id"], cat["id"], "expense", "5", "2025-12-31")
    assert uncertain.status_code == 201
    result = client.get("/api/v1/money/overview?start=2026-01-01&end=2026-01-31").get_json()
    assert result["balance"] is None
    correction = {**uncertain.get_json()["transaction"], "time": "20:00"}
    assert send(client, "PATCH", f"/api/v1/money/transactions/{correction['id']}",
                correction).status_code == 200
    result = client.get("/api/v1/money/overview?period=month&month=2026-01").get_json()
    assert result["balance"] == "85.00"


def test_timed_event_is_included_across_date_line(app):
    client = app.test_client()
    register(client, "alice")
    bank = account(client, "Bank", "bank", "100")
    cat = category(client)
    assert send(client, "PATCH", "/api/v1/account", {"timezone": "Pacific/Kiritimati"}).status_code == 200
    assert transaction(client, bank["id"], cat["id"], "expense", "10",
                       "2026-01-03", time="00:30").status_code == 201
    assert send(client, "PATCH", "/api/v1/account", {"timezone": "Pacific/Pago_Pago"}).status_code == 200
    overview = client.get("/api/v1/money/overview?start=2026-01-01&end=2026-01-01").get_json()
    assert overview["balance"] == "90.00"
    assert overview["period"]["expenses"] == "0.00"


def test_concurrent_corrections_do_not_overwrite(app):
    client = app.test_client()
    register(client, "alice")
    bank = account(client, "Bank", "bank", "100")
    token = client.get("/api/v1/auth/csrf").get_json()["csrf_token"]
    cookie = client.get_cookie("session").value
    ready = Barrier(2)

    def correct(amount):
        separate_client = app.test_client()
        separate_client.set_cookie("session", cookie)
        ready.wait(timeout=10)
        return separate_client.patch(
            f"/api/v1/money/accounts/{bank['id']}",
            json={**bank, "opening_amount": amount},
            headers={"X-CSRF-Token": token},
        ).status_code

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(correct, ("110", "120")))
    assert sorted(results) == [200, 409]
    revisions = client.get(f"/api/v1/money/accounts/{bank['id']}/revisions").get_json()
    assert len(revisions["revisions"]) == 1


def test_money_migration_preserves_existing_data(tmp_path):
    app = create_app({"TESTING": True, "SECRET_KEY": "test-key",
                      "SQLALCHEMY_DATABASE_URI": f"sqlite:///{tmp_path / 'upgrade.db'}"})
    runner = app.test_cli_runner()
    result = runner.invoke(args=["db", "upgrade", "20261212_0003"])
    assert result.exit_code == 0, result.output
    client = app.test_client()
    register(client, "alice")
    result = runner.invoke(args=["db", "upgrade"])
    assert result.exit_code == 0, result.output
    result = runner.invoke(args=["db", "check"])
    assert result.exit_code == 0, result.output
    assert client.get("/api/v1/auth/me").get_json()["user"]["username"] == "alice"
