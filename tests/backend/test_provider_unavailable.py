import pytest
from fastapi.testclient import TestClient

from backend.main import app
from ingestion.extraction.llm_client import (
    GeminiDailyQuotaExceeded,
    GroqRequestTooLargeError,
)


class MockDriver:
    def verify_connectivity(self):
        pass

    def close(self):
        pass


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setattr(
        "backend.main.create_neo4j_driver",
        lambda: MockDriver(),
    )
    monkeypatch.setattr(
        "backend.main.create_gemini_client",
        lambda: object(),
    )
    with TestClient(app) as test_client:
        from backend.api import research as research_module

        research_module._rate_limit_data = {}
        yield test_client


def _mock_workflow(monkeypatch, exc):
    def mock_workflow(driver, client, query, research_mode="hybrid"):
        raise exc

    monkeypatch.setattr(
        "backend.api.research.run_research_workflow",
        mock_workflow,
    )


def test_gemini_quota_exhaustion_returns_503(client, monkeypatch):
    _mock_workflow(
        monkeypatch,
        GeminiDailyQuotaExceeded("Gemini daily quota exhausted"),
    )

    response = client.post(
        "/api/research",
        json={"query": "Analyze NVIDIA's AI chip position"},
    )

    assert response.status_code == 503
    detail = response.json()["detail"].lower()
    assert "provider unavailable" in detail
    assert "quota" in detail or "fallback" in detail


def test_groq_413_returns_503(client, monkeypatch):
    _mock_workflow(
        monkeypatch,
        GroqRequestTooLargeError("Groq HTTP 413 Payload Too Large"),
    )

    response = client.post(
        "/api/research",
        json={"query": "Analyze NVIDIA's AI chip position"},
    )

    assert response.status_code == 503
    detail = response.json()["detail"].lower()
    assert "provider unavailable" in detail
    assert "too large" in detail
