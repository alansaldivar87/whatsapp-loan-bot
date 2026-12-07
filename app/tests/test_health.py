"""Health probe tests: structured response for both ok and degraded paths."""

from __future__ import annotations

from unittest.mock import AsyncMock, patch

from fastapi.testclient import TestClient

from loanbot.evolution_client import EvolutionClient
from loanbot.main import app


def test_health_all_ok() -> None:
    with patch.object(EvolutionClient, "is_connected", new_callable=AsyncMock) as mock_state:
        mock_state.return_value = True
        with TestClient(app) as client:  # context manager runs startup/shutdown lifespan
            resp = client.get("/health")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "ok"
    assert body["db"] is True
    assert body["wa"] is True
    assert body["provider"] == "evolution"  # tests run with the legacy default
    assert "version" in body


def test_health_wa_down_returns_degraded() -> None:
    with patch.object(EvolutionClient, "is_connected", new_callable=AsyncMock) as mock_state:
        mock_state.return_value = False
        with TestClient(app) as client:
            resp = client.get("/health")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "degraded"
    assert body["db"] is True
    assert body["wa"] is False
