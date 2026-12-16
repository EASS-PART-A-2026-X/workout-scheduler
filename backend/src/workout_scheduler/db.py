import os
from pathlib import Path

from sqlmodel import Session, SQLModel, create_engine

from .seed import seed_if_empty

DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./data/app.db")

engine = create_engine(DATABASE_URL, connect_args={"check_same_thread": False})


def init_db() -> None:
    Path("data").mkdir(exist_ok=True)
    SQLModel.metadata.create_all(engine)
    with Session(engine) as session:
        seed_if_empty(session)
