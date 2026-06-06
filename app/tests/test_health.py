"""Smoke test: the app boots (lifespan runs, DB initializes) and /health responds."""

from __future__ import annotations

from fastapi.testclient import TestClient

from loanbot.main import app


def test_health_ok() -> None:
    with TestClient(app) as client:  # context manager runs startup/shutdown lifespan
        resp = client.get("/health")
    assert resp.status_code == 200
    assert resp.json()["status"] == "ok"
