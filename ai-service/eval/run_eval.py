"""AI evaluation: how well does the AI turn plain words into search filters?

Runs every case in eval/cases.json and compares each of the 6 filter fields
with the expected answer (a field that is not expected must be null).

  # against a running AI service (local, Docker or the deployed one):
  uv run python eval/run_eval.py --url http://localhost:8001
  # or directly with the model named in AI_MODEL (needs its key):
  uv run --env-file ../.env python eval/run_eval.py

Results are printed and saved in eval/results/ (Markdown and JSON).
"""

import argparse
import asyncio
import datetime as dt
import json
import os
import re
from pathlib import Path

import httpx

HERE = Path(__file__).parent
FIELDS = ["sport", "city", "weekday", "time_from", "time_to", "level"]


def load_cases(path: Path = HERE / "cases.json") -> tuple[dt.date, list[dict]]:
    data = json.loads(path.read_text(encoding="utf-8"))
    return dt.date.fromisoformat(data["today"]), data["cases"]


def normalize(field: str, value):
    """Compare like a person would: '19:30:00' == '19:30', 'tel aviv' == 'Tel Aviv'."""
    if value is None:
        return None
    if field in ("time_from", "time_to"):
        return str(value)[:5]
    if isinstance(value, str):
        return value.strip().lower()
    return value


def score_case(expected: dict, got: dict) -> dict[str, bool]:
    """For each field: True when the AI's answer matches (null when not expected)."""
    return {
        f: normalize(f, got.get(f)) == normalize(f, expected.get(f)) for f in FIELDS
    }


async def ask_service(url: str, text: str, today: dt.date) -> dict:
    async with httpx.AsyncClient(timeout=120) as client:
        r = await client.post(
            f"{url.rstrip('/')}/parse", json={"text": text, "today": today.isoformat()}
        )
        r.raise_for_status()
        return r.json()


async def ask_agent(text: str, today: dt.date) -> dict:
    from app.agent import Deps, parse_agent

    result = await parse_agent.run(text, deps=Deps(today=today))
    return result.output.model_dump(mode="json")


async def run(
    url: str | None, cases: list[dict], today: dt.date, pause: float = 0.0
) -> list[dict]:
    rows = []
    for i, case in enumerate(cases):
        if pause and i:
            await asyncio.sleep(pause)  # stay under free-plan rate limits
        try:
            got = await (
                ask_service(url, case["text"], today)
                if url
                else ask_agent(case["text"], today)
            )
            error = None
        except Exception as exc:  # noqa: BLE001 - any failure counts as wrong on every field
            got, error = {}, f"{type(exc).__name__}: {exc}"[:200]
        fields = score_case(case["expected"], got)
        rows.append({**case, "got": got, "fields": fields, "error": error})
    return rows


def summary(rows: list[dict]) -> dict:
    total = len(rows) * len(FIELDS)
    right = sum(sum(r["fields"].values()) for r in rows)
    exact = sum(all(r["fields"].values()) for r in rows)
    return {
        "cases": len(rows),
        "fully_correct": exact,
        "field_accuracy": round(right / total, 3) if total else 0.0,
        "errors": sum(r["error"] is not None for r in rows),
    }


def show(value) -> str:
    return (
        "-"
        if value is None
        else str(value)[:5]
        if re.fullmatch(r"\d\d:\d\d(:\d\d)?", str(value))
        else str(value)
    )


def to_markdown(rows: list[dict], stats: dict, label: str, today: dt.date) -> str:
    lines = [
        f"# AI evaluation: {label}",
        "",
        f"- Run: {dt.datetime.now():%Y-%m-%d %H:%M}; 'today' in the cases: {today} ({today:%A})",
        f"- **Fully correct: {stats['fully_correct']} / {stats['cases']}**; "  # noqa: ISC004
        f"field accuracy: **{stats['field_accuracy']:.0%}**; failed calls: {stats['errors']}",
        "",
        "| Case | Text | Result | Wrong fields (got -> expected) |",
        "|---|---|---|---|",
    ]
    for r in rows:
        wrong = [
            f"{f}: {show(r['got'].get(f))} -> {show(r['expected'].get(f))}"
            for f, ok in r["fields"].items()
            if not ok
        ]
        result = "error" if r["error"] else ("pass" if not wrong else "partial")
        detail = (r["error"] or "; ".join(wrong)).replace("\n", " ").replace("|", "/")
        lines.append(f"| {r['id']} | {r['text']} | {result} | {detail} |")
    return "\n".join(lines) + "\n"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--url", help="AI service address; default: call the agent directly"
    )
    parser.add_argument("--label", help="name for this run, e.g. the model")
    parser.add_argument("--no-save", action="store_true", help="print only")
    parser.add_argument(
        "--pause",
        type=float,
        default=5.0,
        help="seconds between requests (free Gemini allows only a few per minute)",
    )
    args = parser.parse_args()

    today, cases = load_cases()
    rows = asyncio.run(run(args.url, cases, today, args.pause))
    stats = summary(rows)
    label = args.label or os.getenv("AI_MODEL", "test")
    report = to_markdown(rows, stats, label, today)
    print(report)
    if not args.no_save:
        slug = re.sub(r"[^a-z0-9]+", "-", label.lower()).strip("-")
        stem = HERE / "results" / f"{dt.date.today()}-{slug}"
        stem.with_suffix(".md").write_text(report, encoding="utf-8")
        stem.with_suffix(".json").write_text(
            json.dumps(
                {"label": label, "summary": stats, "rows": rows},
                indent=2,
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )
        print(f"Saved {stem}.md and .json")


if __name__ == "__main__":
    main()
