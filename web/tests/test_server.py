"""The web server: serves the page and passes /api/... to the backend."""

import httpx
import pytest
import respx
from fastapi.testclient import TestClient

import server
from server import BACKEND_URL, app


@pytest.fixture
def client():
    return TestClient(app)


def test_serves_the_page(client):
    r = client.get("/")
    assert r.status_code == 200
    assert "Where's my Pilates?" in r.text


def test_passes_api_requests_to_the_backend(client):
    with respx.mock(base_url=BACKEND_URL) as backend:
        route = backend.post("/classes/find").mock(
            return_value=httpx.Response(200, json={"query": {}, "options": []})
        )
        r = client.post("/api/classes/find", json={"text": "pilates"})
    assert r.status_code == 200
    assert r.json() == {"query": {}, "options": []}
    assert route.calls.last.request.content == b'{"text":"pilates"}'


def test_keeps_the_backends_status_and_query(client):
    with respx.mock(base_url=BACKEND_URL) as backend:
        route = backend.get("/classes/search").mock(
            return_value=httpx.Response(422, json={"detail": []})
        )
        r = client.get("/api/classes/search", params={"weekday": "9"})
    assert r.status_code == 422
    assert route.calls.last.request.url.params["weekday"] == "9"


def test_backend_down_is_a_clear_503(client):
    with respx.mock(base_url=BACKEND_URL) as backend:
        backend.get("/workouts").mock(side_effect=httpx.ConnectError("refused"))
        r = client.get("/api/workouts")
    assert r.status_code == 503
    assert "Cannot reach the backend" in r.json()["detail"]


def test_lost_reply_says_the_change_may_be_saved(client):
    with respx.mock(base_url=BACKEND_URL) as backend:
        backend.post("/workouts").mock(side_effect=httpx.ReadTimeout("slow"))
        r = client.post("/api/workouts", json={})
    assert r.status_code == 504
    assert "may have been saved" in r.json()["detail"]


def test_only_the_backends_own_paths_are_reachable(client):
    assert client.get("/api/docs").status_code == 404
    assert client.get("/api/openapi.json").status_code == 404


def test_only_api_js_calls_fetch():
    # The page reaches the server only through api.js (like a boundary rule).
    for path in server.STATIC.glob("*.js"):
        if path.name != "api.js":
            assert "fetch(" not in path.read_text(), path.name


def test_analytics_is_off_without_a_key(client, monkeypatch):
    monkeypatch.setattr(server, "POSTHOG_KEY", "")
    r = client.get("/config.js")
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("text/javascript")
    assert '"posthogKey": ""' in r.text


def test_analytics_key_and_host_reach_the_page(client, monkeypatch):
    monkeypatch.setattr(server, "POSTHOG_KEY", "phc_demo")
    monkeypatch.setattr(server, "POSTHOG_HOST", "https://eu.i.posthog.com")
    r = client.get("/config.js")
    assert '"posthogKey": "phc_demo"' in r.text
    assert '"posthogHost": "https://eu.i.posthog.com"' in r.text


def test_only_analytics_js_uses_posthog():
    # Like api.js for fetch: one file owns everything about PostHog.
    users = [p.name for p in server.STATIC.glob("*.js") if "posthog" in p.read_text()]
    assert users == ["analytics.js"]
