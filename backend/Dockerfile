FROM python:3.12-slim

COPY --from=ghcr.io/astral-sh/uv:0.13.5 /uv /usr/local/bin/uv

WORKDIR /app

COPY pyproject.toml uv.lock README.md ./
COPY src ./src

RUN uv sync --frozen --no-dev

RUN useradd --uid 10001 appuser && mkdir -p /app/data && chown appuser /app/data
USER appuser

EXPOSE 8000

# The hosting site may choose the port (PORT); locally it is 8000.
CMD ["sh", "-c", "exec /app/.venv/bin/fastapi run src/workout_scheduler/main.py --port ${PORT:-8000}"]
