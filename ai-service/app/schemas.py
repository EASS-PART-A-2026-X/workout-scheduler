import datetime as dt
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

Sport = Literal["Mat Pilates", "Reformer Pilates", "Power Pilates", "Stretch"]
Level = Literal["beginner", "all levels", "advanced"]


class ParseRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    text: str = Field(min_length=1, max_length=500)
    today: dt.date


class ClassQuery(BaseModel):
    """Search filters for a Pilates class. Leave a field null if the user did
    not ask for it."""

    # The docstring above and the descriptions below are sent to the model.
    sport: Sport | None = Field(default=None, description="Class type, if named")
    city: str | None = Field(
        default=None, max_length=40, description="City name in English"
    )
    weekday: int | None = Field(
        default=None, ge=0, le=6, description="0=Monday ... 6=Sunday"
    )
    time_from: dt.time | None = Field(default=None, description="Earliest start")
    time_to: dt.time | None = Field(default=None, description="Latest start")
    level: Level | None = Field(default=None, description="Only if the user said it")
