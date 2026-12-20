
from agents.research_orchestrator import run_research_workflow


def test_research_workflow_with_gaps(monkeypatch):
    from agents import research_orchestrator as ro
    monkeypatch.setattr(
        ro,
        "verify_citation_support",
        lambda *args: {
            "results": [],
            "supported": [],
            "unsupported": [],
            "uncertain": [],
        },
    )
    calls = []

    def mock_planner(client, query):
        calls.append("planner")
        return {"research_tasks": [{"task_id": "T1"}]}

    def mock_executor(driver, client, plan):
        calls.append("executor")
        return {
            "completed_tasks": [
                {
                    "result": {
                        "evidences": [
                            {"evidence_id": "evidence_001"}
                        ],
                        "claims": {
                            "claim_001": {"description": "Test claim"}
                        }
                    }
                }
            ]
        }

    def mock_gap_analyzer(client, query, results):
        calls.append("gap_analyzer")
        return {"gaps": [{"gap_id": "G1"}]}

    def mock_followup(driver, client, gaps):
        calls.append("followup")
        return {
            "final_results": [
                {
                    "gap_id": "G1",
                    "task_id": "T1",
                    "result": {
                        "results": [
                            {"url": "https://example.com/source"}
                        ]
                    },
                    "error": None
                }
            ]
        }

    captured = {}

    def mock_synthesizer(
    client, query, initial, followup, research_mode="hybrid"
    ):
        calls.append("synthesizer")
        captured["followup"] = followup
        return (
            "NVIDIA produces GPUs [evidence_001]. "
            "Claim [claim_001]. "
            "Source: https://example.com/source"
        )

    monkeypatch.setattr(ro, "research_planner", mock_planner)
    monkeypatch.setattr(ro, "execute_research_plan", mock_executor)
    monkeypatch.setattr(ro, "analyze_research_gaps", mock_gap_analyzer)
    monkeypatch.setattr(ro, "conduct_followup_research", mock_followup)
    monkeypatch.setattr(ro, "synthesize_research", mock_synthesizer)

    result = run_research_workflow(None, None, "Analyse NVIDIA")

    assert calls == [
        "planner", "executor", "gap_analyzer",
        "followup", "synthesizer"
    ]
    assert result["final_report"].startswith("NVIDIA produces GPUs")
    assert result["citation_validation"]["valid"] is True
    assert result["followup_results"]["final_results"]
    assert captured["followup"]["final_results"][0]["error"] is None


def test_research_workflow_without_gaps(monkeypatch):
    from agents import research_orchestrator as ro
    monkeypatch.setattr(
        ro,
        "verify_citation_support",
        lambda *args: {
            "results": [],
            "supported": [],
            "unsupported": [],
            "uncertain": [],
        },
    )
    calls = []

    monkeypatch.setattr(
        ro, "research_planner",
        lambda client, query: {"research_tasks": []}
    )
    monkeypatch.setattr(
        ro, "execute_research_plan",
        lambda driver, client, plan: {"completed_tasks": []}
    )
    monkeypatch.setattr(
        ro, "analyze_research_gaps",
        lambda client, query, results: {"gaps": []}
    )

    def mock_followup(*args):
        calls.append("followup")
        return {"final_results": []}

    monkeypatch.setattr(ro, "conduct_followup_research", mock_followup)
    monkeypatch.setattr(
        ro, "synthesize_research",
        lambda client, query, initial, followup, research_mode="hybrid": "Final report"
    )

    result = run_research_workflow(None, None, "Test query")

    assert calls == []
    assert result["followup_results"] == {"final_results": []}
    assert result["final_report"] == "Final report"
    assert result["citation_validation"]["valid"] is False
    assert len(result["citation_validation"]["uncited_sentences"]) > 0



def test_research_workflow_detects_fabricated_citations(monkeypatch):
    from agents import research_orchestrator as ro
    monkeypatch.setattr(
        ro,
        "verify_citation_support",
        lambda *args: {
            "results": [],
            "supported": [],
            "unsupported": [],
            "uncertain": [],
        },
    )
    monkeypatch.setattr(
        ro, "research_planner",
        lambda client, query: {"research_tasks": [{"task_id": "T1"}]}
    )
    monkeypatch.setattr(
        ro, "execute_research_plan",
        lambda driver, client, plan: {
            "completed_tasks": [
                {
                    "result": {
                        "evidences": [
                            {"evidence_id": "evidence_001"}
                        ],
                        "claims": {
                            "claim_001": {"description": "Test claim"}
                        }
                    }
                }
            ]
        }
    )
    monkeypatch.setattr(
        ro, "analyze_research_gaps",
        lambda client, query, results: {"gaps": []}
    )
    monkeypatch.setattr(
        ro, "synthesize_research",
        lambda client, query, initial, followup, research_mode="hybrid": (
            "NVIDIA claim [evidence_999] [claim_999]. "
            "Revenue increased by 30%."
    )
)

    result = run_research_workflow(None, None, "Analyse NVIDIA")

    assert result["final_report"] == (
        "NVIDIA claim [evidence_999] [claim_999]. "
        "Revenue increased by 30%."
    )
    assert result["citation_validation"]["valid"] is False
    assert "evidence_999" in result["citation_validation"]["invalid_evidence_ids"]
    assert "claim_999" in result["citation_validation"]["invalid_claim_ids"]
    assert result["citation_validation"]["citation_coverage_valid"] is False
    assert len(result["citation_validation"]["uncited_sentences"]) > 0

def test_research_workflow_web_only(monkeypatch):
    from agents import research_orchestrator as ro
    monkeypatch.setattr(
        ro,
        "verify_citation_support",
        lambda *args: {
            "results": [],
            "supported": [],
            "unsupported": [],
            "uncertain": [],
        },
    )
    calls = {}
    web_results = {
        "completed_tasks": [{
            "task_id": "T1",
            "question": "NVIDIA AI products",
            "result": {
                "results": [{
                    "url": "https://example.com/nvidia",
                    "title": "NVIDIA AI",
                    "content": "NVIDIA develops AI infrastructure."
                }]
            },
            "error": None
        }]
    }

    monkeypatch.setattr(
        ro, "research_planner",
        lambda client, query: {"research_tasks": [{"task_id": "T1"}]}
    )

    def mock_web_executor(plan):
        calls["web_executor"] = True
        return web_results

    def mock_gap_analyzer(client, query, results):
        return {"gaps": []}

    def mock_synthesizer(
        client, query, initial, followup, research_mode="hybrid"
    ):
        calls["research_mode"] = research_mode
        calls["initial_results"] = initial
        return "NVIDIA develops AI infrastructure https://example.com/nvidia"

    monkeypatch.setattr(ro, "execute_web_research_plan", mock_web_executor)
    monkeypatch.setattr(ro, "analyze_research_gaps", mock_gap_analyzer)
    monkeypatch.setattr(ro, "synthesize_research", mock_synthesizer)
    monkeypatch.setattr(
    ro,
    "verify_citation_support",
    lambda *args: {
        "results": [],
        "supported": [],
        "unsupported": [],
        "uncertain": [],
    },
)
    result = run_research_workflow(
        None, None, "Analyse NVIDIA", research_mode="web_only"
    )

    assert calls["web_executor"] is True
    assert calls["research_mode"] == "web_only"
    assert calls["initial_results"] == web_results
    assert result["research_mode"] == "web_only"
    assert result["citation_validation"]["valid"] is True