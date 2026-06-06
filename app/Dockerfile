# Build/run the FastAPI app with uv.
FROM python:3.12-slim

# uv binary from the official image (pinned-ish: track a stable line).
COPY --from=ghcr.io/astral-sh/uv:0.11 /uv /uvx /bin/

ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    PYTHONUNBUFFERED=1

WORKDIR /app

# 1) Install dependencies first (cached unless pyproject/lock change).
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project

# 2) Copy source and install the project itself.
COPY src ./src
RUN uv sync --frozen --no-dev

# Run as non-root.
RUN useradd --create-home appuser && chown -R appuser /app
USER appuser

EXPOSE 8000

# --no-sync: don't re-resolve at container start; just run the prepared venv.
CMD ["uv", "run", "--no-sync", "uvicorn", "loanbot.main:app", "--host", "0.0.0.0", "--port", "8000"]
