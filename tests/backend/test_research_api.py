
import pytest
from fastapi.testclient import TestClient

from backend.main import app


class MockDriver:
    def verify_connectivity(self):
        pass

    def close(self):
        pass


@pytest.fixture
def client(monkeypatch):
    # Prevent tests from connecting to real services
    monkeypatch.setattr(
        "backend.main.create_neo4j_driver",
        lambda: MockDriver()
    )

    monkeypatch.setattr(
        "backend.main.create_gemini_client",
        lambda: object()
    )

    with TestClient(app) as test_client:
        yield test_client


def test_research_success(client, monkeypatch):
    def mock_workflow(driver, client, query):
        return {
            "final_report": "NVIDIA has a strong position in AI chips."
        }

    monkeypatch.setattr(
        "backend.api.research.run_research_workflow",
        mock_workflow
    )

    response = client.post(
        "/api/research",
        json={"query": "Analyze NVIDIA's AI chip position"}
    )

    assert response.status_code == 200
    assert response.json()["status"] == "completed"
    assert response.json()["final_report"] == (
        "NVIDIA has a strong position in AI chips."
    )


def test_research_workflow_failure(client, monkeypatch):
    def mock_workflow(driver, client, query):
        raise RuntimeError("Simulated research failure")

    monkeypatch.setattr(
        "backend.api.research.run_research_workflow",
        mock_workflow
    )

    response = client.post(
        "/api/research",
        json={"query": "Analyze NVIDIA's AI chip position"}
    )

    assert response.status_code == 500
    assert response.json() == {
        "detail": "Research workflow failed. Please try again later."
    }


def test_research_invalid_query(client):
    response = client.post(
        "/api/research",
        json={"query": "AI"}
    )

    assert response.status_code == 422
