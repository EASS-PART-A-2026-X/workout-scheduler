"""The page in a real browser (Playwright). The backend is faked with page.route,
so these tests need no backend, AI service or database."""

import datetime as dt
import json
import socket
import threading
import time

import pytest
import uvicorn
from playwright.sync_api import Page, Route, expect

import server
from server import app

OPTION = {
    "class_id": 2,
    "studio": "Lavender Pilates Loft",
    "city": "Tel Aviv",
    "address": "12 Dizengoff St",
    "sport": "Power Pilates",
    "day": "Tuesday",
    "date": "2026-12-29",
    "start_time": "20:00:00",
    "duration_minutes": 50,
    "intensity": "high",
    "level": "all levels",
    "spots_left": 2,
}
QUERY = {
    "sport": "Power Pilates",
    "city": "Tel Aviv",
    "weekday": None,
    "time_from": "19:30:00",
    "time_to": "20:30:00",
    "level": None,
}
# Today, late in the evening: it shows in this week's calendar and as the next workout.
TODAY = dt.date.today().isoformat()
WORKOUT = {
    "id": 1,
    "sport": "Reformer Pilates",
    "date": TODAY,
    "start_time": "23:59:00",
    "duration_minutes": 50,
    "intensity": "medium",
    "notes": "Seaside Reformer, Tel Aviv",
}


