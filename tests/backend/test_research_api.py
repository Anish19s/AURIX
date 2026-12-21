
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
        # Reset rate limit data after each test to prevent cross-test interference
        from backend.api import research as research_module
        research_module._rate_limit_data = {}
        yield test_client


def test_research_success(client, monkeypatch):
    def mock_workflow(driver, client, query, research_mode="hybrid"):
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
    def mock_workflow(driver, client, query, research_mode="hybrid"):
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


def test_research_structured_payload_and_graph_cache(client, monkeypatch):
    def mock_workflow(driver, client, query, research_mode="hybrid"):
        return {
            "query": query,
            "research_plan": {
                "research_tasks": [
                    {"task_id": "T1", "question": "What partnerships does NVIDIA have?", "priority": 1}
                ]
            },
            "initial_results": {
                "completed_tasks": [
                    {
                        "task_id": "T1",
                        "question": "What partnerships does NVIDIA have?",
                        "result": {
                            "query": "What partnerships does NVIDIA have?",
                            "evidences": [
                                {
                                    "evidence_id": "EVD002",
                                    "text": "NVIDIA and Anthropic announced a collaboration.",
                                    "score": 0.91,
                                    "rerank_score": 9,
                                    "retrieval_methods": ["vector"],
                                    "expanded_context": {
                                        "evidence_id": "EVD002",
                                        "evidence_text": "NVIDIA and Anthropic announced a collaboration.",
                                        "claims": [
                                            {
                                                "claim_id": "CLM002",
                                                "claim_description": "Anthropic and NVIDIA collaborate on AI hardware.",
                                                "predicate": "PARTNERS_WITH",
                                                "subject": "Anthropic",
                                                "object": "NVIDIA",
                                            }
                                        ],
                                        "sources": [
                                            {
                                                "source_title": "Strategic Partnerships Announcement",
                                                "source_url": "https://example.com/partnerships",
                                            }
                                        ],
                                    },
                                }
                            ],
                            "claims": {},
                        },
                    }
                ]
            },
            "gap_analysis": {
                "gaps": [
                    {
                        "gap_id": "G1",
                        "missing_area": "Revenue details",
                        "research_question": "What was NVIDIA Q3 revenue?",
                        "priority": 1,
                    }
                ]
            },
            "followup_results": {
                "final_results": [
                    {
                        "gap_id": "G1",
                        "research_question": "What was NVIDIA Q3 revenue?",
                        "result": {"query": "What was NVIDIA Q3 revenue?", "evidences": [], "claims": {}},
                    }
                ]
            },
            "final_report": "# NVIDIA Report\n\nCollaboration confirmed [EVD002].",
        }

    monkeypatch.setattr(
        "backend.api.research.run_research_workflow",
        mock_workflow
    )

    response = client.post(
        "/api/research",
        json={"query": "Analyze NVIDIA partnerships"}
    )

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "completed"
    assert body["report_id"]
    assert len(body["evidences"]) == 1
    assert body["evidences"][0]["evidence_id"] == "EVD002"
    assert len(body["references"]) == 1
    assert body["references"][0]["title"] == "Strategic Partnerships Announcement"
    assert len(body["key_findings"]) == 1
    assert body["key_findings"][0]["citation_indices"] == [1]
    assert len(body["research_gaps"]) == 1
    assert body["research_gaps"][0]["gap_id"] == "G1"
    assert len(body["research_process"]["tasks"]) == 1
    assert len(body["research_process"]["followup_results"]) == 1
    assert body["knowledge_graph"]["report_id"] == body["report_id"]

    graph_response = client.get(f"/api/graph/{body['report_id']}")
    assert graph_response.status_code == 200
    assert graph_response.json()["report_id"] == body["report_id"]

    missing_graph = client.get("/api/graph/does-not-exist")
    assert missing_graph.status_code == 404


def test_research_gemini_service_error_returns_503(client, monkeypatch):
    from google.genai import errors as genai_errors

    def mock_workflow(driver, client, query, research_mode="hybrid"):
        raise genai_errors.ServerError(503, {"error": {"message": "Gemini overloaded"}}, None)

    monkeypatch.setattr(
        "backend.api.research.run_research_workflow",
        mock_workflow
    )

    response = client.post(
        "/api/research",
        json={"query": "Analyze NVIDIA's AI chip position"}
    )

    assert response.status_code == 503
    assert "Gemini" in response.json()["detail"]


def test_status_healthy_and_degraded(client, monkeypatch):
    ok_resp = client.get("/status")
    assert ok_resp.status_code == 200
    assert ok_resp.json() == {"status": "healthy", "database": "connected"}

    def broken_verify():
        raise RuntimeError("Connection refused")

    monkeypatch.setattr(client.app.state.driver, "verify_connectivity", broken_verify)
    bad_resp = client.get("/status")
    assert bad_resp.status_code == 503



def test_status_recovers_after_neo4j_outage(client, monkeypatch):
    driver = client.app.state.driver
    state = {"available": False}

    def mock_verify():
        if not state["available"]:
            raise RuntimeError("Connection refused")

    monkeypatch.setattr(driver, "verify_connectivity", mock_verify)

    # Neo4j unavailable
    response = client.get("/status")
    assert response.status_code == 503

    # Neo4j recovers
    state["available"] = True

    response = client.get("/status")
    assert response.status_code == 200
    assert response.json() == {
        "status": "healthy",
        "database": "connected"
    }

