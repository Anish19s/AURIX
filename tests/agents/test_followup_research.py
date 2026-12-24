from agents.followup_research import (
    conduct_followup_research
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
            None
        ),
        (
            "What is NVIDIA's financial performance?",
            5,
            None
        )
    ]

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
    assert failed_result["result"]["results"] == []
    assert failed_result["result"].get("evidences") == []
    assert failed_result["error"] == "Tavily API unavailable"



def test_followup_research_continues_after_one_failure(monkeypatch):
    calls = []

    def mock_search(query, max_results=5, include_domains=None):
        calls.append(query)

        if "partnerships" in query.lower():
            raise RuntimeError("Tavily unavailable")

        return {
            "results": [
                {
                    "title": "NVIDIA Financial Results",
                    "url": "https://example.com/financials",
                    "content": "Financial information",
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

    result = conduct_followup_research(
        "driver",
        "client",
        gap_analysis
    )

    assert len(calls) == 2
    assert len(result["final_results"]) == 2

    first = result["final_results"][0]
    second = result["final_results"][1]

    assert first["result"]["results"] == []
    assert first["result"].get("evidences") == []
    assert first["error"] == "Tavily unavailable"

    assert len(second["result"]["results"]) == 1
    assert second["error"] is None

def test_verify_gap_evidence_partial_is_verified(monkeypatch):
    """``partially_covered`` evidence is relevant and must count as verified."""
    from agents.followup_research import _verify_gap_evidence
    from unittest.mock import patch, MagicMock

    client = MagicMock()
    # Client that returns a "partially_covered" verification verdict
    def mock_generate(client_arg, prompt, config=None, **kw):
        return type("Resp", (), {"text": '{"verdict": "partially_covered", "reason": "Some evidence, incomplete"}'})()

    gap = {
        "gap_id": "G1",
        "task_id": "T1",
        "research_question": "What is JPMorgan's net interest income?",
        "req_id": "R1",
    }
    search_result = {
        "results": [
            {"title": "JPM Earnings", "content": "Net interest income of $27.0 billion, up 13%.", "url": "https://jpmorganchase.com/earnings", "score": 0.9}
        ]
    }

    with patch("agents.followup_research.generate_content_with_failover", side_effect=mock_generate):
        verification = _verify_gap_evidence(client, gap, search_result)

    # Partial evidence is still verified coverage — it is not rejected.
    assert verification["verified"] is True, verification
    assert verification["status"] == "partially_covered"


def test_verify_gap_evidence_insufficient_not_verified(monkeypatch):
    """Truly insufficient evidence remains unverified."""
    from agents.followup_research import _verify_gap_evidence
    from unittest.mock import patch, MagicMock

    client = MagicMock()
    def mock_generate(client_arg, prompt, config=None, **kw):
        return type("Resp", (), {"text": '{"verdict": "insufficiently_supported", "reason": "irrelevant"}'})()

    gap = {"gap_id": "G1", "task_id": "T1", "research_question": "What is JPMorgan's net interest income?", "req_id": "R1"}
    search_result = {"results": [{"title": "Unrelated", "content": "Nothing about JPMorgan.", "url": "https://example.com", "score": 0.1}]}

    with patch("agents.followup_research.generate_content_with_failover", side_effect=mock_generate):
        verification = _verify_gap_evidence(client, gap, search_result)

    assert verification["verified"] is False
    assert verification["status"] == "insufficiently_supported"


def test_verify_gap_evidence_exception_no_crash(monkeypatch):
    """A verification exception must not crash with UnboundLocalError on 'e'."""
    from agents.followup_research import _verify_gap_evidence
    from unittest.mock import patch, MagicMock

    client = MagicMock()
    def mock_generate(client_arg, prompt, config=None, **kw):
        raise RuntimeError("LLM verification blew up")

    gap = {"gap_id": "G1", "task_id": "T1", "research_question": "x", "req_id": "R1"}
    search_result = {"results": [{"title": "T", "content": "c", "url": "https://example.com", "score": 0.5}]}

    with patch("agents.followup_research.generate_content_with_failover", side_effect=mock_generate):
        verification = _verify_gap_evidence(client, gap, search_result)

    assert verification["verified"] is False
    assert verification["status"] == "insufficiently_supported"
    assert "LLM verification blew up" in verification["reason"]
