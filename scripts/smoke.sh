#!/usr/bin/env bash
# Checks the running Docker Compose stack from the outside, like a user would.
# Usage: docker compose up --build -d --wait && ./scripts/smoke.sh
set -euo pipefail

WEB="${WEB_URL:-http://localhost:5173}"
pass() { echo "PASS  $1"; }
fail() { echo "FAIL  $1"; exit 1; }
status() { curl -s -o /dev/null -w "%{http_code}" "$@"; }

# 1. The website is served
curl -sf "$WEB/" | grep -q "Where's my Pilates?" && pass "website page is served" || fail "website page"

# 2. The website reaches the backend, and the backend has its demo catalog
count=$(curl -sf "$WEB/api/classes/search?city=Haifa" | grep -o '"class_id"' | wc -l)
[ "$count" -gt 0 ] && pass "backend answers through the website ($count Haifa classes)" || fail "class search"

# 3. Create a workout (saved in the database)
code=$(status -X POST "$WEB/api/workouts" -H 'content-type: application/json' \
  -d '{"sport":"Smoke Test Pilates","date":"2030-01-01","start_time":"09:00","duration_minutes":30,"intensity":"low"}')
[ "$code" = 201 ] && pass "workout created (201)" || fail "create workout got $code"

# 4. Bad input is refused with a clear 422
code=$(status -X POST "$WEB/api/workouts" -H 'content-type: application/json' -d '{"sport":""}')
[ "$code" = 422 ] && pass "bad workout refused (422)" || fail "bad workout got $code"

# 5. The AI service is reached through the backend
code=$(status -X POST "$WEB/api/classes/find" -H 'content-type: application/json' -d '{"text":"reformer in haifa"}')
[ "$code" = 200 ] && pass "AI search works (200)" || fail "AI search got $code"

# 6. Data survives a restart of the backend
docker compose restart backend >/dev/null 2>&1
for _ in $(seq 1 30); do curl -sf "$WEB/api/health" >/dev/null && break; sleep 1; done
curl -sf "$WEB/api/workouts" | grep -q "Smoke Test Pilates" && pass "workout still there after backend restart" || fail "data lost on restart"

# 7. If the AI service is down, the AI search says so (503) but the rest keeps working
docker compose stop ai-service >/dev/null 2>&1
code=$(status -X POST "$WEB/api/classes/find" -H 'content-type: application/json' -d '{"text":"pilates"}')
[ "$code" = 503 ] && pass "AI down -> 503 with a clear message" || fail "AI down got $code"
curl -sf "$WEB/api/workouts" >/dev/null && pass "schedule still works while the AI is down" || fail "schedule broken without AI"
docker compose start ai-service >/dev/null 2>&1

echo "All smoke checks passed."
