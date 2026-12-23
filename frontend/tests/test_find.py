"""The 'Find a class' tab, with a fake backend (respx)."""

import httpx
import pytest
import respx
from streamlit.testing.v1 import AppTest

from api import BACKEND_URL as BASE

APP = "../streamlit_app.py"

OPTION = {
    "class_id": 2,
    "studio": "Lavender Pilates Loft",
    "city": "Tel Aviv",
    "address": "12 Dizengoff St",
    "sport": "Power Pilates",
    "day": "Tuesday",
    "date": "2026-12-22",
    "start_time": "20:00:00",
    "duration_minutes": 50,
    "intensity": "high",
    "level": "all levels",
    "spots_left": 10,
}
FOUND = {
    "query": {
        "sport": "Power Pilates",
        "city": "Tel Aviv",
        "weekday": None,
        "time_from": "19:30:00",
        "time_to": "20:30:00",
        "level": None,
    },
    "options": [OPTION],
}
BOOKED = {
    "id": 7,
    "sport": "Power Pilates",
    "date": "2026-12-22",
    "start_time": "20:00:00",
    "duration_minutes": 50,
    "intensity": "high",
    "notes": "Lavender Pilates Loft, 12 Dizengoff St, Tel Aviv",
}


@pytest.fixture
def backend():
    with respx.mock(base_url=BASE, assert_all_called=False) as mock:
        mock.get("/workouts").mock(return_value=httpx.Response(200, json=[]))
        yield mock


def ask(backend, text: str = "power pilates in tel aviv at 20:00") -> AppTest:
    at = AppTest.from_file(APP, default_timeout=30).run()
    at.text_input(key="find-text").input(text)
    at.button(key="find-submit").click().run()
    return at


def page_text(at: AppTest) -> str:
    return " ".join(element.value for element in at.markdown)


def test_find_shows_what_the_ai_understood_and_the_classes(backend):
    backend.post("/classes/find").mock(return_value=httpx.Response(200, json=FOUND))
    at = ask(backend)
    assert not at.exception
    captions = [caption.value for caption in at.caption]
    assert "Understood: Power Pilates · Tel Aviv · 19:30–20:30" in captions
    assert "Lavender Pilates Loft" in page_text(at)
    assert at.button(key="book-2")


def test_sign_me_up_books_the_class_and_confirms(backend):
    backend.post("/classes/find").mock(return_value=httpx.Response(200, json=FOUND))
    book = backend.post("/classes/2/book").mock(
        return_value=httpx.Response(201, json=BOOKED)
    )
    at = ask(backend)
    at.button(key="book-2").click().run()
    assert book.called
    assert at.success[0].value == (
        "Signed up for Power Pilates at Lavender Pilates Loft on 2026-12-22 at 20:00."
    )


def test_a_full_class_shows_the_backends_message(backend):
    backend.post("/classes/find").mock(return_value=httpx.Response(200, json=FOUND))
    backend.post("/classes/2/book").mock(
        return_value=httpx.Response(409, json={"detail": "This class is full"})
    )
    at = ask(backend)
    at.button(key="book-2").click().run()
    assert at.error[0].value == "This class is full"


def test_ai_down_says_so_and_points_to_the_filters(backend):
    detail = "The AI assistant is not available right now. Use the filters instead."
    backend.post("/classes/find").mock(
        return_value=httpx.Response(503, json={"detail": detail})
    )
    at = ask(backend)
    assert not at.exception
    assert at.error[0].value == detail


def test_empty_request_is_stopped_before_any_call(backend):
    find = backend.post("/classes/find").mock(
        return_value=httpx.Response(200, json=FOUND)
    )
    at = ask(backend, "   ")
    assert "Write what you are looking for" in at.warning[0].value
    assert not find.called


def test_filters_search_without_ai(backend):
    search = backend.get("/classes/search").mock(
        return_value=httpx.Response(200, json=[OPTION])
    )
    at = AppTest.from_file(APP, default_timeout=30).run()
    at.selectbox(key="filter-sport").select("Power Pilates")
    at.selectbox(key="filter-city").select("Tel Aviv")
    at.selectbox(key="filter-day").select("Tuesday")
    at.selectbox(key="filter-time").select("Evening")
    at.button(key="filter-submit").click().run()
    params = dict(search.calls.last.request.url.params)
    assert params == {
        "sport": "Power Pilates",
        "city": "Tel Aviv",
        "weekday": "1",
        "time_from": "17:00",
        "time_to": "22:00",
    }
    assert "Lavender Pilates Loft" in page_text(at)
