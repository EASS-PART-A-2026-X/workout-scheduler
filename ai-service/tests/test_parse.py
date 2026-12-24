import datetime as dt
import json

from pydantic_ai import ModelMessage, ModelResponse, ToolCallPart, capture_run_messages
from pydantic_ai.exceptions import ModelHTTPError
from pydantic_ai.models.function import AgentInfo, FunctionModel
from pydantic_ai.models.test import TestModel

from app.agent import Deps, parse_agent

# Thursday 26 November 2026
TODAY = "2026-11-26"
TODAY_DATE = dt.date(2026, 11, 26)

POWER_TLV_20 = {
    "sport": "Power Pilates",
    "city": "Tel Aviv",
    "weekday": None,
    "time_from": "19:30:00",
    "time_to": "20:30:00",
    "level": None,
}


def scripted_model(outputs: list[dict]) -> FunctionModel:
    """A fake model that returns each output in turn."""
    replies = iter(outputs)

    def respond(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        output_tool = info.output_tools[0].name  # the structured-output "tool"
        return ModelResponse(
            parts=[ToolCallPart(output_tool, json.dumps(next(replies)))]
        )

    return FunctionModel(respond)


def test_health(client):
    assert client.get("/health").json() == {"status": "ok"}


def test_parse_happy_path(client):
    with parse_agent.override(model=TestModel(custom_output_args=POWER_TLV_20)):
        r = client.post(
            "/parse",
            json={"text": "power pilates in tel aviv at 20:00", "today": TODAY},
        )
    assert r.status_code == 200
    assert r.json() == POWER_TLV_20


def test_request_validation_is_422(client):
    bodies = (
        {"text": "", "today": TODAY},
        {"text": "   ", "today": TODAY},
        {"text": "x" * 501, "today": TODAY},
        {"text": "pilates"},  # today is missing
        {"text": "pilates", "today": TODAY, "extra": 1},
    )
    for body in bodies:
        assert client.post("/parse", json=body).status_code == 422, body


def test_reversed_times_make_the_model_retry(client):
    backwards = {**POWER_TLV_20, "time_from": "21:00:00", "time_to": "19:00:00"}
    with parse_agent.override(model=scripted_model([backwards, POWER_TLV_20])):
        r = client.post("/parse", json={"text": "power pilates", "today": TODAY})
    assert r.status_code == 200
    assert r.json()["time_from"] == "19:30:00"


def test_the_model_is_told_todays_date():
    with capture_run_messages() as messages, parse_agent.override(model=TestModel()):
        parse_agent.run_sync("pilates tomorrow", deps=Deps(today=TODAY_DATE))
    instructions = messages[0].instructions
    assert "Thursday 2026-11-26" in instructions
    assert "tomorrow is weekday 4" in instructions


def test_default_testmodel_output_is_schema_valid():
    with parse_agent.override(model=TestModel()):
        result = parse_agent.run_sync("anything", deps=Deps(today=TODAY_DATE))
    assert result.output.weekday is None or 0 <= result.output.weekday <= 6


def test_model_failure_is_a_clear_503_not_a_crash(client):
    def broken(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        raise ModelHTTPError(status_code=429, model_name="gemini", body="rate limit")

    with parse_agent.override(model=FunctionModel(broken)):
        r = client.post("/parse", json={"text": "pilates", "today": TODAY})
    assert r.status_code == 503
    assert "Try again" in r.json()["detail"]


def test_a_model_that_never_gets_it_right_is_a_503(client):
    reversed_times = {**POWER_TLV_20, "time_from": "21:00:00", "time_to": "20:00:00"}
    with parse_agent.override(model=scripted_model([reversed_times] * 5)):
        r = client.post("/parse", json={"text": "pilates", "today": TODAY})
    assert r.status_code == 503


def test_instructions_say_a_time_alone_is_not_today():
    # Added after the AI evaluation found these two mistakes (eval/results/).
    with capture_run_messages() as messages, parse_agent.override(model=TestModel()):
        parse_agent.run_sync("pilates at 20:00", deps=Deps(today=TODAY_DATE))
    text = messages[0].instructions
    assert "a time alone ('at 20:00') does not mean today" in text
    assert "never guess a level" in text


def test_a_weekday_or_level_nobody_asked_for_is_dropped(client):
    # What the deployed model really answered in the evaluation (baseline).
    invented = {**POWER_TLV_20, "weekday": 3, "level": "beginner"}
    with parse_agent.override(model=scripted_model([invented])):
        r = client.post(
            "/parse",
            json={"text": "power pilates in tel aviv at 20:00", "today": TODAY},
        )
    assert r.json() == POWER_TLV_20


def test_a_weekday_and_level_the_user_asked_for_are_kept(client):
    asked = {**POWER_TLV_20, "weekday": 4, "level": "beginner"}
    with parse_agent.override(model=scripted_model([asked])):
        r = client.post(
            "/parse",
            json={"text": "easy power pilates tomorrow at 20:00", "today": TODAY},
        )
    assert r.json()["weekday"] == 4
    assert r.json()["level"] == "beginner"


def test_hebrew_day_words_count():
    from app.agent import DAY_WORDS, LEVEL_WORDS

    assert DAY_WORDS.search("פילאטיס מחר בבוקר")
    assert LEVEL_WORDS.search("שיעור למתחילים")
    assert not DAY_WORDS.search("power pilates in tel aviv at 20:00")
    assert not LEVEL_WORDS.search("power pilates in tel aviv at 20:00")
