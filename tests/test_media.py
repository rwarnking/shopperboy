from datetime import datetime
from uuid import uuid4

from tests.test_shopping import send, setup


pytest_plugins = ("tests.test_shopping",)


def create(client, kind, title, **values):
    response = send(client, "POST", "/api/v1/media", {"kind": kind, "title": title, **values})
    assert response.status_code == 201, response.get_json()
    return response.get_json()["item"]


def activity(client, item, **values):
    data = {"request_key": str(uuid4()), "activity_type": "watch",
            "started_at": "2026-01-03T12:00", "duration_minutes": 34,
            "progress_minutes": 34, **values}
    return send(client, "POST", f"/api/v1/media/{item['id']}/activities", data), data


def test_sessions_progress_completion_and_retry(app):
    client = app.test_client()
    setup(client, "alice")
    movie = create(client, "movie", "Film", duration_minutes=80)
    result, data = activity(client, movie)
    assert result.status_code == 201
    replay = send(client, "POST", f"/api/v1/media/{movie['id']}/activities", data)
    assert replay.status_code == 200
    assert replay.get_json() == result.get_json()
    assert send(client, "POST", f"/api/v1/media/{movie['id']}/activities",
                {**data, "duration_minutes": 40}).status_code == 409
    detail = client.get(f"/api/v1/media/{movie['id']}").get_json()
    assert (detail["total_minutes"], detail["progress_minutes"]) == (34, 34)
    assert not detail["item"]["completed"]
    assert activity(client, movie, started_at="2026-01-04T12:00",
                    duration_minutes=60, progress_minutes=10)[0].status_code == 201
    detail = client.get(f"/api/v1/media/{movie['id']}").get_json()
    assert (detail["total_minutes"], detail["progress_minutes"]) == (94, 10)
    assert not detail["item"]["completed"]
    assert activity(client, movie, progress_minutes=81)[0].status_code == 400
    assert send(client, "PATCH", f"/api/v1/media/{movie['id']}", {
        **movie, "completed": True, "duration_minutes": 33,
    }).status_code == 400
    done = send(client, "PATCH", f"/api/v1/media/{movie['id']}", {
        **movie, "completed": True,
    })
    assert done.status_code == 200
    assert done.get_json()["item"]["completed"]
    assert send(client, "PATCH", f"/api/v1/media/{movie['id']}", {
        **movie, "completed": False,
    }).status_code == 409
    book = create(client, "book", "Book")
    assert activity(client, book, activity_type="read", progress_minutes=None)[0].status_code == 201
    assert client.get(f"/api/v1/media/{book['id']}").get_json()["progress_minutes"] is None


def test_hierarchy_and_isolation(app):
    alice, bob = app.test_client(), app.test_client()
    setup(alice, "alice")
    setup(bob, "bobby")
    series = create(alice, "series", "Show")
    season = create(alice, "season", "Season", parent_id=series["id"], number=1)
    episode = create(alice, "episode", "Episode", parent_id=season["id"], number=1)
    assert send(alice, "POST", "/api/v1/media", {
        "kind": "episode", "title": "Bad", "parent_id": series["id"],
    }).status_code == 400
    assert send(alice, "POST", "/api/v1/media", {
        "kind": "season", "title": "Duplicate", "parent_id": series["id"], "number": 1,
    }).status_code == 409
    create(alice, "episode", "Second", parent_id=season["id"], number=2)
    assert send(alice, "PATCH", f"/api/v1/media/{episode['id']}", {
        **episode, "number": 2,
    }).status_code == 409
    changed = send(alice, "PATCH", f"/api/v1/media/{episode['id']}", {
        **episode, "number": 3,
    })
    assert changed.status_code == 200
    children = alice.get(f"/api/v1/media?parent_id={season['id']}").get_json()["items"]
    assert [row["number"] for row in children] == [2, 3]
    assert send(bob, "POST", "/api/v1/media", {
        "kind": "season", "title": "Private", "parent_id": series["id"],
    }).status_code == 404
    assert activity(alice, series)[0].status_code == 400
    assert activity(alice, episode)[0].status_code == 201
    for item in (series, season, episode):
        assert client_detail(alice, item)["total_minutes"] == 34
        assert len(alice.get(f"/api/v1/media/{item['id']}/activities").get_json()["activities"]) == 1
    assert bob.get(f"/api/v1/media/{series['id']}").status_code == 404
    assert bob.get(f"/api/v1/media/{episode['id']}/activities").status_code == 404