def test_direct_graph_driver_error_returns_503(client, monkeypatch):
    from neo4j.exceptions import ServiceUnavailable

    def mock_build_graph(**kwargs):
        raise ServiceUnavailable("Neo4j connection lost")

    monkeypatch.setattr(
        "backend.api.research.build_investigation_graph",
        mock_build_graph,
    )

    response = client.get(
        "/api/graph",
        params={"query": "NVIDIA AI infrastructure"},
    )

    assert response.status_code == 503
    assert "Neo4j" in response.json()["detail"]


def test_research_driver_error_returns_503(client, monkeypatch):
    from neo4j.exceptions import ServiceUnavailable

    def mock_workflow(driver, client, query, research_mode="hybrid"):
        raise ServiceUnavailable("Neo4j connection lost")

    monkeypatch.setattr(
        "backend.api.research.run_research_workflow",
        mock_workflow,
    )

    response = client.post(
        "/api/research",
        json={"query": "Analyze NVIDIA AI infrastructure"},
    )

    assert response.status_code == 503
    assert "Neo4j" in response.json()["detail"]



def test_research_uses_web_only_when_neo4j_unavailable(
    client, monkeypatch
):
    from neo4j.exceptions import ServiceUnavailable

    calls = []

    def broken_verify():
        raise ServiceUnavailable("Neo4j unavailable")

    monkeypatch.setattr(
        client.app.state.driver,
        "verify_connectivity",
        broken_verify,
    )

    def mock_workflow(
        driver, gemini_client, query, research_mode="hybrid"
    ):
        calls.append(research_mode)
        assert driver is None
        return {
            "research_plan": {
                "research_tasks": [
                    {
                        "task_id": "T1",
                        "question": "What is NVIDIA doing in AI?",
                    }
                ]
            },
            "initial_results": {
                "completed_tasks": [
                    {
                        "task_id": "T1",
                        "question": "What is NVIDIA doing in AI?",
                        "result": {
                            "results": [
                                {
                                    "title": "NVIDIA AI",
                                    "url": "https://example.com/nvidia",
                                    "content": "NVIDIA develops AI infrastructure.",
                                    "score": 0.9,
                                }
                            ]
                        },
                        "error": None,
                    }
                ]
            },
            "gap_analysis": {"gaps": []},
            "followup_results": {"final_results": []},
            "final_report": (
                "NVIDIA develops AI infrastructure "
                "[https://example.com/nvidia]."
            ),
        }

    monkeypatch.setattr(
        "backend.api.research.run_research_workflow",
        mock_workflow,
    )

    response = client.post(
        "/api/research",
        json={"query": "Analyze NVIDIA AI"},
    )

    assert response.status_code == 200
    assert calls == ["web_only"]

    body = response.json()
    assert body["status"] == "completed"
    assert body["final_report"]
    assert len(body["references"]) == 1
    assert body["references"][0]["url"] == (
        "https://example.com/nvidia"
    )
    assert body["knowledge_graph"]["nodes"] == []
    assert body["knowledge_graph"]["edges"] == []





def test_research_retries_web_only_after_runtime_neo4j_failure(
    client, monkeypatch
):
    from neo4j.exceptions import ServiceUnavailable

    calls = []

    def mock_workflow(
        driver, gemini_client, query, research_mode="hybrid"
    ):
        calls.append((driver, research_mode))

        if research_mode == "hybrid":
            raise ServiceUnavailable("Neo4j failed during research")

        return {
            "research_plan": {"research_tasks": []},
            "initial_results": {
                "completed_tasks": [
                    {
                        "task_id": "T1",
                        "question": "NVIDIA AI developments",
                        "result": {
                            "results": [
                                {
                                    "title": "NVIDIA AI",
                                    "url": "https://example.com/nvidia",
                                    "content": "NVIDIA develops AI infrastructure.",
                                    "score": 0.9,
                                }
                            ]
                        },
                        "error": None,
                    }
                ]
            },
            "gap_analysis": {"gaps": []},
            "followup_results": {"final_results": []},
            "final_report": (
                "NVIDIA develops AI infrastructure "
                "[https://example.com/nvidia]."
            ),
        }

    monkeypatch.setattr(
        "backend.api.research.run_research_workflow",
        mock_workflow,
    )

    response = client.post(
        "/api/research",
        json={"query": "Analyze NVIDIA AI"},
    )

    assert response.status_code == 200
    assert len(calls) == 2
    assert calls[0][1] == "hybrid"
    assert calls[1] == (None, "web_only")
    assert response.json()["knowledge_graph"]["nodes"] == []



def test_research_retries_web_only_after_graph_extraction_failure(
    client, monkeypatch
):
    from neo4j.exceptions import ServiceUnavailable

    calls = []

    def mock_workflow(
        driver, gemini_client, query, research_mode="hybrid"
    ):
        calls.append(research_mode)
        return {
            "research_plan": {"research_tasks": []},
            "initial_results": {"completed_tasks": []},
            "gap_analysis": {"gaps": []},
            "followup_results": {"final_results": []},
            "final_report": (
                "NVIDIA develops AI infrastructure "
                "[https://example.com/nvidia]."
            ),
        }

    def broken_extraction(driver, query, workflow_result):
        raise ServiceUnavailable("Neo4j failed during graph extraction")

    monkeypatch.setattr(
        "backend.api.research.run_research_workflow",
        mock_workflow,
    )
    monkeypatch.setattr(
        "backend.api.research.extract_workflow_artifacts",
        broken_extraction,
    )

    response = client.post(
        "/api/research",
        json={"query": "Analyze NVIDIA AI"},
    )

    assert response.status_code == 200
    assert calls == ["hybrid", "web_only"]
    assert response.json()["knowledge_graph"]["nodes"] == []
    assert response.json()["knowledge_graph"]["edges"] == []