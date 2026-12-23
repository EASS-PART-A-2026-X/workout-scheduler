"""Database settings: SQLite locally, PostgreSQL on the hosting site."""

import os

import pytest
from sqlmodel import Session, SQLModel
from test_workouts import VALID_WORKOUT, make_client

from workout_scheduler import main
from workout_scheduler.db import make_engine, normalize_url
from workout_scheduler.seed import seed_if_empty


@pytest.mark.parametrize(
    ("given", "expected"),
    [
        ("postgres://u:p@db:5432/app", "postgresql+psycopg://u:p@db:5432/app"),
        ("postgresql://u:p@db/app", "postgresql+psycopg://u:p@db/app"),
        ("postgresql+psycopg://u:p@db/app", "postgresql+psycopg://u:p@db/app"),
        ("sqlite:///./data/app.db", "sqlite:///./data/app.db"),
    ],
)
def test_hosting_urls_get_the_psycopg_driver(given, expected):
    assert normalize_url(given) == expected


def test_sqlite_folder_is_created(tmp_path):
    engine = make_engine(f"sqlite:///{tmp_path / 'new' / 'app.db'}")
    SQLModel.metadata.create_all(engine)
    assert (tmp_path / "new" / "app.db").exists()


# Runs only when a PostgreSQL database is given (CI starts one). Locally:
#   TEST_DATABASE_URL=postgresql://user:pass@localhost:5432/test uv run pytest
POSTGRES_URL = os.getenv("TEST_DATABASE_URL")


@pytest.mark.skipif(not POSTGRES_URL, reason="TEST_DATABASE_URL is not set")
def test_postgres_keeps_workouts_and_bookings_across_restarts():
    engine = make_engine(POSTGRES_URL)
    SQLModel.metadata.drop_all(engine)
    SQLModel.metadata.create_all(engine)
    with Session(engine) as session:
        seed_if_empty(session)

    first_run = make_client(engine)
    created = first_run.post("/workouts", json=VALID_WORKOUT)
    assert created.status_code == 201
    class_id = first_run.get("/classes/search").json()[0]["class_id"]
    assert first_run.post(f"/classes/{class_id}/book").status_code == 201

    engine.dispose()  # like the server stopping
    second_run = make_client(make_engine(POSTGRES_URL))
    workouts = second_run.get("/workouts").json()
    main.app.dependency_overrides.clear()

    assert VALID_WORKOUT["sport"] in [w["sport"] for w in workouts]
    assert len(workouts) == 2  # the workout and the booked class


@pytest.mark.skipif(not POSTGRES_URL, reason="TEST_DATABASE_URL is not set")
def test_postgres_catalog_is_seeded_only_once():
    engine = make_engine(POSTGRES_URL)
    SQLModel.metadata.drop_all(engine)
    SQLModel.metadata.create_all(engine)
    with Session(engine) as session:
        seed_if_empty(session)
        seed_if_empty(session)  # a second start must not add the catalog again
    client = make_client(engine)
    total = len(client.get("/classes/search").json())
    main.app.dependency_overrides.clear()
    assert 0 < total <= 60
