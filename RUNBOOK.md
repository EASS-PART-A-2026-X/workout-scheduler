# Runbook: Where's my Pilates?

How to start, check, fix and release the product. Every command runs from the repository root in a terminal (Ubuntu/WSL on my machine).

## 1. What runs where

| Service | Folder | Local (Docker Compose) | Live (Render) | Health check |
|---|---|---|---|---|
| Website | `web/` | http://localhost:5173 | https://wheres-my-pilates.onrender.com | `/healthz` |
| Backend API | `backend/` | http://localhost:8000/docs | https://wheres-my-pilates-api-adit.onrender.com | `/health` |
| AI service | `ai-service/` | http://localhost:8001/docs | https://wheres-my-pilates-ai-adit.onrender.com | `/health` |
| Database | - | SQLite in the `backend-data` volume | Render PostgreSQL `wheres-my-pilates-db` | - |

The browser talks only to the website; the website passes `/api/...` to the backend; only the backend talks to the AI service and the database.

**Secrets:** `GOOGLE_API_KEY` (Gemini) and `POSTHOG_KEY` live in the git-ignored `.env` locally and in each Render service's Environment page. They are never committed. `.env.example` lists every setting.

## 2. Start and stop (local)

```bash
cp .env.example .env              # first time only, then fill in the keys
docker compose up --build -d --wait
docker compose ps                 # all three: Up (healthy)
```
Stop (data is kept): `docker compose down`. Without a `.env`, the AI uses the offline test model, so everything still starts.

## 3. Check that it works

```bash
./scripts/smoke.sh
```
8 checks from the outside: the page, a search through the backend, create (201), bad input (422), the AI search (200), data kept after a backend restart, AI down -> 503, and the schedule still working while the AI is down. CI runs the same script on every push.

Quick checks by hand:
```bash
curl -s localhost:5173/healthz
curl -s localhost:5173/api/health
curl -s localhost:5173/config.js        # PostHog key and host the page uses
```

## 4. Logs

- Local: `docker compose logs -f backend` (or `web`, `ai-service`); add `--since 10m` for recent lines.
- Live: Render dashboard -> the service -> **Logs**.
- Usage: PostHog -> **Activity** shows `class_search`, `class_booked`, `workout_created` and page views.

## 5. When something goes wrong

| What you see | Likely cause | What to do |
|---|---|---|
| The page does not open from Windows at `localhost:5173` | WSL networking | Open `http://<address>:5173` with the address from `hostname -I` |
| `docker compose up` says a port is already allocated | An old server (or old stack) still runs | Stop it with Ctrl+C in its terminal, or `docker compose down`, then start again |
| Red bar "Cannot reach the backend" (503) | The backend is down | `docker compose ps`; `docker compose logs backend`; `docker compose restart backend` |
| "The backend did not answer in time" (504) | A slow or lost reply | Reload the page: a save may have worked already |
| AI search says to try again or use filters (503) | The AI service is down, the Gemini key is wrong, or the free Gemini limit was hit | The filter search and the schedule still work. Check `docker compose logs ai-service`, check `GOOGLE_API_KEY`, wait a minute |
| The AI understands requests wrongly | Model behaviour changed | Run the evaluation (`ai-service/eval/README.md`) and compare with the saved results |
| Live site takes about a minute to open | Render's free plan sleeps after 15 minutes | Wait; it wakes up by itself. The first AI search may take a little longer |
| Live AI search always fails | `AI_SERVICE_URL` (backend) or `GOOGLE_API_KEY` (AI service) is wrong on Render | Fix it on the service's Environment page; Render restarts it |
| Live data is gone or the backend cannot start | The free Render PostgreSQL expired (30 days) | Create a new database (Render or Neon), put its URL in the backend's `DATABASE_URL`, redeploy. Tables and the demo catalog are created by themselves |
| No events in PostHog | No key, wrong region, or an ad blocker | Check `/config.js`; `POSTHOG_HOST` must match the region (US or EU); try without the ad blocker |
| CI is red | A test, a style check or the smoke test failed | Open the failed job on GitHub Actions and run the same command in that folder locally (`uv run ruff check .`, `uv run pytest`) |
| A key was shown in public (screenshot, chat, commit) | Leak | Delete it and create a new one (Google AI Studio or PostHog), then update `.env` and Render |

## 6. Data

- **Where:** locally, SQLite at `/app/data/app.db` inside the `backend-data` volume; live, Render PostgreSQL.
- **First start:** the backend creates the tables and loads the invented demo catalog (12 studios, 60 classes) once. Later starts keep everything.
- **Backup (local):** `docker compose cp backend:/app/data/app.db ./backup-app.db`
- **Restore (local):** copy the file back, give it to the app's user (the backend does not run as root), and restart:
  ```bash
  docker compose cp ./backup-app.db backend:/app/data/app.db
  docker compose exec -u root backend chown appuser /app/data/app.db
  docker compose restart backend
  ```
- **Reset (local):** `docker compose down -v` deletes the volume; the next start loads a fresh catalog.
- **Live backup:** `pg_dump "<External Database URL>" > backup.sql`, with the URL from Render -> `wheres-my-pilates-db` -> **Connect**.

## 7. Deploy, roll back, release

- **Deploy:** push to `main` and wait for CI to be green. The repository belongs to the class organization, so Render does not deploy by itself: in the Render dashboard, open each changed service -> **Manual Deploy** -> **Deploy latest commit**.
- **Check:** open the live site, then the three health URLs in section 1.
- **Roll back:** Render dashboard -> the service -> **Events** -> an earlier successful deploy -> **Rollback**.
- **Release:** when everything is green, tag it:
  ```bash
  git tag -a v1.0.0 -m "EX3 final release"
  git push origin v1.0.0
  ```
  CI runs again on the tag; the release is done when that run is green.

## 8. Live demo (about 5 minutes)

1. **The product (1 min):** open the live site. Show the homepage, the class types, the studio map and "Your week".
2. **AI search (1 min):** type "power pilates in tel aviv at 20:00". Point at "Understood:" (the filters the AI produced) and the real classes. Click **Sign me up**; the class appears in the calendar.
3. **Failure handling (1 min):** locally, `docker compose stop ai-service`, search again: a clear message, and the filters and schedule still work. `docker compose start ai-service`.
4. **Quality (1 min):** the green CI run on GitHub (tests, PostgreSQL job, smoke test), and the AI evaluation results (10/12 -> 11/12 and what changed).
5. **Analytics (30 s):** PostHog Activity with the events from step 2.
6. **Architecture (30 s):** the three services and the database (section 1), Docker Compose locally and Render live.
