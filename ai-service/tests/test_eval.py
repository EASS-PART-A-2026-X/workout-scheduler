"""The AI evaluation harness (eval/run_eval.py) and its dataset."""

import asyncio
import json
import sys
from pathlib import Path

import pytest
from pydantic_ai import ModelMessage, ModelResponse, ToolCallPart
from pydantic_ai.models.function import AgentInfo, FunctionModel

from app.agent import parse_agent
from app.schemas import ClassQuery

sys.path.insert(0, str(Path(__file__).parent.parent / "eval"))
import run_eval

TODAY, CASES = run_eval.load_cases()


def test_dataset_is_valid():
    assert len(CASES) >= 10
    assert len({c["id"] for c in CASES}) == len(CASES)
    for case in CASES:
        # Every expected answer is a valid ClassQuery with no unknown fields.
        assert set(case["expected"]) <= set(run_eval.FIELDS), case["id"]
        ClassQuery.model_validate(case["expected"])


def test_scoring_ignores_seconds_and_case_and_checks_nulls():
    expected = {"city": "Tel Aviv", "time_from": "19:30"}
    got = {"city": "tel aviv", "time_from": "19:30:00", "weekday": 2}
    fields = run_eval.score_case(expected, got)
    assert fields["city"] and fields["time_from"] and fields["level"]
    assert not fields["weekday"]  # an extra value nobody asked for is wrong


def answer_key() -> FunctionModel:
    """A fake model that knows every expected answer: it must score 100%."""
    by_text = {c["text"]: c["expected"] for c in CASES}

    def respond(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        text = messages[-1].parts[-1].content
        return ModelResponse(
            parts=[ToolCallPart(info.output_tools[0].name, json.dumps(by_text[text]))]
        )

    return FunctionModel(respond)


def test_a_perfect_model_scores_100_percent():
    with parse_agent.override(model=answer_key()):
        rows = asyncio.run(run_eval.run(None, CASES, TODAY))
    stats = run_eval.summary(rows)
    assert stats == {
        "cases": len(CASES),
        "fully_correct": len(CASES),
        "field_accuracy": 1.0,
        "errors": 0,
    }


def test_a_failing_call_counts_as_wrong_and_the_report_says_so():
    with pytest.MonkeyPatch.context() as mp:

        async def down(url, text, today):
            raise ConnectionError("AI service is down\nsecond line")

        mp.setattr(run_eval, "ask_service", down)
        rows = asyncio.run(run_eval.run("http://ai", CASES[:1], TODAY))
    report = run_eval.to_markdown(rows, run_eval.summary(rows), "down", TODAY)
    assert rows[0]["error"].startswith("ConnectionError")
    assert "| error |" in report
    assert "\nsecond line" not in report  # one table row per case
