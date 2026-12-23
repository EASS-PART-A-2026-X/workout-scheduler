import os
from pathlib import Path

from sqlalchemy.engine import make_url
from sqlmodel import Session, SQLModel, create_engine

from .seed import seed_if_empty

# SQLite file by default (local runs and Docker Compose).
# On the hosting site, DATABASE_URL points to a PostgreSQL database instead.
DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./data/app.db")


def normalize_url(url: str) -> str:
    """Hosting sites give "postgres://" or "postgresql://" URLs.
    SQLAlchemy needs the driver name too, and we use psycopg (version 3)."""
    for prefix in ("postgres://", "postgresql://"):
        if url.startswith(prefix):
            return "postgresql+psycopg://" + url[len(prefix) :]
    return url


def make_engine(url: str):
    url = normalize_url(url)
    if url.startswith("sqlite"):
        database = make_url(url).database
        if database and database != ":memory:":
            Path(database).parent.mkdir(parents=True, exist_ok=True)
        return create_engine(url, connect_args={"check_same_thread": False})
    # pool_pre_ping: a free database may close idle connections; reconnect quietly.
    return create_engine(url, pool_pre_ping=True)


engine = make_engine(DATABASE_URL)


def init_db() -> None:
    SQLModel.metadata.create_all(engine)
    with Session(engine) as session:
        seed_if_empty(session)
