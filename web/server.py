"""The web frontend's server.

It serves the page (static/) and passes every /api/... request on to the
backend, so the browser talks to one address only. It never touches the
database or the AI service: only the backend does.
"""

import json
import os
from pathlib import Path

import httpx
from fastapi import FastAPI, Request, Response
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

BACKEND_URL = os.getenv("BACKEND_URL", "http://localhost:8000").rstrip("/")
# Finding a class can wait for the AI model, so allow a long read.
TIMEOUT = httpx.Timeout(70.0, connect=3.0)
STATIC = Path(__file__).parent / "static"
# Only the backend's own paths may be reached through the proxy.
ALLOWED = ("workouts", "classes", "health")
# Product analytics (PostHog). Off when POSTHOG_KEY is empty, e.g. in tests and CI.
# The project key is public by design: PostHog keys can only send events.
POSTHOG_KEY = os.getenv("POSTHOG_KEY", "").strip()
POSTHOG_HOST = os.getenv("POSTHOG_HOST", "https://eu.i.posthog.com").rstrip("/")

app = FastAPI(title="Workout Scheduler web", docs_url=None, redoc_url=None)


@app.get("/healthz")
def healthz() -> dict[str, str]:
    """The web server itself is up (it does not check the backend)."""
    return {"status": "ok"}


@app.get("/config.js")
def config_js() -> Response:
    """Settings the page needs at start-up, as a small script."""
    settings = {"posthogKey": POSTHOG_KEY, "posthogHost": POSTHOG_HOST}
    return Response(
        f"window.APP_CONFIG = {json.dumps(settings)};\n",
        media_type="text/javascript",
        headers={"cache-control": "no-store"},
    )


@app.api_route("/api/{path:path}", methods=["GET", "POST", "PUT", "DELETE"])
async def proxy(path: str, request: Request) -> Response:
    if path.split("/")[0] not in ALLOWED:
        return JSONResponse({"detail": "Not found"}, status_code=404)
    try:
        async with httpx.AsyncClient(timeout=TIMEOUT) as client:
            upstream = await client.request(
                request.method,
                f"{BACKEND_URL}/{path}",
                params=request.query_params,
                content=await request.body(),
                headers={"content-type": request.headers.get("content-type", "")},
            )
    except (httpx.ConnectError, httpx.ConnectTimeout):
        return JSONResponse(
            {"detail": "Cannot reach the backend. Start it and try again."},
            status_code=503,
        )
    except httpx.TransportError:
        return JSONResponse(
            {
                "detail": "The backend did not answer in time. If you were saving, "
                "your change may have been saved: reload and check."
            },
            status_code=504,
        )
    return Response(
        content=upstream.content,
        status_code=upstream.status_code,
        media_type=upstream.headers.get("content-type"),
    )


# Last, so /api and /healthz win: everything else is the page and its files.
app.mount("/", StaticFiles(directory=STATIC, html=True), name="static")
