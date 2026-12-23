import datetime as dt
from enum import Enum

from sqlmodel import Field, SQLModel


class Intensity(str, Enum):
    low = "low"
    medium = "medium"
    high = "high"


class WorkoutBase(SQLModel):
    sport: str = Field(min_length=1, max_length=50)
    date: dt.date
    start_time: dt.time
    duration_minutes: int = Field(ge=1, le=300)
    intensity: Intensity = Intensity.medium
    notes: str | None = Field(default=None, max_length=200)


class Workout(WorkoutBase, table=True):
    id: int | None = Field(default=None, primary_key=True)


class WorkoutCreate(WorkoutBase):
    pass


class WorkoutPublic(WorkoutBase):
    id: int


class Level(str, Enum):
    beginner = "beginner"
    all_levels = "all levels"
    advanced = "advanced"


class Studio(SQLModel, table=True):
    """A Pilates studio from the demo catalog."""

    id: int | None = Field(default=None, primary_key=True)
    name: str = Field(min_length=1, max_length=60)
    city: str = Field(min_length=1, max_length=40)
    address: str = Field(min_length=1, max_length=100)


class StudioClass(SQLModel, table=True):
    """A weekly class at a studio, with a limited number of spots."""

    __tablename__ = "studio_class"

    id: int | None = Field(default=None, primary_key=True)
    studio_id: int = Field(foreign_key="studio.id")
    sport: str = Field(min_length=1, max_length=50)
    weekday: int = Field(ge=0, le=6)  # 0 = Monday ... 6 = Sunday
    start_time: dt.time
    duration_minutes: int = Field(ge=1, le=300)
    intensity: Intensity
    level: Level
    capacity: int = Field(ge=1, le=50)
    spots_taken: int = Field(default=0, ge=0)


class ClassOption(SQLModel):
    """One bookable class, as the search returns it."""

    class_id: int
    studio: str
    city: str
    address: str
    sport: str
    day: str
    date: dt.date
    start_time: dt.time
    duration_minutes: int
    intensity: Intensity
    level: Level
    spots_left: int


class ClassQuery(SQLModel):
    """Search filters, as the AI service proposes them. Checked again here."""

    sport: str | None = Field(default=None, max_length=50)
    city: str | None = Field(default=None, max_length=40)
    weekday: int | None = Field(default=None, ge=0, le=6)
    time_from: dt.time | None = None
    time_to: dt.time | None = None
    level: Level | None = None


class FindRequest(SQLModel):
    text: str = Field(min_length=1, max_length=500)


class FindResult(SQLModel):
    """What the AI understood, and the real classes that match it."""

    query: ClassQuery
    options: list[ClassOption]
