from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from threading import Barrier

import pytest

from backend.app import create_app, db
from backend.recurring import RecurringOccurrence, RecurringRule, process_all, resolve_local


@pytest.fixture
def app(tmp_path):
    app = create_app({
        "TESTING": True, "SECRET_KEY": "test-key",
        "SQLALCHEMY_DATABASE_URI": f"sqlite:///{tmp_path / 'recurring.db'}",
    })
    with app.app_context():
        db.create_all()
    return app


def send(client, method, path, data):
    token = client.get("/api/v1/auth/csrf").get_json()["csrf_token"]
    return client.open(path, method=method, json=data, headers={"X-CSRF-Token": token})


def setup(client, username):
    assert send(client, "POST", "/api/v1/auth/register", {
        "username": username, "password": "a sufficiently long password",
        "household_name": username, "timezone": "UTC",
    }).status_code == 201
    account = send(client, "POST", "/api/v1/money/accounts", {
        "name": "Bank", "kind": "bank", "opening_amount": "0",
        "opening_date": "2026-01-01",
    }).get_json()["account"]
    category = send(client, "POST", "/api/v1/money/categories", {
        "name": "Salary",
    }).get_json()["category"]
    return {
        "account_id": account["id"], "category_id": category["id"],
        "kind": "income", "name": "Salary", "amount": "100",
        "frequency": "monthly", "day": 31, "month": 1, "time": "09:00",
        "start_date": "2026-01-01", "end_date": None, "active": True,
    }


def test_due_recovery_idempotency_edits_and_corrections(app, monkeypatch):
    clock = [datetime(2026, 1, 31, 8, 59, 59)]
    monkeypatch.setattr("backend.recurring.now", lambda: clock[0])
    client = app.test_client()
    data = setup(client, "alice")
    response = send(client, "POST", "/api/v1/money/recurring-rules", data)
    assert response.status_code == 201
    rule = response.get_json()["rule"]
    assert client.get("/api/v1/money/transactions").get_json()["transactions"] == []

    clock[0] = datetime(2026, 1, 31, 9)
    process_all(app)
    process_all(app)
    entries = client.get("/api/v1/money/transactions").get_json()["transactions"]
    assert len(entries) == 1
    assert entries[0]["amount"] == "100.00"
    assert entries[0]["recurring_rule_id"] == rule["id"]

    clock[0] = datetime(2026, 3, 10, 12)
    data.update(amount="200", version=rule["version"])
    updated = send(client, "PATCH", f"/api/v1/money/recurring-rules/{rule['id']}", data)
    assert updated.status_code == 200
    entries = client.get("/api/v1/money/transactions").get_json()["transactions"]
    assert [(entry["date"], entry["amount"]) for entry in entries] == [
        ("2026-03-01", "100.00"), ("2026-01-31", "100.00")
    ]
    clock[0] = datetime(2026, 3, 31, 9)
    process_all(app)
    entries = client.get("/api/v1/money/transactions").get_json()["transactions"]
    assert [(entry["date"], entry["amount"]) for entry in entries] == [
        ("2026-03-31", "200.00"), ("2026-03-01", "100.00"),
        ("2026-01-31", "100.00"),
    ]
    entry = entries[0]
    corrected = send(client, "PATCH", f"/api/v1/money/transactions/{entry['id']}",
                     {**entry, "amount": "210"})
    assert corrected.status_code == 200
    history = client.get(f"/api/v1/money/transactions/{entry['id']}/revisions").get_json()
    assert history["revisions"][0]["previous"]["amount"] == "200.00"
    process_all(app)
    assert len(client.get("/api/v1/money/transactions").get_json()["transactions"]) == 3


def test_skip_timezone_and_parallel_processing(app, monkeypatch):
    clock = [datetime(2026, 1, 1, 0)]
    monkeypatch.setattr("backend.recurring.now", lambda: clock[0])
    client = app.test_client()
    data = setup(client, "alice")
    data.update(frequency="weekly", day=1, time="09:00")
    rule = send(client, "POST", "/api/v1/money/recurring-rules", data).get_json()["rule"]
    skipped = send(client, "POST", f"/api/v1/money/recurring-rules/{rule['id']}/skip",
                   {"version": rule["version"]})
    assert skipped.status_code == 200
    assert send(client, "PATCH", "/api/v1/account", {"timezone": "America/Los_Angeles"}).status_code == 200
    clock[0] = datetime(2026, 1, 12, 16, 59)
    process_all(app)
    assert client.get("/api/v1/money/transactions").get_json()["transactions"] == []
    clock[0] = datetime(2026, 1, 12, 17)
    barrier = Barrier(2)

    def run():
        barrier.wait()
        process_all(app)

    with ThreadPoolExecutor(max_workers=2) as pool:
        list(pool.map(lambda _: run(), range(2)))
    entries = client.get("/api/v1/money/transactions").get_json()["transactions"]
    assert len(entries) == 1
    assert entries[0]["date"] == "2026-01-12"
    assert entries[0]["timezone"] == "America/Los_Angeles"
    with app.app_context():
        assert db.session.query(RecurringOccurrence).count() == 2
        assert db.session.query(RecurringRule).one().next_slot.isoformat() == "2026-01-19"


