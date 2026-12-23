"""The only place the backend talks to the AI service."""

import datetime as dt
import os

import httpx
from pydantic import ValidationError

from .models import ClassQuery

AI_SERVICE_URL = os.getenv("AI_SERVICE_URL", "http://localhost:8001")
# A local model can take a while on the first call.
TIMEOUT = httpx.Timeout(60.0, connect=3.0)


class AIUnavailable(Exception):
    """The AI service could not be reached or gave no usable answer."""


def parse_request(text: str, today: dt.date) -> ClassQuery:
    """Ask the AI service to turn the user's words into search filters."""
    try:
        response = httpx.post(
            f"{AI_SERVICE_URL}/parse",
            json={"text": text, "today": today.isoformat()},
            timeout=TIMEOUT,
        )
        response.raise_for_status()
        # Never trust the AI blindly: validate its answer with our own rules.
        return ClassQuery.model_validate(response.json())
    except (httpx.HTTPError, ValueError, ValidationError) as exc:
        raise AIUnavailable(str(exc)) from exc
