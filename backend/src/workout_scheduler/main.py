import datetime as dt
from contextlib import asynccontextmanager
from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException, Query
from sqlmodel import Session

from .catalog import ClassFull, ClassRepository
from .db import engine, init_db
from .models import ClassOption, Level, WorkoutCreate, WorkoutPublic
from .repository import WorkoutRepository


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    yield


app = FastAPI(title="Workout Scheduler", lifespan=lifespan)


def get_session():
    with Session(engine) as session:
        yield session


SessionDep = Annotated[Session, Depends(get_session)]


def get_repo(session: SessionDep) -> WorkoutRepository:
    return WorkoutRepository(session)


def get_classes(session: SessionDep) -> ClassRepository:
    return ClassRepository(session)


RepoDep = Annotated[WorkoutRepository, Depends(get_repo)]
ClassesDep = Annotated[ClassRepository, Depends(get_classes)]


def get_now() -> dt.datetime:
    """The current time; tests replace it to get repeatable dates."""
    return dt.datetime.now()


NowDep = Annotated[dt.datetime, Depends(get_now)]


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/workouts")
def list_workouts(repo: RepoDep) -> list[WorkoutPublic]:
    return repo.list_all()


@app.get("/workouts/{workout_id}")
def get_workout(workout_id: int, repo: RepoDep) -> WorkoutPublic:
    workout = repo.get(workout_id)
    if workout is None:
        raise HTTPException(status_code=404, detail="Workout not found")
    return workout


@app.post("/workouts", status_code=201)
def create_workout(data: WorkoutCreate, repo: RepoDep) -> WorkoutPublic:
    return repo.create(data)


@app.put("/workouts/{workout_id}")
def update_workout(
    workout_id: int, data: WorkoutCreate, repo: RepoDep
) -> WorkoutPublic:
    workout = repo.update(workout_id, data)
    if workout is None:
        raise HTTPException(status_code=404, detail="Workout not found")
    return workout


@app.delete("/workouts/{workout_id}", status_code=204)
def delete_workout(workout_id: int, repo: RepoDep) -> None:
    if not repo.delete(workout_id):
        raise HTTPException(status_code=404, detail="Workout not found")


@app.get("/classes/search")
def search_classes(
    classes: ClassesDep,
    now: NowDep,
    sport: Annotated[str | None, Query(max_length=50)] = None,
    city: Annotated[str | None, Query(max_length=40)] = None,
    weekday: Annotated[int | None, Query(ge=0, le=6)] = None,
    time_from: dt.time | None = None,
    time_to: dt.time | None = None,
    level: Level | None = None,
) -> list[ClassOption]:
    """Demo-catalog classes with free spots that match every given filter."""
    return classes.search(now, sport, city, weekday, time_from, time_to, level)


@app.post("/classes/{class_id}/book", status_code=201)
def book_class(class_id: int, classes: ClassesDep, now: NowDep) -> WorkoutPublic:
    """Take one spot in the class and add it to the schedule."""
    try:
        workout = classes.book(class_id, now)
    except ClassFull:
        raise HTTPException(status_code=409, detail="This class is full") from None
    if workout is None:
        raise HTTPException(status_code=404, detail="Class not found")
    return workout