def client_detail(client, item):
    return client.get(f"/api/v1/media/{item['id']}").get_json()


def test_independent_ratings_merge_and_roles(app, monkeypatch):
    alice, bob, outsider = app.test_client(), app.test_client(), app.test_client()
    alice_user, _, _ = setup(alice, "alice")
    bob_user, _, _ = setup(bob, "bobby")
    setup(outsider, "other")
    series = create(alice, "series", "Show")
    season = create(alice, "season", "Season", parent_id=series["id"])
    episode = create(alice, "episode", "Episode", parent_id=season["id"])
    invite = send(alice, "POST", "/api/v1/household/invitations",
                  {"username": "bobby"}).get_json()["invitation"]
    assert send(bob, "POST", f"/api/v1/household/invitations/{invite['id']}/accept",
                {"household_name_from": "source"}).status_code == 200
    monkeypatch.setattr("backend.media.now", lambda: datetime(2026, 1, 1, 12, 0))
    for item, value in ((series, 4), (season, 6), (episode, 8)):
        assert send(alice, "POST", f"/api/v1/media/{item['id']}/ratings",
                    {"value": value}).status_code == 200
    assert send(bob, "POST", f"/api/v1/media/{series['id']}/ratings",
                {"value": 9}).status_code == 200
    monkeypatch.setattr("backend.media.now", lambda: datetime(2026, 1, 1, 12, 59))
    assert send(alice, "POST", f"/api/v1/media/{series['id']}/ratings",
                {"value": 5}).status_code == 200
    monkeypatch.setattr("backend.media.now", lambda: datetime(2026, 1, 1, 13, 59))
    assert send(alice, "POST", f"/api/v1/media/{series['id']}/ratings",
                {"value": 7}).status_code == 200
    history = bob.get(f"/api/v1/media/{series['id']}/ratings?user_id={alice_user['id']}").get_json()
    assert [entry["value"] for entry in history["history"]] == [7, 5]
    assert bob.get(f"/api/v1/media/{season['id']}/ratings?user_id={alice_user['id']}").get_json()[
        "history"][0]["value"] == 6
    assert bob.get(f"/api/v1/media/{series['id']}/ratings?user_id={bob_user['id']}").get_json()[
        "history"][0]["value"] == 9
    assert outsider.get(f"/api/v1/media/{series['id']}/ratings").status_code == 404
    assert send(bob, "PATCH", f"/api/v1/household/members/{alice_user['id']}",
                {"role": "read-only"}).status_code == 200
    assert send(alice, "POST", f"/api/v1/media/{series['id']}/ratings",
                {"value": 1}).status_code == 403
    assert activity(alice, episode)[0].status_code == 403


def test_activity_timezones_and_progress_order(app):
    client = app.test_client()
    setup(client, "alice")
    assert send(client, "PATCH", "/api/v1/account", {"timezone": "Europe/Berlin"}).status_code == 200
    game = create(client, "game", "Game", duration_minutes=120)
    assert activity(client, game, activity_type="play",
                    started_at="2026-03-29T02:30")[0].status_code == 400
    assert activity(client, game, activity_type="play",
                    started_at="2026-10-25T02:30")[0].status_code == 400
    result, _ = activity(client, game, activity_type="play", progress_minutes=70,
                         started_at="2026-05-01T12:00")
    assert result.get_json()["activity"]["started_at"] == "2026-05-01T10:00:00Z"
    assert activity(client, game, activity_type="play", progress_minutes=20,
                    started_at="2026-04-01T12:00")[0].status_code == 201
    assert activity(client, game, activity_type="play", progress_minutes=None,
                    started_at="2026-06-01T12:00")[0].status_code == 201
    assert client_detail(client, game)["progress_minutes"] == 70
