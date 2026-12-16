from fastapi import FastAPI

from app.agent import Deps, parse_agent
from app.schemas import ClassQuery, ParseRequest

app = FastAPI(title="Workout Scheduler AI service")


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/parse")
async def parse(body: ParseRequest) -> ClassQuery:
    """Turn a request like 'power pilates in tel aviv at 20:00' into filters."""
    result = await parse_agent.run(body.text, deps=Deps(today=body.today))
    return result.output