def test_dst_and_household_access(app, monkeypatch):
    instant, local = resolve_local(
        datetime(2026, 3, 29).date(), datetime.strptime("02:30", "%H:%M").time(),
        "Europe/Berlin",
    )
    assert local == datetime(2026, 3, 29, 3)
    assert instant.isoformat() == "2026-03-29T01:00:00+00:00"
    instant, _ = resolve_local(
        datetime(2026, 10, 25).date(), datetime.strptime("02:30", "%H:%M").time(),
        "Europe/Berlin",
    )
    assert instant.isoformat() == "2026-10-25T00:30:00+00:00"
    monkeypatch.setattr("backend.recurring.now", lambda: datetime(2026, 1, 1))
    alice = app.test_client()
    data = setup(alice, "alice")
    rule = send(alice, "POST", "/api/v1/money/recurring-rules", data).get_json()["rule"]
    bob = app.test_client()
    setup(bob, "bobby")
    assert bob.get("/api/v1/money/recurring-rules").get_json()["rules"] == []
    assert send(bob, "PATCH", f"/api/v1/money/recurring-rules/{rule['id']}",
                {**data, "version": rule["version"]}).status_code == 404


def test_future_spillover_edit_skip_and_yearly_end(app, monkeypatch):
    clock = [datetime(2026, 2, 1)]
    monkeypatch.setattr("backend.recurring.now", lambda: clock[0])
    client = app.test_client()
    data = setup(client, "alice")
    data["start_date"] = "2026-02-01"
    rule = send(client, "POST", "/api/v1/money/recurring-rules", data).get_json()["rule"]
    clock[0] = datetime(2026, 3, 1)
    edited = send(client, "PATCH", f"/api/v1/money/recurring-rules/{rule['id']}",
                  {**data, "amount": "150", "version": rule["version"]}).get_json()["rule"]
    clock[0] = datetime(2026, 3, 1, 9)
    process_all(app)
    entries = client.get("/api/v1/money/transactions").get_json()["transactions"]
    assert [(entry["date"], entry["amount"]) for entry in entries] == [("2026-03-01", "150.00")]
    skipped = send(client, "POST", f"/api/v1/money/recurring-rules/{rule['id']}/skip",
                   {"version": edited["version"]})
    assert skipped.status_code == 200
    clock[0] = datetime(2026, 4, 1)
    process_all(app)
    assert len(client.get("/api/v1/money/transactions").get_json()["transactions"]) == 1

    yearly = {**data, "frequency": "yearly", "month": 2, "day": 29,
              "start_date": "2027-01-01", "end_date": "2028-03-01"}
    assert send(client, "POST", "/api/v1/money/recurring-rules", yearly).status_code == 201
    clock[0] = datetime(2029, 3, 2)
    process_all(app)
    entries = client.get("/api/v1/money/transactions").get_json()["transactions"]
    yearly_dates = [entry["date"] for entry in entries if entry["recurring_rule_id"] != rule["id"]]
    assert yearly_dates == ["2028-02-29", "2027-03-01"]


def test_rules_survive_household_merge_and_enforce_roles(app, monkeypatch):
    clock = [datetime(2026, 1, 1)]
    monkeypatch.setattr("backend.recurring.now", lambda: clock[0])
    alice, bob = app.test_client(), app.test_client()
    data = setup(alice, "alice")
    setup(bob, "bobby")
    data.update(frequency="weekly", day=5)
    rule = send(alice, "POST", "/api/v1/money/recurring-rules", data).get_json()["rule"]
    invitation = send(alice, "POST", "/api/v1/household/invitations",
                      {"username": "bobby"}).get_json()["invitation"]
    response = send(bob, "POST", f"/api/v1/household/invitations/{invitation['id']}/accept",
                    {"household_name_from": "source"})
    assert response.status_code == 200
    clock[0] = datetime(2026, 1, 2, 9)
    process_all(app)
    assert bob.get("/api/v1/money/recurring-rules").get_json()["rules"][0]["id"] == rule["id"]
    entry = bob.get("/api/v1/money/transactions").get_json()["transactions"][0]
    assert entry["recurring_rule_id"] == rule["id"]
    bob_id = bob.get("/api/v1/auth/me").get_json()["user"]["id"]
    assert send(alice, "PATCH", f"/api/v1/household/members/{bob_id}",
                {"role": "read-only"}).status_code == 200
    assert send(bob, "POST", f"/api/v1/money/recurring-rules/{rule['id']}/skip",
                {"version": rule["version"]}).status_code == 403
