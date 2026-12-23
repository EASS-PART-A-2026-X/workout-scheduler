import datetime as dt
import string

import streamlit as st

import api
import stats

st.set_page_config(page_title="Workout Scheduler", page_icon="🧘", layout="wide")
st.title("🧘 Workout Scheduler")
st.caption("Plan your Pilates week: add, edit and track your workouts.")

INTENSITIES = ["low", "medium", "high"]
INTENSITY_ICONS = {"low": "🟢", "medium": "🟡", "high": "🔴"}
SPORTS = ["Mat Pilates", "Reformer Pilates", "Power Pilates", "Stretch"]
CITIES = ["Tel Aviv", "Jerusalem", "Haifa"]
DAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
TIMES_OF_DAY = {
    "Morning": ("06:00", "12:00"),
    "Afternoon": ("12:00", "17:00"),
    "Evening": ("17:00", "22:00"),
}
ANY = "Any"

# Every ASCII punctuation mark, prefixed with a backslash.
MARKDOWN_ESCAPES = str.maketrans({c: "\\" + c for c in string.punctuation})


def plain(text: str) -> str:
    """Escape Markdown so user text is shown, not interpreted."""
    return text.translate(MARKDOWN_ESCAPES)


def notify(message: str) -> None:
    """Remember a success message, then rerun so lists show fresh data."""
    st.session_state["notice"] = message
    st.rerun()


def workout_fields(key: str, workout: api.Workout | None = None) -> dict:
    """Draw the workout inputs (inside a form) and return them as a request body."""
    w: dict = dict(workout) if workout else {}
    sport = st.text_input(
        "Sport",
        w.get("sport", ""),
        max_chars=50,
        placeholder="e.g. Pilates",
        required=True,  # checked in the browser; easy to bypass
        key=f"{key}-sport",
    )
    day = st.date_input(
        "Date",
        dt.date.fromisoformat(w["date"]) if "date" in w else dt.date.today(),
        key=f"{key}-date",
    )
    start = st.time_input(
        "Start time",
        dt.time.fromisoformat(w["start_time"]) if "start_time" in w else dt.time(18, 0),
        key=f"{key}-start",
    )
    duration = st.number_input(
        "Duration (minutes)",
        1,
        300,
        w.get("duration_minutes", 45),
        key=f"{key}-duration",
    )
    intensity = st.selectbox(
        "Intensity",
        INTENSITIES,
        INTENSITIES.index(w.get("intensity", "medium")),
        format_func=lambda level: f"{INTENSITY_ICONS[level]} {level}",
        key=f"{key}-intensity",
    )
    notes = st.text_input(
        "Notes (optional)", w.get("notes") or "", max_chars=200, key=f"{key}-notes"
    )
    return {
        "sport": sport,
        "date": day.isoformat(),
        "start_time": start.strftime("%H:%M"),
        "duration_minutes": duration,
        "intensity": intensity,
        "notes": notes or None,
    }


if notice := st.session_state.pop("notice", None):
    st.success(notice)

try:
    with st.spinner("Loading workouts..."):
        workouts = api.list_workouts()
except api.BackendError as exc:
    st.error(str(exc))
    st.stop()  # nothing else on this page works without the backend

now = stats.local_now()
upcoming = stats.next_workout(workouts, now)
total_col, week_col, next_col = st.columns(3)
total_col.metric("Total workouts", len(workouts), border=True)
week_col.metric(
    "Minutes this week", stats.minutes_this_week(workouts, now.date()), border=True
)
next_col.metric(
    "Next workout",
    stats.starts_at(upcoming).strftime("%a %d %b, %H:%M") if upcoming else "None yet",
    border=True,
)

browse, add, find = st.tabs(["Workouts", "Add a workout", "🔎 Find a class"])

with browse:
    if not workouts:
        st.info("No workouts yet. Add one in the 'Add a workout' tab.")
    for workout in sorted(workouts, key=lambda w: (w["date"], w["start_time"])):
        wid = workout["id"]
        sport = plain(workout["sport"])  # user text: show it, never interpret it
        icon = INTENSITY_ICONS.get(workout["intensity"], "")
        label = (
            f"{icon} {sport}: {workout['date']} at {workout['start_time'][:5]} "
            f"({workout['duration_minutes']} min, {workout['intensity']})"
        )
        with st.expander(label), st.form(f"edit-{wid}"):
            changes = workout_fields(f"edit-{wid}", workout)
            save_col, delete_col = st.columns(2)
            save = save_col.form_submit_button(
                "Save changes", key=f"save-{wid}", width="stretch"
            )
            delete = delete_col.form_submit_button(
                "Delete", key=f"delete-{wid}", width="stretch"
            )
            try:
                if save and not changes["sport"].strip():
                    st.warning("Give the workout a sport before saving.")
                elif save:
                    api.update_workout(wid, changes)
                    notify(f"Saved {plain(changes['sport'])} workout.")
                if delete:
                    api.delete_workout(wid)
                    notify(f"Deleted {sport} workout.")
            except api.BackendError as exc:
                st.error(str(exc))

