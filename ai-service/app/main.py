from fastapi import FastAPI, HTTPException
from pydantic_ai.exceptions import AgentRunError

from app.agent import Deps, parse_agent
from app.schemas import ClassQuery, ParseRequest

app = FastAPI(title="Workout Scheduler AI service")


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/parse")
async def parse(body: ParseRequest) -> ClassQuery:
    """Turn a request like 'power pilates in tel aviv at 20:00' into filters."""
    try:
        result = await parse_agent.run(body.text, deps=Deps(today=body.today))
    except AgentRunError as exc:
        # The model was busy (e.g. a free-plan rate limit), failed, or kept
        # giving invalid answers: say so clearly instead of crashing with a 500.
        raise HTTPException(
            status_code=503,
            detail="The AI model did not give a usable answer. Try again in a moment.",
        ) from exc
    return result.output
