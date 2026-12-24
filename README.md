# Workout Scheduler

[![CI](https://github.com/EASS-PART-A-2026-X/workout-scheduler/actions/workflows/ci.yml/badge.svg)](https://github.com/EASS-PART-A-2026-X/workout-scheduler/actions/workflows/ci.yml)

**Live:** https://wheres-my-pilates.onrender.com · **Demo video:** [watch (2 min)](https://drive.google.com/file/d/1JX58NUg1Ym97nagceuVRbqPDvppBnELC/view) · **Runbook:** [RUNBOOK.md](RUNBOOK.md) · **AI evaluation:** [ai-service/eval](ai-service/eval/README.md)

A REST API for scheduling workouts (for example, Pilates classes).
Built with **FastAPI**, **Pydantic** and **SQLModel**. Workouts are stored in a **SQLite** database, so they survive a restart.

## Features
- Create, list, view, update and delete workouts (CRUD)
- Data validation:
  - `sport` must be 1–50 characters
  - `duration_minutes` must be between 1 and 300
  - `intensity` must be `low`, `medium` or `high`
  - `notes` is optional (max 200 characters)
- Persistent storage in SQLite (`data/app.db`)

## Endpoints

| Method | Path | Description | Success code |
|---|---|---|---|
| GET | `/workouts` | List all workouts | 200 |
| GET | `/workouts/{id}` | Get one workout | 200 (404 if not found) |
| POST | `/workouts` | Create a workout | 201 (422 if invalid) |
| PUT | `/workouts/{id}` | Update a workout | 200 (404 if not found, 422 if invalid) |
| DELETE | `/workouts/{id}` | Delete a workout | 204 (404 if not found) |
| GET | `/health` | Health check | 200 |
| GET | `/classes/search` | Find demo-catalog classes with free spots (filters: `sport`, `city`, `weekday` 0=Mon, `time_from`, `time_to`, `level`) | 200 (422 if a filter is invalid) |
| POST | `/classes/{id}/book` | Take a spot in a class and add it to the schedule | 201 (404 if not found, 409 if full) |
| POST | `/classes/find` | Understand a request in plain words (through the AI service), then search the catalog | 200 (422 if empty, 503 if the AI service is unavailable) |

### Example workout
```json
{
  "sport": "Pilates",
  "date": "2026-11-05",
  "start_time": "18:30",
  "duration_minutes": 45,
  "intensity": "medium",
  "notes": "Reformer class"
}
```

## Find a class with AI (EX3)

Three application services work together:

```
Browser -> Web frontend (5173) -> FastAPI backend (8000) -> AI service (8001)
                                        |
                                     SQLite (only the backend reads and writes it)
```

1. On the website you write, for example, *power pilates in tel aviv at 20:00*.
2. The backend sends the text and today's date to the **AI service** (`ai-service/`, FastAPI + Pydantic AI). The AI only **proposes** search filters: sport, city, weekday, time range, level.
3. The backend **validates** those filters with its own rules (for example, a weekday must be 0–6) and searches its own catalog, so it can only return classes that exist and still have free spots.
4. The page shows what the AI understood and each matching class. **Sign me up** takes a spot and adds the class to your workouts.

If the AI service is down, `/classes/find` answers 503 with a clear message, and the **"Or search with filters (no AI)"** form and the rest of the app keep working.

The AI service never touches the database. Its tests use Pydantic AI's built-in fake models (`TestModel`, `FunctionModel`), so they need no key, no network and cost nothing.

### Demo studio catalog

For EX3 the app helps you find a Pilates class and sign up for it. The studios and classes are **invented demo data** (approved by the instructor): 12 studios in Tel Aviv, Jerusalem and Haifa, with 60 weekly classes (Mat Pilates, Reformer Pilates, Power Pilates, Stretch), each with a limited number of spots. They live in `backend/src/workout_scheduler/seed.py` and are loaded into the database automatically the first time the backend starts.

Booking a class takes one spot and adds the class to your workouts. Registration happens inside this app only, not at a real studio.

Example: Power Pilates in Tel Aviv between 19:30 and 20:30:
```bash
curl "http://127.0.0.1:8000/classes/search?sport=power%20pilates&city=tel%20aviv&time_from=19:30&time_to=20:30"
```

## Web frontend (EX3)

The product's website, **Where's my Pilates?**, lives in `web/`: a boutique-style homepage with an AI search box, "How it works", class types and studio cities (each one starts a search), class cards with **Sign me up**, summary cards, and **My schedule** (add, edit and delete workouts in a dialog). It is plain HTML, CSS and JavaScript, served by a small FastAPI server (`web/server.py`) that also passes every `/api/...` request on to the backend. The browser therefore talks to one address only, and the page never reaches the database or the AI service.

Inside the page, every request goes through `web/static/api.js`; a test checks that no other file calls `fetch`.

It also has a **studio map** (Leaflet with OpenStreetMap; the library is included in `web/static/vendor/leaflet/`, and pins come from `web/static/studios.json`, approximate locations of the demo studios), a **weekly calendar** for your workouts (click a workout to edit it), a "Filling fast" badge when a class has 3 spots or fewer, and gentle fade-in animations (off when the system asks for reduced motion).

### Images
The page works without photos: it shows its own illustrations and colours. To use photos, put JPG files with these names in `web/static/img/`, and the page picks them up by itself:

| File | Where it appears | Shape |
|---|---|---|
| `hero.jpg` | First screen, inside the arch | portrait, about 4:5 |
| `mat.jpg`, `reformer.jpg`, `power.jpg`, `stretch.jpg` | Class type cards | landscape, about 4:3 |
| `tel-aviv.jpg`, `jerusalem.jpg`, `haifa.jpg` | City cards | landscape, about 3:2 |

Keep each file under about 300 KB. The current images were AI-generated with Google AI Studio, then resized; the footer says so.

### Run the website
Start the AI service and the backend (see below), then, from `web/`:
```bash
uv sync
uv run uvicorn server:app --reload --port 5173
```
Open http://127.0.0.1:5173.

| Setting | Default | Meaning |
|---|---|---|
| `BACKEND_URL` | `http://localhost:8000` | Where the web server sends `/api/...` requests |

**WSL tip:** if the Windows browser cannot open the page, add `--host 0.0.0.0` and open `http://<output of hostname -I>:5173`. Only port 5173 is needed, because the browser never calls the backend directly.

### Test the website
From `web/`:
```bash
uv run playwright install --with-deps chromium   # once
uv run pytest -v
```
`tests/test_server.py` checks the server and its `/api` pass-through (backend down gives a clear 503, a lost reply gives 504, only the backend's own paths are reachable). `tests/test_ui.py` opens the page in a real browser with a faked backend: landing page, empty schedule, schedule and summary cards, Find a class, Sign me up, a full class, AI down (the filters open), filter search, backend down banner, and the add-workout checks and 422 messages, the class-type and city cards, the "Filling fast" badge, the calendar's week navigation and editing, and the map (12 pins; a pin's "See classes" shows only that studio).

The Streamlit frontend in `frontend/` is the EX2 version, kept until the final release.

## Requirements
- Python 3.12
- [uv](https://docs.astral.sh/uv/)
- Docker (optional, for running in a container)

## Setup
The repository has two parts: `backend/` (the API) and `frontend/` (the browser page, see [Frontend (EX2)](#frontend-ex2)).

```bash
git clone https://github.com/EASS-PART-A-2026-X/workout-scheduler.git
cd workout-scheduler/backend
uv sync
```

## Configuration
| Setting | Default | Meaning |
|---|---|---|
| `DATABASE_URL` | `sqlite:///./data/app.db` | Where the database is stored |
| `AI_SERVICE_URL` | `http://localhost:8001` | Where the backend finds the AI service |
| `TIMEZONE` | `Asia/Jerusalem` | Local time zone for class dates, also on a server running in UTC |

See `backend/.env.example`. The `data/` folder (inside `backend/`) is created automatically on startup and is not committed to Git.

## Run the AI service
From `ai-service/`:
```bash
uv sync
uv run fastapi dev --port 8001
```
With `AI_MODEL` unset it uses Pydantic AI's fake `TestModel` (no key, no cost; its answers are placeholders).

**Real model (free):** Google Gemini through the `google:` route.
1. Get a free API key at Google AI Studio ("Get API key").
2. In the repository root, copy `.env.example` to `.env` and paste the key into `GOOGLE_API_KEY`. `.env` is git-ignored.
3. Start the service with the settings file, from `ai-service/`:
   ```bash
   uv run --env-file ../.env fastapi dev --port 8001
   ```

The model id is set in `.env` (`AI_MODEL=google:gemini-3.5-flash-lite`). Model ids are retired over time: check Google's model and deprecation pages before relying on one. A free local model also works: `AI_MODEL=ollama:qwen2.5:7b` with `OLLAMA_BASE_URL=http://localhost:11434/v1`.

Tests, from `ai-service/`:
```bash
uv run pytest -v
```

## Run locally
From `backend/`:
```bash
uv run fastapi dev src/workout_scheduler/main.py
```
Open http://127.0.0.1:8000/docs to try the API.

**Restart check:** create a workout, stop the server (Ctrl+C), start it again, and `GET /workouts` still returns it.

## Test
From `backend/`:
```bash
uv run pytest -v
```
The tests use a separate in-memory database, so they never touch `data/app.db`. `test_workout_survives_restart` checks that data is still there after a restart.

## Run everything with Docker Compose (EX3)
One command starts the three services: **web** (5173) -> **backend** (8000) -> **ai-service** (8001).
```bash
docker compose up --build -d --wait
```
Open http://localhost:5173 (on WSL, if the Windows browser cannot reach it, use the address from `hostname -I`).

- **AI model:** read from the git-ignored `.env` next to `compose.yaml` (`AI_MODEL`, `GOOGLE_API_KEY`). Without it, `AI_MODEL=test` is used, which works offline with no key.
- **Persistent data:** the backend database lives in the named volume `backend-data`. The demo catalog is loaded once, on the first start. Workouts and bookings survive `docker compose restart` and `docker compose down` / `up`. Only `docker compose down -v` deletes them.
- **Health:** every service has a Docker health check, and the web service starts only after the backend is healthy.
- **Failure handling:** if the AI service stops, AI search answers 503 with a clear message, and everything else keeps working.

Check the running stack from the outside (8 checks, including a restart and the AI being down):
```bash
./scripts/smoke.sh
```
Stop it:
```bash
docker compose down
```

## AI evaluation
`ai-service/eval/` holds a small evaluation dataset (12 requests with the correct filters), a script that scores the AI field by field, and the saved results. Baseline with the deployed Gemini model: **10 / 12 fully correct**. The mistakes it found (an invented weekday and level, a crash) led to fixes: a rule in code that drops fields the user did not ask for, and a clear 503 instead of a crash. Final run: **11 / 12 fully correct**; the twelfth call got a clear 503 from the free model. Details and how to run it: [ai-service/eval/README.md](ai-service/eval/README.md).

## Deploy (Render, free)
**Live site:** https://wheres-my-pilates.onrender.com

`render.yaml` is a Render Blueprint. It creates everything on Render's free plan, in Frankfurt:

| Render service | What it runs | Settings |
|---|---|---|
| `wheres-my-pilates` (web) | `web/` | `BACKEND_URL`, `POSTHOG_KEY` (secret, asked once), `POSTHOG_HOST` |
| `wheres-my-pilates-api-adit` (web) | `backend/` | `DATABASE_URL` from the database, `AI_SERVICE_URL`, `TIMEZONE` |
| `wheres-my-pilates-ai-adit` (web) | `ai-service/` | `AI_MODEL`, `GOOGLE_API_KEY` (secret, asked once) |
| `wheres-my-pilates-db` | PostgreSQL | Free database |

**Deploy:** on [render.com](https://render.com), sign in with GitHub, choose **New -> Blueprint**, pick this repository, fill in `GOOGLE_API_KEY` and `POSTHOG_KEY`, then **Apply**. After that, every push to `main` deploys again.

- **Data:** on Render the backend uses PostgreSQL (`DATABASE_URL`), because a free service's own disk is erased when it restarts. Locally and in Docker Compose it uses SQLite. `backend/src/workout_scheduler/db.py` accepts both; CI runs the backend tests on PostgreSQL too.
- **Secrets:** the two keys are typed into Render once and never stored in Git.
- **Ports:** each Dockerfile listens on `$PORT` when the host sets it, otherwise on its usual port.
- **Free-plan limits:** a service sleeps after 15 minutes without visits; the first visit after that takes about a minute (the first AI search can take a little longer, because the AI service wakes up too). Render's free PostgreSQL expires 30 days after it is created; before then, upgrade it or point `DATABASE_URL` at another free PostgreSQL (for example Neon).
- **If a service gets a different address:** Render adds a few letters to a name that is already taken. Then copy the real address from the Render dashboard into `AI_SERVICE_URL` (backend) or `BACKEND_URL` (web), and save.

## Product analytics (PostHog)
The website sends a few product events to [PostHog](https://posthog.com), so we can see how the product is used:

| Event | When | Properties |
|---|---|---|
| `$pageview` | The page opens | (PostHog's own) |
| `class_search` | Any search shows results | `method` (ai, filters, city), `from` (search_box, example, class_card, city_card, map_pin, filters), the filters (sport, city, weekday, times, level), `results` |
| `search_failed` | The AI search fails | `status` (for example 503 when the AI service is down) |
| `class_booked` / `booking_failed` | "Sign me up" | `sport`, `studio` / `status` |
| `workout_created` / `workout_updated` / `workout_deleted` | The workout editor | `sport`, `intensity` |

- **Privacy:** what people type is never sent, only the filters the AI produced. No autocapture and no session recordings.
- **Off by default:** analytics runs only when `POSTHOG_KEY` is set (in `.env` for Docker Compose, or in the hosting settings). Tests and CI run without it.
- **How:** `web/server.py` serves `/config.js` with the key and host; `web/static/analytics.js` is the only file that talks to PostHog, and it loads the PostHog library from `web/static/vendor/posthog/` (Apache-2.0) only when a key is set.
- **Tests:** a browser test checks that a search and a booking send `class_search` and `class_booked`, that the typed text is not in any event, and that the library is not even loaded without a key.

## Continuous integration (CI)
`.github/workflows/ci.yml` runs on every push to `main`, on every pull request, and on version tags such as `v1.0.0`:
1. **test** (4 jobs in parallel: backend, ai-service, frontend, web): `ruff check`, `ruff format --check`, then `pytest` (the web job also installs Chromium for the Playwright UI tests).
   Plus **test (backend on PostgreSQL)**: the backend tests with a PostgreSQL service container, like the deployed site.
2. **docker compose smoke test**: builds the three images, starts them with `docker compose up --wait`, runs `scripts/smoke.sh`, prints the logs if anything failed, then removes everything.

No secrets are needed: CI uses the offline test model (`AI_MODEL=test`). The badge at the top of this README shows the latest result.

## Run only the backend with Docker
From the repository root:
```bash
docker build -t workout-scheduler backend
docker run -d --name backend -p 8000:8000 -v workout-data:/app/data workout-scheduler
```
Open http://127.0.0.1:8000/health — it should return `{"status": "ok"}`.

The named volume `workout-data` keeps the database when the container is replaced:
```bash
docker rm -f backend
docker run -d --name backend -p 8000:8000 -v workout-data:/app/data workout-scheduler
```
The container runs as a non-root user (`appuser`, uid 10001).

## Try the API with examples.http
`backend/examples.http` contains ready-made requests for every endpoint, including invalid input (422) and a missing workout (404).
Install the **REST Client** extension in VS Code, start the API, open `backend/examples.http`, and click **Send Request** above each request.

## Frontend (EX2)

A browser page built with **Streamlit** in `frontend/`. It lists, adds, edits and deletes workouts through the backend API.

```
Browser -> Streamlit frontend (port 8501) -> FastAPI backend (port 8000) -> SQLite
```

All HTTP calls live in `frontend/api.py`; the page (`frontend/streamlit_app.py`) never talks to the database directly.

At the top, three summary cards show the total number of workouts, the planned minutes this week (Monday to Sunday) and the next upcoming workout. Each workout shows its intensity as a color: 🟢 low, 🟡 medium, 🔴 high. The numbers come from `frontend/stats.py`, which has its own tests.

### Run the frontend
Use two terminals.

Terminal 1, the backend:
```bash
cd backend
uv run fastapi dev src/workout_scheduler/main.py
```

Terminal 2, the frontend:
```bash
cd frontend
uv sync
uv run streamlit run streamlit_app.py
```
Open http://127.0.0.1:8501.

| Setting | Default | Meaning |
|---|---|---|
| `BACKEND_URL` | `http://localhost:8000` | Where the frontend sends its requests |

**WSL tip:** if the Windows browser cannot open the page, start the backend with `--host 0.0.0.0` and the frontend with `--server.address 0.0.0.0`, then open `http://<output of hostname -I>:8501`. Stop both servers when you are done.

### Test the frontend
From `frontend/`:
```bash
uv run pytest -v
```
These tests use Streamlit's `AppTest` with a fake backend (`respx`), so no server is needed. They cover the empty list, a stopped backend, a 422 shown in words, a lost reply after a save, a missing workout, the exact JSON sent on create, and that the page only reaches the backend through `api.py`.

One real-browser flow (add, reload, delete) needs both servers running:
```bash
uv run playwright install --with-deps chromium   # once
uv run pytest e2e --base-url http://127.0.0.1:8501
```

Style checks:
```bash
uv run ruff check . && uv run ruff format --check .
```

### Manual checks
| Situation | What the page shows |
|---|---|
| No workouts yet | "No workouts yet. Add one in the 'Add a workout' tab." |
| Empty sport | "Give the workout a sport before saving." (no request is sent) |
| Duration over 300 (from the API) | "Please fix: duration_minutes: Input should be less than or equal to 300" |
| Backend stopped | "Cannot reach the backend at http://localhost:8000. Start it (uv run fastapi dev src/workout_scheduler/main.py in backend/) and reload the page." |
| After restarting the backend | Reloading the page shows the list again |

## Project structure
```
backend/
├── src/workout_scheduler/
│   ├── models.py       # SQLModel/Pydantic models and validation
│   ├── db.py           # Database connection (SQLite or PostgreSQL via DATABASE_URL) and table creation
│   ├── repository.py   # CRUD operations on the database
│   ├── catalog.py      # Class search and booking
│   ├── seed.py         # Invented demo studios and classes, loaded once
│   ├── ai_client.py    # Calls the AI service and validates its answer
│   └── main.py         # FastAPI app and endpoints
├── tests/
│   ├── test_workouts.py  # API tests with pytest (including a restart test)
│   ├── test_classes.py   # Catalog loading, search and booking
│   ├── test_find.py      # Find a class: AI filters, AI down, invalid AI answers
│   └── test_db.py        # SQLite and PostgreSQL settings; PostgreSQL round trips (CI)
├── Dockerfile          # Container image for the API
├── .env.example        # Example configuration
└── examples.http       # Ready-made requests (REST Client)
web/
├── Dockerfile        # Container image for the website
├── server.py         # Serves the page, passes /api/... to the backend
├── static/           # index.html, styles.css, app.js, api.js (the only file that calls fetch)
│   ├── studios.json  # Map pins for the demo studios
│   ├── img/          # Optional photos (see "Images")
│   ├── analytics.js  # PostHog events (the only file that talks to PostHog)
│   └── vendor/       # Leaflet map library (BSD-2-Clause) and PostHog library (Apache-2.0)
└── tests/            # Server tests and real-browser UI tests (Playwright)
frontend/             # EX2 Streamlit version
├── api.py            # Every HTTP call to the backend
├── streamlit_app.py  # The Streamlit page
├── stats.py          # Summary numbers for the cards (pure functions)
├── tests/            # AppTest tests (including Find a class) and the import-boundary test
└── e2e/              # One real-browser test (Playwright)
.github/workflows/ci.yml  # CI: lint, tests and the Docker Compose smoke test
render.yaml           # Free deployment on Render (Blueprint): 3 services + PostgreSQL
RUNBOOK.md            # Start, check, troubleshoot, back up, deploy and demo
compose.yaml          # Runs web + backend + ai-service together, with a data volume and health checks
scripts/smoke.sh      # Checks the running stack from the outside
ai-service/
├── Dockerfile        # Container image for the AI service
├── app/schemas.py    # Request and ClassQuery contract
├── app/agent.py      # Pydantic AI agent: plain words -> search filters
├── app/main.py       # FastAPI app: POST /parse (503 when the model fails)
├── eval/             # AI evaluation: dataset, scoring script, results
└── tests/            # Tests with fake models, no key or network
```

## AI use
- **Tool:** Claude (Anthropic), used as a tutor.
- **Help received:** environment setup (WSL, uv, Python 3.12, Git, Docker), explanations of FastAPI, Pydantic, SQLModel and pytest, suggested code for the models, database, repository, endpoints, tests and Dockerfile, and help debugging a `main` naming conflict and Docker permissions in WSL.
- **Checks I ran:** `uv run pytest -v` (11 passed); every endpoint by hand in `/docs` (201, 200, 204, 404, 422); a workout still exists after restarting the server locally, and after replacing the Docker container with the same volume; `docker exec backend id` shows `appuser`.
- **EX2 frontend:** Claude suggested the Streamlit page, `api.py`, the tests and the README sections, following the course's Lecture 4 and 5 patterns. I ran the page in my browser and checked add, edit (persists after reload), delete, and the message shown when the backend is stopped; I ran `uv run pytest` in `frontend/`.
- **EX3 website:** Claude suggested the web frontend (page, styles, illustration, server and tests) after I chose to replace Streamlit with a custom website. I ran it with the real backend and the real Gemini model and signed up for a class in the browser.
- **EX3 AI feature:** Claude suggested the demo catalog, the AI service, the backend's AI client and the Find a class tab. I checked the tests in all three folders and tried search, Find a class and Sign me up in the browser. I tried six requests with the real Gemini model by hand before the evaluation script existed (5 of 6 fully correct).
- **EX3 product work:** Claude suggested the Docker Compose setup and `scripts/smoke.sh`, the GitHub Actions CI (including the PostgreSQL job), the PostHog events, the Render Blueprint and the PostgreSQL support, the AI evaluation (dataset, script, and the rule in code it led to) and this runbook. I ran `./scripts/smoke.sh` on my machine (8 of 8 passed), saw CI turn green on GitHub (the first run was red: ruff was missing in the backend, fixed), saw my events in PostHog Activity, created the Render Blueprint and deployed the AI service again after each fix, and opened the live site.
- **Images:** the eight photos on the website were generated by me with Google AI Studio from prompts Claude wrote; the page footer says they are AI-generated.
- **What I decided:** the product idea (Find a class), the fake catalog and in-app sign-up (approved by the lecturer), replacing Streamlit with a custom website, the "Where's my Pilates?" name and boutique style, and the images.

## Open-source evidence

| Student | Repository | License | Stars (checked) | PR | Summary | Merge evidence |
|---|---|---|---|---|---|---|
| adi tavakoli (@adit265) | [tldr-pages/tldr](https://github.com/tldr-pages/tldr) | [LICENSE.md](https://github.com/tldr-pages/tldr/blob/main/LICENSE.md) | 64.2K (16 Nov 2026) | [#25280](https://github.com/tldr-pages/tldr/pull/25280) | Added a Hebrew translation of the `mkdir` page | Merged 24 Nov 2026 into `main`: [eda0a97](https://github.com/tldr-pages/tldr/commit/eda0a971) |
| adi tavakoli (@adit265) | [tldr-pages/tldr](https://github.com/tldr-pages/tldr) | [LICENSE.md](https://github.com/tldr-pages/tldr/blob/main/LICENSE.md) | 64.2K (16 Nov 2026) | [#25281](https://github.com/tldr-pages/tldr/pull/25281) | Added a Hebrew translation of the `rmdir` page | Merged 17 Nov 2026 into `main`: [a120e1e](https://github.com/tldr-pages/tldr/commit/a120e1eb) |
| adi tavakoli (@adit265) | [tldr-pages/tldr](https://github.com/tldr-pages/tldr) | [LICENSE.md](https://github.com/tldr-pages/tldr/blob/main/LICENSE.md) | 64.2K (16 Nov 2026) | [#25282](https://github.com/tldr-pages/tldr/pull/25282) | Added a Hebrew translation of the `clear` page | Merged 17 Nov 2026 into `main`: [72c9ff0](https://github.com/tldr-pages/tldr/commit/72c9ff0a) |
