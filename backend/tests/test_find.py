"""'Find a class': the backend asks the AI service, then searches the catalog."""

import datetime as dt

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.pool import StaticPool
from sqlmodel import Session, SQLModel, create_engine

from workout_scheduler import ai_client, main, seed
from workout_scheduler.ai_client import AIUnavailable, parse_request
from workout_scheduler.models import ClassQuery

NOW = dt.datetime(2026, 11, 23, 12, 0)  # Monday noon

POWER_TLV_20 = ClassQuery(
    sport="Power Pilates",
    city="Tel Aviv",
    time_from=dt.time(19, 30),
    time_to=dt.time(20, 30),
)


@pytest.fixture
def engine():
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    SQLModel.metadata.create_all(engine)
    with Session(engine) as session:
        seed.seed_if_empty(session)
    return engine


def make_client(engine, parser) -> TestClient:
    def get_test_session():
        with Session(engine) as session:
            yield session

    main.app.dependency_overrides[main.get_session] = get_test_session
    main.app.dependency_overrides[main.get_now] = lambda: NOW
    main.app.dependency_overrides[main.get_parser] = lambda: parser
    return TestClient(main.app)


@pytest.fixture(autouse=True)
def clear_overrides():
    yield
    main.app.dependency_overrides.clear()


def fake_ai(query: ClassQuery):
    """A stand-in for the AI service that always understands the same thing."""
    seen = []

    def parse(text: str, today: dt.date) -> ClassQuery:
        seen.append((text, today))
        return query

    parse.seen = seen
    return parse


def ai_down(text: str, today: dt.date) -> ClassQuery:
    raise AIUnavailable("connection refused")


def test_find_uses_the_ai_filters_to_search_the_real_catalog(engine):
    parser = fake_ai(POWER_TLV_20)
    client = make_client(engine, parser)
    r = client.post("/classes/find", json={"text": "power pilates in tel aviv 20:00"})
    assert r.status_code == 200
    body = r.json()
    assert body["query"]["sport"] == "Power Pilates"
    assert body["options"]
    for option in body["options"]:
        assert option["sport"] == "Power Pilates"
        assert option["city"] == "Tel Aviv"
        assert "19:30:00" <= option["start_time"] <= "20:30:00"
    # The AI got the user's words and today's date.
    assert parser.seen == [("power pilates in tel aviv 20:00", NOW.date())]


def test_find_never_returns_classes_the_catalog_does_not_have(engine):
    client = make_client(engine, fake_ai(ClassQuery(city="Eilat")))
    r = client.post("/classes/find", json={"text": "pilates in eilat"})
    assert r.status_code == 200
    assert r.json()["options"] == []


def test_ai_down_gives_503_and_the_rest_of_the_app_still_works(engine):
    client = make_client(engine, ai_down)
    r = client.post("/classes/find", json={"text": "power pilates tonight"})
    assert r.status_code == 503
    assert "Use the filters" in r.json()["detail"]
    # Failure test: ordinary search and CRUD do not depend on the AI service.
    assert client.get("/classes/search", params={"city": "Haifa"}).json()
    workout = {
        "sport": "Pilates",
        "date": "2026-11-25",
        "start_time": "18:30",
        "duration_minutes": 45,
    }
    assert client.post("/workouts", json=workout).status_code == 201


def test_find_rejects_an_empty_request_without_calling_the_ai(engine):
    parser = fake_ai(POWER_TLV_20)
    client = make_client(engine, parser)
    assert client.post("/classes/find", json={"text": ""}).status_code == 422
    assert parser.seen == []


def reply_with(monkeypatch, response_or_error):
    def fake_post(url, **kwargs):
        if isinstance(response_or_error, Exception):
            raise response_or_error
        response_or_error.request = httpx.Request("POST", url)
        return response_or_error

    monkeypatch.setattr(ai_client.httpx, "post", fake_post)


def test_parse_request_accepts_a_valid_ai_answer(monkeypatch):
    answer = {"sport": "Power Pilates", "city": "Tel Aviv", "weekday": 1}
    reply_with(monkeypatch, httpx.Response(200, json=answer))
    query = parse_request("power pilates tuesday tel aviv", NOW.date())
    assert query.weekday == 1


def test_parse_request_rejects_an_invalid_ai_answer(monkeypatch):
    # Code enforces the rules: weekday 9 does not exist, whatever the AI says.
    reply_with(monkeypatch, httpx.Response(200, json={"weekday": 9}))
    with pytest.raises(AIUnavailable):
        parse_request("pilates", NOW.date())


def test_parse_request_turns_errors_into_ai_unavailable(monkeypatch):
    reply_with(monkeypatch, httpx.ConnectError("refused"))
    with pytest.raises(AIUnavailable):
        parse_request("pilates", NOW.date())
    reply_with(monkeypatch, httpx.Response(500, text="model crashed"))
    with pytest.raises(AIUnavailable):
        parse_request("pilates", NOW.date())
