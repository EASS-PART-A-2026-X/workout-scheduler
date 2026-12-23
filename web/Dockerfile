FROM python:3.12-slim

COPY --from=ghcr.io/astral-sh/uv:0.13.5 /uv /usr/local/bin/uv

WORKDIR /app

COPY pyproject.toml uv.lock README.md ./
RUN uv sync --frozen --no-dev --no-install-project

COPY server.py ./
COPY static ./static

RUN useradd --uid 10001 appuser
USER appuser

EXPOSE 5173

# The hosting site may choose the port (PORT); locally it is 5173.
CMD ["sh", "-c", "exec /app/.venv/bin/fastapi run server.py --port ${PORT:-5173}"]
