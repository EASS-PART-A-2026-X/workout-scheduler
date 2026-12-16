"""Search and booking for the demo studio catalog."""

import datetime as dt

from sqlmodel import Session, select

from .models import ClassOption, Studio, StudioClass, Workout

DAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]


class ClassFull(Exception):
    """The class has no free spots left."""


def next_date(weekday: int, start: dt.time, now: dt.datetime) -> dt.date:
    """The next date this weekly class takes place (today only if not started yet)."""
    days_ahead = (weekday - now.weekday()) % 7
    if days_ahead == 0 and start <= now.time():
        days_ahead = 7
    return now.date() + dt.timedelta(days=days_ahead)


class ClassRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def search(
        self,
        now: dt.datetime,
        sport: str | None = None,
        city: str | None = None,
        weekday: int | None = None,
        time_from: dt.time | None = None,
        time_to: dt.time | None = None,
        level: str | None = None,
    ) -> list[ClassOption]:
        """Classes that match every given filter and still have free spots."""
        query = select(StudioClass, Studio).where(StudioClass.studio_id == Studio.id)
        if weekday is not None:
            query = query.where(StudioClass.weekday == weekday)
        if time_from is not None:
            query = query.where(StudioClass.start_time >= time_from)
        if time_to is not None:
            query = query.where(StudioClass.start_time <= time_to)
        if level is not None:
            query = query.where(StudioClass.level == level)
        options = []
        for item, studio in self.session.exec(query):
            if sport and sport.lower() not in item.sport.lower():
                continue
            if city and city.lower() != studio.city.lower():
                continue
            spots_left = item.capacity - item.spots_taken
            if spots_left <= 0:
                continue
            options.append(self._option(item, studio, spots_left, now))
        return sorted(options, key=lambda o: (o.date, o.start_time))

    def book(self, class_id: int, now: dt.datetime) -> Workout | None:
        """Take one spot in the class and add it to the schedule.

        Returns None if the class does not exist; raises ClassFull if no spot is left.
        """
        item = self.session.get(StudioClass, class_id)
        if item is None:
            return None
        if item.spots_taken >= item.capacity:
            raise ClassFull
        studio = self.session.get(Studio, item.studio_id)
        item.spots_taken += 1
        workout = Workout(
            sport=item.sport,
            date=next_date(item.weekday, item.start_time, now),
            start_time=item.start_time,
            duration_minutes=item.duration_minutes,
            intensity=item.intensity,
            notes=f"{studio.name}, {studio.address}, {studio.city}",
        )
        self.session.add(item)
        self.session.add(workout)
        self.session.commit()
        self.session.refresh(workout)
        return workout

    @staticmethod
    def _option(
        item: StudioClass, studio: Studio, spots_left: int, now: dt.datetime
    ) -> ClassOption:
        return ClassOption(
            class_id=item.id,
            studio=studio.name,
            city=studio.city,
            address=studio.address,
            sport=item.sport,
            day=DAYS[item.weekday],
            date=next_date(item.weekday, item.start_time, now),
            start_time=item.start_time,
            duration_minutes=item.duration_minutes,
            intensity=item.intensity,
            level=item.level,
            spots_left=spots_left,
        )
