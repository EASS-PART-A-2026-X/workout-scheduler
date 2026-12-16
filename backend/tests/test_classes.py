"""The demo studio catalog: loading, search and booking."""

import datetime as dt

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy.pool import StaticPool
from sqlmodel import Session, SQLModel, create_engine, select

from workout_scheduler import main, seed
from workout_scheduler.catalog import next_date
from workout_scheduler.models import Studio, StudioClass

# Monday 23 November 2026, 12:00
NOW = dt.datetime(2026, 11, 23, 12, 0)


@pytest.fixture
def engine():
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    SQLModel.metadata.create_all(engine)
    with Session(engine) as session:
        seed.seed_if_empty(session)
    return engine


@pytest.fixture
def client(engine):
    def get_test_session():
        with Session(engine) as session:
            yield session

    main.app.dependency_overrides[main.get_session] = get_test_session
    main.app.dependency_overrides[main.get_now] = lambda: NOW
    yield TestClient(main.app)
    main.app.dependency_overrides.clear()


def test_seed_loads_the_catalog_once(engine):
    with Session(engine) as session:
        assert seed.seed_if_empty(session) is False  # already loaded
        assert len(session.exec(select(Studio)).all()) == 12
        assert len(session.exec(select(StudioClass)).all()) == 60


def test_seed_rows_are_validated(monkeypatch):
    broken = [("Broken Studio", "Tel Aviv", "1 Test St", [])]
    broken[0][3].append((0, "08:00", "Mat Pilates", 0, "low", "beginner", 10))
    monkeypatch.setattr(seed, "STUDIOS", broken)
    engine = create_engine("sqlite://", poolclass=StaticPool)
    SQLModel.metadata.create_all(engine)
    with Session(engine) as session, pytest.raises(ValidationError):
        seed.seed_if_empty(session)  # 0 minutes breaks the 1..300 rule


def test_search_power_pilates_in_tel_aviv_around_20(client):
    response = client.get(
        "/classes/search",
        params={
            "sport": "power pilates",
            "city": "tel aviv",
            "time_from": "19:30",
            "time_to": "20:30",
        },
    )
    assert response.status_code == 200
    options = response.json()
    assert options  # the demo catalog has several
    for option in options:
        assert option["city"] == "Tel Aviv"
        assert option["sport"] == "Power Pilates"
        assert "19:30:00" <= option["start_time"] <= "20:30:00"
        assert option["spots_left"] > 0


def test_search_results_come_soonest_first(client):
    options = client.get("/classes/search", params={"city": "Haifa"}).json()
    keys = [(o["date"], o["start_time"]) for o in options]
    assert keys == sorted(keys)


def test_search_with_no_match_returns_empty_list(client):
    response = client.get("/classes/search", params={"city": "Eilat"})
    assert response.status_code == 200
    assert response.json() == []


def test_search_rejects_an_invalid_weekday(client):
    response = client.get("/classes/search", params={"weekday": 9})
    assert response.status_code == 422


def test_book_adds_the_class_to_the_schedule_and_takes_a_spot(client):
    option = client.get(
        "/classes/search", params={"sport": "power", "city": "Tel Aviv"}
    ).json()[0]
    response = client.post(f"/classes/{option['class_id']}/book")
    assert response.status_code == 201
    workout = response.json()
    assert workout["sport"] == option["sport"]
    assert workout["date"] == option["date"]
    assert option["studio"] in workout["notes"]
    assert client.get(f"/workouts/{workout['id']}").status_code == 200
    again = client.get(
        "/classes/search", params={"sport": "power", "city": "Tel Aviv"}
    ).json()
    same = next(o for o in again if o["class_id"] == option["class_id"])
    assert same["spots_left"] == option["spots_left"] - 1


def test_a_full_class_cannot_be_booked_and_is_not_offered(client, engine):
    with Session(engine) as session:
        item = session.get(StudioClass, 1)
        item.spots_taken = item.capacity
        session.add(item)
        session.commit()
    assert client.post("/classes/1/book").status_code == 409
    ids = [o["class_id"] for o in client.get("/classes/search").json()]
    assert 1 not in ids


def test_booking_a_missing_class_returns_404(client):
    assert client.post("/classes/9999/book").status_code == 404


def test_next_date_is_today_only_if_the_class_has_not_started():
    monday_noon = dt.datetime(2026, 11, 23, 12, 0)
    later_today = next_date(0, dt.time(18, 0), monday_noon)
    earlier_today = next_date(0, dt.time(8, 0), monday_noon)
    tuesday = next_date(1, dt.time(8, 0), monday_noon)
    assert later_today == dt.date(2026, 11, 23)
    assert earlier_today == dt.date(2026, 11, 30)
    assert tuesday == dt.date(2026, 11, 24)
