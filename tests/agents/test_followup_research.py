from agents.followup_research import (
    conduct_followup_research,
    get_relevant_domains
)
from agents.followup_research import conduct_followup_research


def test_conduct_followup_research(monkeypatch):
    calls = []

    def mock_search(query, max_results=5, include_domains=None):
        calls.append((query, max_results,include_domains))
        return {
            "results": [
                {
                    "title": "NVIDIA Partnerships",
                    "url": "https://example.com/nvidia",
                    "content": "Partnership information",
                    "score": 0.95
                }
            ]
        }

    monkeypatch.setattr(
        "agents.followup_research.search_web",
        mock_search
    )

    gap_analysis = {
        "gaps": [
            {
                "gap_id": "G1",
                "task_id": "T1",
                "research_question": "What are NVIDIA's partnerships?"
            },
            {
                "gap_id": "G2",
                "task_id": "T2",
                "research_question": "What is NVIDIA's financial performance?"
            }
        ]
    }

    result = conduct_followup_research("driver", "client", gap_analysis)

    assert len(calls) == 2
    assert calls == [
        (
            "What are NVIDIA's partnerships?",
            5,
            get_relevant_domains("What are NVIDIA's partnerships?")
        ),
        (
            "What is NVIDIA's financial performance?",
            5,
            get_relevant_domains("What is NVIDIA's financial performance?")
        )
    ]

    assert calls[0][2] != calls[1][2]

    assert len(result["final_results"]) == 2
    assert result["final_results"][0]["gap_id"] == "G1"
    assert result["final_results"][1]["gap_id"] == "G2"
    assert result["final_results"][0]["task_id"] == "T1"
    assert result["final_results"][1]["task_id"] == "T2"


def test_followup_research_with_no_gaps(monkeypatch):
    def mock_search(*args, **kwargs):
        raise AssertionError("Search should not be called")

    monkeypatch.setattr(
        "agents.followup_research.search_web",
        mock_search
    )

    result = conduct_followup_research(
        "driver",
        "client",
        {"gaps": []}
    )

    assert result == {"final_results": []}


def test_followup_research_handles_search_failure(monkeypatch):
    def mock_search(query, max_results=5, include_domains=None):
        raise RuntimeError("Tavily API unavailable")

    monkeypatch.setattr(
        "agents.followup_research.search_web",
        mock_search
    )

    gap_analysis = {
        "gaps": [
            {
                "gap_id": "G1",
                "task_id": "T1",
                "research_question": "What are NVIDIA's partnerships?"
            }
        ]
    }

    result = conduct_followup_research(
        "driver",
        "client",
        gap_analysis
    )

    failed_result = result["final_results"][0]

    assert failed_result["gap_id"] == "G1"
    assert failed_result["task_id"] == "T1"
    assert failed_result["result"] == {"results": []}
    assert failed_result["error"] == "Tavily API unavailable"



def test_get_relevant_domains():
    partnership_domains = get_relevant_domains(
        "What are NVIDIA's partnerships?"
    )
    financial_domains = get_relevant_domains(
        "What is NVIDIA's financial performance?"
    )
    competition_domains = get_relevant_domains(
        "Who are NVIDIA's main competitors?"
    )

    assert "nvidia.com" in partnership_domains
    assert "investor.nvidia.com" in financial_domains
    assert "amd.com" in competition_domains
    assert partnership_domains != financial_domains