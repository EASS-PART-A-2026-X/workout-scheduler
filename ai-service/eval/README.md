# AI evaluation

How well does the AI turn plain words into search filters?

- **Dataset:** `cases.json`, 12 requests with the correct filters. "Today" is fixed (Wednesday 2026-12-23), so "today" and "tomorrow" always mean the same day. A field that is not in `expected` must be null, so an invented value counts as a mistake.
- **What it covers:** exact times, morning/afternoon/evening, today/tomorrow/a weekday, levels ("easy" means beginner), a sport we do not have (yoga), a Hebrew request, and a prompt-injection attempt.
- **Score:** every case is checked on the 6 fields (sport, city, weekday, time_from, time_to, level). "Fully correct" means all 6 are right. A failed call counts as wrong on every field.
- **Tests:** `tests/test_eval.py` checks the dataset and the scoring with fake models (no key, runs in CI).

## Run it
```bash
# against a running AI service (local, Docker, or the deployed one)
uv run python eval/run_eval.py --url http://localhost:8001 --label "my run"
# or call the model in AI_MODEL directly (needs GOOGLE_API_KEY in ../.env)
uv run --env-file ../.env python eval/run_eval.py
```
Each run is saved in `results/` as Markdown and JSON.

## Results
| Date | Model | Fully correct | Field accuracy | Notes |
|---|---|---|---|---|
| 2026-12-23 | gemini-3.5-flash-lite (by hand, 6 requests) | 5 / 6 | - | "at 20:00" also set today's weekday |
| 2026-12-23 | gemini-3.5-flash-lite, deployed ([baseline](results/2026-12-23-baseline.md)) | 10 / 12 | 93% | Same "today" mistake plus an invented level; one call failed with a 500 |
| 2026-12-24 | same, with clearer instructions only | 7 / 12 | 76% | The "at 20:00" mistake stayed; 4 calls failed because the 12 requests were sent with no pause (free-plan limit) |
| 2026-12-24 | same, with the rule in code and a 5 s pause ([final](results/2026-12-24-final.md)) | **11 / 12** | 92% | All answers correct; 1 call got a clear 503 from the model (the hardest case, all 6 fields; it passes when repeated, but not every time) |

**What we changed after the baseline:**
1. The instructions now say that a time alone does not mean today, and never to guess a level. This alone did not fix it (second row).
2. So a **rule in code** (`keep_only_what_was_asked` in `app/agent.py`) now drops a weekday or a level when the user's words (English or Hebrew) do not mention one. Tests use the exact wrong answer the model gave.
3. When the model fails, the AI service answers **503** with a clear message instead of a 500.
4. The script waits 5 seconds between requests (`--pause`), so a run stays under the free Gemini rate limit.

**Still open:** the free Gemini model sometimes gives no usable answer for the longest request. Users then see "try again" and the filter search, which needs no AI. The field accuracy counts a failed call as 6 wrong fields, so it is lower than the share of correct answers.