with add, st.form("add"):
    new_workout = workout_fields("add")
    submitted = st.form_submit_button("Add workout", key="add-submit", width="stretch")
    # frontend check before any request
    if submitted and not new_workout["sport"].strip():
        st.warning("Give the workout a sport before saving.")
    elif submitted:
        try:
            created = api.create_workout(new_workout)
        except api.BackendError as exc:
            st.error(str(exc))
        else:
            notify(f"Added {plain(created['sport'])} workout.")


def understood(query: dict) -> str:
    """The AI's filters in words, so the user can check what it understood."""
    # Words come from the AI, so they are escaped; times are written by this page.
    parts = [plain(query[key]) for key in ("sport", "city") if query.get(key)]
    if query.get("weekday") is not None:
        parts.append(DAYS[query["weekday"]])
    if query.get("time_from") or query.get("time_to"):
        start = (query.get("time_from") or "")[:5] or "any time"
        end = (query.get("time_to") or "")[:5] or "any time"
        parts.append(f"{start}–{end}")
    if query.get("level"):
        parts.append(plain(query["level"]))
    return " · ".join(parts) or "any class"


def show_options(found: dict) -> None:
    """Draw each matching class as a card with a "Sign me up" button."""
    if found.get("query") is not None:
        st.caption(f"Understood: {understood(found['query'])}")
    if not found["options"]:
        st.info("No classes with free spots match. Try another day, time or city.")
    for option in found["options"]:
        with st.container(border=True):
            info, action = st.columns([4, 1])
            icon = INTENSITY_ICONS.get(option["intensity"], "")
            info.markdown(
                f"**{plain(option['studio'])}** · {plain(option['address'])}, "
                f"{plain(option['city'])}  \n"
                f"{icon} {plain(option['sport'])} · {option['day']} "
                f"{option['date']} at {option['start_time'][:5]} · "
                f"{option['duration_minutes']} min · {option['level']} · "
                f"{option['spots_left']} spots left"
            )
            if action.button(
                "Sign me up", key=f"book-{option['class_id']}", width="stretch"
            ):
                try:
                    workout = api.book_class(option["class_id"])
                except api.BackendError as exc:
                    st.error(str(exc))
                else:
                    st.session_state.pop("found", None)
                    notify(
                        f"Signed up for {plain(workout['sport'])} at "
                        f"{plain(option['studio'])} on {workout['date']} at "
                        f"{workout['start_time'][:5]}."
                    )


with find:
    st.write("Describe the class you want, and the assistant finds real classes.")
    with st.form("find"):
        request = st.text_input(
            "What are you looking for?",
            max_chars=500,
            placeholder="power pilates in tel aviv at 20:00",
            key="find-text",
        )
        asked = st.form_submit_button(
            "✨ Find classes", key="find-submit", width="stretch"
        )
    if asked and not request.strip():
        st.warning("Write what you are looking for first.")
    elif asked:
        try:
            with st.spinner("Asking the AI assistant..."):
                st.session_state["found"] = api.find_classes(request)
        except api.BackendError as exc:
            st.session_state.pop("found", None)
            st.error(str(exc))

    with st.expander("Or search with filters (no AI)"), st.form("filters"):
        sport_col, city_col = st.columns(2)
        day_col, time_col = st.columns(2)
        sport = sport_col.selectbox("Class", [ANY, *SPORTS], key="filter-sport")
        city = city_col.selectbox("City", [ANY, *CITIES], key="filter-city")
        day = day_col.selectbox("Day", [ANY, *DAYS], key="filter-day")
        time_of_day = time_col.selectbox(
            "Time", [ANY, *TIMES_OF_DAY], key="filter-time"
        )
        if st.form_submit_button("Search", key="filter-submit", width="stretch"):
            start, end = TIMES_OF_DAY.get(time_of_day, (None, None))
            filters = {
                "sport": None if sport == ANY else sport,
                "city": None if city == ANY else city,
                "weekday": None if day == ANY else DAYS.index(day),
                "time_from": start,
                "time_to": end,
            }
            try:
                options = api.search_classes(filters)
            except api.BackendError as exc:
                st.error(str(exc))
            else:
                st.session_state["found"] = {"query": None, "options": options}

    if found := st.session_state.get("found"):
        show_options(found)
