"""Demo data: invented Pilates studios and their weekly classes.

These studios do not exist. They let the app be tried without real schedules.
The catalog is loaded once, when the studio table is empty.
"""

import datetime as dt

from sqlmodel import Session, select

from .models import Studio, StudioClass

MON, TUE, WED, THU, FRI, SAT, SUN = range(7)

# (name, city, address, [(weekday, start, sport, minutes, intensity, level, spots)])
# One class per line, like a timetable, so the formatter leaves it alone.
# fmt: off
STUDIOS = [
    ("Lavender Pilates Loft", "Tel Aviv", "12 Dizengoff St", [
        (SUN, "08:00", "Mat Pilates", 50, "low", "beginner", 12),
        (TUE, "20:00", "Power Pilates", 50, "high", "all levels", 10),
        (WED, "19:00", "Reformer Pilates", 50, "medium", "all levels", 8),
        (THU, "20:00", "Power Pilates", 45, "high", "advanced", 10),
        (FRI, "09:00", "Stretch", 45, "low", "all levels", 15),
    ]),
    ("Core & Flow Studio", "Tel Aviv", "45 Ibn Gabirol St", [
        (SUN, "19:30", "Reformer Pilates", 50, "medium", "beginner", 6),
        (MON, "07:00", "Mat Pilates", 45, "medium", "all levels", 14),
        (TUE, "19:45", "Power Pilates", 50, "high", "all levels", 10),
        (WED, "12:00", "Stretch", 40, "low", "all levels", 12),
        (THU, "18:30", "Reformer Pilates", 50, "medium", "advanced", 6),
    ]),
    ("Seaside Reformer", "Tel Aviv", "3 Herbert Samuel Promenade", [
        (MON, "18:00", "Reformer Pilates", 50, "medium", "all levels", 8),
        (TUE, "20:30", "Power Pilates", 45, "high", "advanced", 8),
        (WED, "08:00", "Reformer Pilates", 50, "low", "beginner", 8),
        (THU, "20:00", "Stretch", 45, "low", "all levels", 12),
        (SAT, "10:00", "Mat Pilates", 60, "medium", "all levels", 15),
    ]),
    ("Balance Point Pilates", "Tel Aviv", "88 Rothschild Blvd", [
        (SUN, "18:00", "Power Pilates", 45, "high", "all levels", 12),
        (MON, "20:00", "Mat Pilates", 50, "medium", "beginner", 14),
        (WED, "20:00", "Power Pilates", 50, "high", "all levels", 12),
        (THU, "07:30", "Reformer Pilates", 50, "medium", "all levels", 6),
        (FRI, "08:30", "Mat Pilates", 45, "low", "all levels", 14),
    ]),
    ("Jerusalem Stone Pilates", "Jerusalem", "20 Emek Refaim St", [
        (SUN, "09:00", "Mat Pilates", 50, "low", "beginner", 12),
        (MON, "19:00", "Reformer Pilates", 50, "medium", "all levels", 8),
        (TUE, "18:00", "Power Pilates", 45, "high", "all levels", 10),
        (WED, "20:00", "Stretch", 45, "low", "all levels", 12),
        (THU, "19:30", "Power Pilates", 50, "high", "advanced", 10),
    ]),
    ("Golden Light Studio", "Jerusalem", "7 Ben Yehuda St", [
        (SUN, "20:00", "Power Pilates", 50, "high", "all levels", 10),
        (TUE, "08:00", "Reformer Pilates", 50, "medium", "beginner", 6),
        (WED, "18:30", "Mat Pilates", 50, "medium", "all levels", 14),
        (THU, "12:00", "Stretch", 40, "low", "all levels", 12),
        (FRI, "09:30", "Reformer Pilates", 50, "medium", "all levels", 6),
    ]),
    ("Old City Core", "Jerusalem", "15 King David St", [
        (MON, "07:30", "Power Pilates", 45, "high", "advanced", 8),
        (MON, "20:00", "Reformer Pilates", 50, "medium", "all levels", 8),
        (WED, "19:00", "Power Pilates", 50, "high", "all levels", 10),
        (THU, "18:00", "Mat Pilates", 50, "low", "beginner", 12),
        (SUN, "17:30", "Stretch", 45, "low", "all levels", 12),
    ]),
    ("Mount Scopus Movement", "Jerusalem", "2 Churchill Blvd", [
        (SUN, "12:30", "Mat Pilates", 45, "medium", "all levels", 15),
        (TUE, "20:00", "Reformer Pilates", 50, "medium", "advanced", 6),
        (WED, "07:00", "Power Pilates", 45, "high", "all levels", 10),
        (THU, "20:30", "Stretch", 45, "low", "all levels", 12),
        (SAT, "19:00", "Power Pilates", 50, "high", "all levels", 10),
    ]),
    ("Carmel Core Studio", "Haifa", "40 Moriah Blvd", [
        (SUN, "19:00", "Reformer Pilates", 50, "medium", "all levels", 8),
        (MON, "20:00", "Power Pilates", 50, "high", "all levels", 10),
        (TUE, "09:00", "Mat Pilates", 50, "low", "beginner", 14),
        (WED, "18:00", "Stretch", 45, "low", "all levels", 12),
        (THU, "20:00", "Power Pilates", 45, "high", "advanced", 10),
    ]),
    ("Bay View Pilates", "Haifa", "9 Ben Gurion Blvd", [
        (MON, "08:00", "Reformer Pilates", 50, "medium", "beginner", 6),
        (TUE, "19:00", "Power Pilates", 50, "high", "all levels", 12),
        (WED, "20:00", "Mat Pilates", 50, "medium", "all levels", 14),
        (THU, "07:30", "Stretch", 40, "low", "all levels", 12),
        (FRI, "10:00", "Reformer Pilates", 50, "medium", "all levels", 6),
    ]),
    ("Hadar Movement Lab", "Haifa", "31 Herzl St", [
        (SUN, "07:00", "Power Pilates", 45, "high", "all levels", 10),
        (MON, "18:30", "Mat Pilates", 50, "medium", "all levels", 14),
        (WED, "19:30", "Reformer Pilates", 50, "medium", "advanced", 6),
        (THU, "19:00", "Mat Pilates", 50, "low", "beginner", 14),
        (SAT, "09:00", "Stretch", 60, "low", "all levels", 15),
    ]),
    ("Technion Flow", "Haifa", "5 Einstein St", [
        (SUN, "20:30", "Stretch", 45, "low", "all levels", 12),
        (TUE, "20:00", "Power Pilates", 45, "high", "all levels", 10),
        (WED, "12:30", "Mat Pilates", 45, "medium", "all levels", 14),
        (THU, "18:00", "Reformer Pilates", 50, "medium", "beginner", 6),
        (FRI, "08:00", "Power Pilates", 50, "high", "advanced", 8),
    ]),
]
# fmt: on


def seed_if_empty(session: Session) -> bool:
    """Load the demo catalog once. Returns True if it was loaded now."""
    if session.exec(select(Studio)).first() is not None:
        return False
    for name, city, address, classes in STUDIOS:
        studio = Studio(name=name, city=city, address=address)
        session.add(studio)
        session.flush()  # gives the studio its id
        for weekday, start, sport, minutes, intensity, level, spots in classes:
            session.add(
                StudioClass.model_validate(
                    {
                        "studio_id": studio.id,
                        "sport": sport,
                        "weekday": weekday,
                        "start_time": dt.time.fromisoformat(start),
                        "duration_minutes": minutes,
                        "intensity": intensity,
                        "level": level,
                        "capacity": spots,
                    }
                )
            )
    session.commit()
    return True