@pytest.fixture(scope="session")
def base_url():
    """Start the real web server on a free port for the whole test session."""
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    server = uvicorn.Server(uvicorn.Config(app, port=port, log_level="warning"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    while not server.started:
        time.sleep(0.05)
    yield f"http://127.0.0.1:{port}"
    server.should_exit = True
    thread.join()


def reply(status: int, body) -> callable:
    def handler(route: Route):
        route.fulfill(
            status=status, content_type="application/json", body=json.dumps(body)
        )

    return handler


def fake_backend(page: Page, workouts=None) -> list:
    """Answer /api/workouts like the backend would; returns the requests seen."""
    page.route("https://tile.openstreetmap.org/**", lambda route: route.abort())
    seen = []

    def handler(route: Route):
        seen.append((route.request.method, route.request.post_data))
        if route.request.method == "GET":
            route.fulfill(
                content_type="application/json", body=json.dumps(workouts or [])
            )
        else:
            route.fulfill(
                status=201, content_type="application/json", body=json.dumps(WORKOUT)
            )

    page.route("**/api/workouts", handler)
    return seen


def test_landing_page_and_empty_schedule(page: Page, base_url):
    fake_backend(page)
    page.goto(base_url)
    expect(page.get_by_role("heading", name="Where's my Pilates?")).to_be_visible()
    expect(page.get_by_text("Nothing planned this week.")).to_be_visible()
    expect(page.locator("#banner")).to_be_hidden()


def test_schedule_and_summary_cards(page: Page, base_url):
    fake_backend(page, [WORKOUT])
    page.goto(base_url)
    expect(page.locator("#sched-list .cal-day.today")).to_contain_text(
        "23:59 Reformer Pilates"
    )
    expect(page.locator("#stat-total")).to_have_text("1")
    expect(page.locator("#stat-next")).to_contain_text("23:59")


def test_find_shows_what_the_ai_understood_and_real_classes(page: Page, base_url):
    fake_backend(page)
    page.route("**/api/classes/find", reply(200, {"query": QUERY, "options": [OPTION]}))
    page.goto(base_url)
    page.get_by_label("What class are you looking for?").fill(
        "power pilates in tel aviv at 20:00"
    )
    page.get_by_role("button", name="Find classes").click()
    expect(page.locator("#understood")).to_contain_text("Power Pilates")
    expect(page.locator("#understood")).to_contain_text("19:30–20:30")
    expect(page.locator(".card")).to_have_count(1)
    expect(page.locator(".card")).to_contain_text("Lavender Pilates Loft")
    expect(page.locator(".card .spots")).to_have_class("spots few")  # 2 spots left


def test_sign_me_up_books_and_confirms(page: Page, base_url):
    fake_backend(page)
    page.route("**/api/classes/find", reply(200, {"query": QUERY, "options": [OPTION]}))
    booked = {
        **WORKOUT,
        "sport": "Power Pilates",
        "date": "2026-12-29",
        "start_time": "20:00:00",
    }
    page.route("**/api/classes/2/book", reply(201, booked))
    page.goto(base_url)
    page.get_by_role("button", name="power pilates in tel aviv at 20:00").click()
    page.get_by_role("button", name="Sign me up").click()
    expect(page.locator("#toast")).to_contain_text(
        "You're signed up: Power Pilates at Lavender Pilates Loft"
    )
    expect(page.get_by_role("button", name="Signed up ✓")).to_be_disabled()


def test_full_class_shows_the_backends_message(page: Page, base_url):
    fake_backend(page)
    page.route("**/api/classes/find", reply(200, {"query": QUERY, "options": [OPTION]}))
    page.route("**/api/classes/2/book", reply(409, {"detail": "This class is full"}))
    page.goto(base_url)
    page.get_by_role("button", name="power pilates in tel aviv at 20:00").click()
    page.get_by_role("button", name="Sign me up").click()
    expect(page.locator("#toast")).to_have_text("This class is full")


def test_ai_down_explains_and_opens_the_filters(page: Page, base_url):
    fake_backend(page)
    detail = "The AI assistant is not available right now. Use the filters to search instead."
    page.route("**/api/classes/find", reply(503, {"detail": detail}))
    page.goto(base_url)
    page.get_by_role("button", name="reformer tomorrow morning in haifa").click()
    expect(page.locator("#ask-note")).to_have_text(detail)
    expect(page.locator("#filters")).to_be_visible()


def test_filters_search_without_ai(page: Page, base_url):
    fake_backend(page)
    urls = []

    def search(route: Route):
        urls.append(route.request.url)
        route.fulfill(content_type="application/json", body=json.dumps([OPTION]))

    page.route("**/api/classes/search*", search)
    page.goto(base_url)
    page.get_by_role("button", name="Prefer filters? Search without AI").click()
    page.locator("#f-city").select_option("Tel Aviv")
    page.locator("#f-day").select_option("Tuesday")
    page.locator("#f-time").select_option("Evening")
    page.get_by_role("button", name="Search", exact=True).click()
    expect(page.locator(".card")).to_have_count(1)
    assert "city=Tel+Aviv" in urls[-1]
    assert "weekday=1" in urls[-1]
    assert "time_from=17%3A00" in urls[-1]


def test_backend_down_shows_a_banner(page: Page, base_url):
    page.route(
        "**/api/workouts",
        reply(503, {"detail": "Cannot reach the backend. Start it and try again."}),
    )
    page.goto(base_url)
    expect(page.locator("#banner")).to_be_visible()
    expect(page.locator("#banner-text")).to_have_text(
        "Cannot reach the backend. Start it and try again."
    )


def test_add_workout_checks_the_sport_before_sending(page: Page, base_url):
    seen = fake_backend(page)
    page.goto(base_url)
    page.locator("#add").click()
    page.locator("#e-sport").fill("   ")
    page.get_by_role("button", name="Save").click()
    expect(page.locator("#e-error")).to_have_text("Give the workout a sport.")
    assert [method for method, _ in seen] == ["GET"]  # nothing was sent


def test_add_workout_shows_the_backends_422_in_words(page: Page, base_url):
    fake_backend(page)
    detail = [
        {
            "loc": ["body", "duration_minutes"],
            "msg": "Input should be less than or equal to 300",
        }
    ]
    page.route(
        "**/api/workouts",
        lambda r: (
            r.fallback()
            if r.request.method == "GET"
            else reply(422, {"detail": detail})(r)
        ),
    )
    page.goto(base_url)
    page.locator("#add").click()
    page.locator("#e-sport").fill("Pilates")
    page.get_by_role("button", name="Save").click()
    expect(page.locator("#e-error")).to_have_text(
        "Please fix: duration_minutes: Input should be less than or equal to 300"
    )


def test_add_workout_sends_the_exact_json(page: Page, base_url):
    seen = fake_backend(page)
    page.goto(base_url)
    page.locator("#add").click()
    page.locator("#e-sport").fill("Mat Pilates")
    page.locator("#e-date").fill("2030-01-10")
    page.locator("#e-time").fill("18:30")
    page.locator("#e-minutes").fill("45")
    page.locator("#e-notes").fill("Bring a towel")
    page.get_by_role("button", name="Save").click()
    expect(page.locator("#toast")).to_have_text("Added Mat Pilates.")
    posts = [json.loads(body) for method, body in seen if method == "POST"]
    assert posts == [
        {
            "sport": "Mat Pilates",
            "date": "2030-01-10",
            "start_time": "18:30",
            "duration_minutes": 45,
            "intensity": "medium",
            "notes": "Bring a towel",
        }
    ]


def test_class_type_cards_ask_the_ai(page: Page, base_url):
    fake_backend(page)
    asked = []

    def find(route: Route):
        asked.append(json.loads(route.request.post_data)["text"])
        route.fulfill(
            content_type="application/json",
            body=json.dumps({"query": QUERY, "options": [OPTION]}),
        )

    page.route("**/api/classes/find", find)
    page.goto(base_url)
    page.get_by_role("button", name="Reformer Pilates The sliding carriage").click()
    expect(page.locator(".card")).to_have_count(1)
    assert asked == ["reformer pilates this week"]


def test_city_cards_search_that_city_without_ai(page: Page, base_url):
    fake_backend(page)
    urls = []

    def search(route: Route):
        urls.append(route.request.url)
        route.fulfill(content_type="application/json", body=json.dumps([OPTION]))

    page.route("**/api/classes/search*", search)
    page.goto(base_url)
    page.get_by_role("button", name="Haifa On the Carmel").click()
    expect(page.locator("#understood")).to_contain_text("Haifa")
    assert "city=Haifa" in urls[-1]


def test_full_soon_classes_say_filling_fast(page: Page, base_url):
    fake_backend(page)
    page.route("**/api/classes/find", reply(200, {"query": QUERY, "options": [OPTION]}))
    page.goto(base_url)
    page.get_by_role("button", name="power pilates in tel aviv at 20:00").click()
    expect(page.locator(".card .badge-fast")).to_have_text(
        "Filling fast"
    )  # 2 spots left


def test_calendar_moves_between_weeks_and_opens_the_editor(page: Page, base_url):
    fake_backend(page, [WORKOUT])
    page.goto(base_url)
    expect(page.locator("#week-label")).to_contain_text("This week")
    page.get_by_role("button", name="Next week").click()
    expect(page.locator("#sched-list")).to_contain_text("Nothing planned this week.")
    page.get_by_role("button", name="Back to this week").click()
    page.locator(".cal-item").click()
    expect(page.locator("#editor-title")).to_have_text("Edit workout")
    expect(page.locator("#e-sport")).to_have_value("Reformer Pilates")


def test_map_shows_every_studio_and_a_pin_opens_its_classes(page: Page, base_url):
    fake_backend(page)
    other = {**OPTION, "class_id": 3, "studio": "Seaside Reformer"}
    page.route("**/api/classes/search*", reply(200, [OPTION, other]))
    page.goto(base_url)
    expect(page.locator(".leaflet-marker-icon")).to_have_count(12)
    # Like a visitor: zoom to Tel Aviv first (its pins overlap at country zoom).
    page.locator('.city[data-city="Tel Aviv"]').click()
    page.wait_for_timeout(1500)  # the map's fly-to animation
    page.locator('.leaflet-marker-icon[title="Lavender Pilates Loft"]').click()
    page.get_by_role("button", name="See classes").click()
    expect(page.locator("#results-title")).to_have_text(
        "Classes at Lavender Pilates Loft"
    )
    expect(page.locator(".card")).to_have_count(1)  # only that studio's class


# A stand-in for the PostHog library: it records events instead of sending them.
FAKE_POSTHOG = """
window.sentEvents = [];
window.posthog = {
  init(key, options) { window.posthogInit = { key, options }; },
  capture(event, properties) { window.sentEvents.push({ event, properties }); },
};
"""


def test_analytics_sends_product_events_but_never_typed_text(
    page: Page, base_url, monkeypatch
):
    monkeypatch.setattr(server, "POSTHOG_KEY", "phc_test")
    fake_backend(page)
    page.route(
        "**/vendor/posthog/array.js",
        lambda route: route.fulfill(content_type="text/javascript", body=FAKE_POSTHOG),
    )
    page.route("**/api/classes/find", reply(200, {"query": QUERY, "options": [OPTION]}))
    page.route("**/api/classes/2/book", reply(201, {**WORKOUT, "id": 7}))
    page.goto(base_url)
    page.wait_for_function("window.posthogInit !== undefined")
    init = page.evaluate("window.posthogInit")
    assert init["key"] == "phc_test"
    assert init["options"]["autocapture"] is False
    assert init["options"]["disable_session_recording"] is True

    secret = "my private words at 20:00 near my home"
    page.get_by_label("What class are you looking for?").fill(secret)
    page.get_by_role("button", name="Find classes").click()
    page.get_by_role("button", name="Sign me up").click()
    expect(page.get_by_text("You're signed up")).to_be_visible()

    events = page.evaluate("window.sentEvents")
    names = [e["event"] for e in events]
    assert names == ["class_search", "class_booked"]
    assert events[0]["properties"]["method"] == "ai"
    assert events[0]["properties"]["sport"] == "Power Pilates"
    assert events[0]["properties"]["results"] == 1
    assert secret not in json.dumps(events)


def test_no_analytics_without_a_key(page: Page, base_url, monkeypatch):
    monkeypatch.setattr(server, "POSTHOG_KEY", "")
    fake_backend(page)
    loaded = []
    page.route("**/vendor/posthog/**", lambda route: (loaded.append(1), route.abort()))
    page.goto(base_url)
    page.get_by_role("button", name="power pilates in tel aviv at 20:00").wait_for()
    assert loaded == []
