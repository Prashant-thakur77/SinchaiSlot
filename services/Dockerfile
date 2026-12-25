# One image for every Python service (api, drive simulator, edge simulator, proof runner).
FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 UV_LINK_MODE=copy UV_COMPILE_BYTECODE=1
# Two memory pools instead of one for every thread: with 40 visitors the API stays far below the 2 GB of the small server.
ENV MALLOC_ARENA_MAX=2
RUN apt-get update && apt-get install -y --no-install-recommends libgomp1 curl && rm -rf /var/lib/apt/lists/*
COPY --from=ghcr.io/astral-sh/uv:0.5.11 /uv /usr/local/bin/uv
WORKDIR /app
COPY pyproject.toml uv.lock README.md LICENSE ./
COPY packages ./packages
COPY services ./services
# Whole folders, not a list: a file that is forgotten here stops the server at its start (tests/test_server_image.py).
COPY docs/schneider/*.yaml ./docs/schneider/
COPY reports/*.json ./reports/

ENV UV_HTTP_TIMEOUT=300
RUN uv sync --frozen --no-dev
ENV PATH="/app/.venv/bin:$PATH"
# Train the sun forecast now (about a minute), so that the first start does not have to.
RUN python -c "from sinchai_sim.data import ensure_forecasts; ensure_forecasts()"
EXPOSE 8000
CMD ["uvicorn", "sinchai_api.main:app", "--host", "0.0.0.0", "--port", "8000", "--timeout-keep-alive", "150"]
