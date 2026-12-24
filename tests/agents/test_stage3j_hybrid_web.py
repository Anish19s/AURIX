"""Regression tests for Stage 3J: Hybrid retrieval, web gap-filling & evidence utilisation.

Covers both scenarios:
- Scenario A: Neo4j available but incomplete -> graph + web gap-filling -> synthesis.
- Scenario B: Neo4j unavailable -> web-only fallback -> synthesis.

Tests:
- Neo4j failure detected and workflow falls back to web-only mode.
- Tavily results normalized into usable evidence records (evidence_id, text, source URL/title).
- Web evidence promoted into "evidences" so it reaches key findings and synthesis.
- Evidence deduplication across graph and web by evidence_id.
- Requirement coverage after follow-up research.
- Keyword filtering does not discard relevant multi-entity graph evidence.
- Failed searches/provider errors do not silently appear as successful research.
"""
import json
from unittest.mock import MagicMock, patch

import pytest

from agents.followup_research import conduct_followup_research, _normalize_gap_results
from agents.research_orchestrator import run_research_workflow, _extract_key_findings
from agents.gap_analyzer import analyze_research_gaps


# ---------------------------------------------------------------------------
# Scenario B: Neo4j unavailable -> web-only fallback
# ---------------------------------------------------------------------------


def test_neo4j_failure_falls_back_to_web_only(monkeypatch):
    """Orchestrator detects Neo4j failure and falls back to web-only research."""
    calls = []

    def failing_executor(driver, client, plan):
        calls.append("hybrid")
        raise ConnectionError("Neo4j Aura unreachable")

    def fake_web_plan(plan):
        calls.append("web_only")
        return {
            "completed_tasks": [
                {
                    "task_id": "T1",
                    "question": "NVIDIA AI revenue",
                    "result": {
                        "results": [
                            {
                                "title": "NVIDIA Revenue",
                                "url": "https://example.com/nvidia-rev",
                                "content": "NVIDIA AI revenue grew 20%.",
                                "score": 0.9,
                            }
                        ]
                    },
                    "error": None,
                }
            ]
        }

    monkeypatch.setattr(
        "agents.research_orchestrator.execute_research_plan", failing_executor
    )
    monkeypatch.setattr(
        "agents.research_orchestrator.execute_web_research_plan", fake_web_plan
    )

    client = MagicMock()
    client.models.generate_content.return_value.text = json.dumps({"gaps": []})
    # planner returns a minimal plan
    monkeypatch.setattr(
        "agents.research_orchestrator.research_planner",
        MagicMock(
            research_planner=lambda c, q: {
                "entities": ["NVIDIA"],
                "comparison_dimensions": [],
                "is_comparative": False,
                "requirements": [],
                "research_tasks": [
                    {
                        "task_id": "T1",
                        "question": "NVIDIA AI revenue",
                        "entities": ["NVIDIA"],
                        "dimensions": [],
                    }
                ],
            }
        ),
    )
    # synthesizer returns a report
    monkeypatch.setattr(
        "agents.research_orchestrator.synthesize_research",
        lambda c, q, r, ra, **kw: "Final report with NVIDIA revenue info",
    )
    monkeypatch.setattr(
        "agents.research_orchestrator.collect_valid_citations", lambda r, ra: []
    )
    monkeypatch.setattr(
        "agents.research_orchestrator.validate_citations",
        lambda report, citations: {"status": "passed", "citations": []},
    )
    monkeypatch.setattr(
        "agents.research_orchestrator.deterministic_claim_evidence_check",
        lambda report, evs, claims: {"status": "passed"},
    )
    monkeypatch.setattr(
        "agents.research_orchestrator.verify_citation_support",
        lambda c, r, ra, d: {"status": "passed", "unsupported": []},
    )

    driver = None  # Neo4j unavailable
    result = run_research_workflow(driver, client, "NVIDIA AI revenue")

    # Should have fallen back to web-only, not crashed.
    assert "web_only" in calls, f"Expected web-only fallback, calls={calls}"
    assert result["research_mode"] == "web_only"
    assert result["final_report"] == "Final report with NVIDIA revenue info"


def test_web_only_mode_uses_web_executor(monkeypatch):
    """Explicit web_only mode calls execute_web_research_plan, not hybrid."""
    calls = []

    def fake_web_plan(plan):
        calls.append("web_only")
        return {"completed_tasks": []}

    monkeypatch.setattr(
        "agents.research_orchestrator.execute_web_research_plan", fake_web_plan
    )
    # hybrid executor should NOT be called
    monkeypatch.setattr(
        "agents.research_orchestrator.execute_research_plan",
        lambda *a, **k: (_ for _ in ()).throw(AssertionError("hybrid should not run")),
    )

    client = MagicMock()
    client.models.generate_content.return_value.text = json.dumps({"gaps": []})
    monkeypatch.setattr(
        "agents.research_orchestrator.research_planner",
        MagicMock(
            research_planner=lambda c, q: {
                "entities": [],
                "comparison_dimensions": [],
                "is_comparative": False,
                "requirements": [],
                "research_tasks": [],
            }
        ),
    )
    monkeypatch.setattr(
        "agents.research_orchestrator.synthesize_research",
        lambda c, q, r, ra, **kw: "report",
    )
    monkeypatch.setattr(
        "agents.research_orchestrator.collect_valid_citations", lambda r, ra: []
    )
    monkeypatch.setattr(
        "agents.research_orchestrator.validate_citations",
        lambda report, citations: {"status": "passed", "citations": []},
    )
    monkeypatch.setattr(
        "agents.research_orchestrator.deterministic_claim_evidence_check",
        lambda report, evs, claims: {"status": "passed"},
    )
    monkeypatch.setattr(
        "agents.research_orchestrator.verify_citation_support",
        lambda c, r, ra, d: {"status": "passed", "unsupported": []},
    )

    result = run_research_workflow(None, client, "query", research_mode="web_only")
    assert calls == ["web_only"]
    assert result["research_mode"] == "web_only"


# ---------------------------------------------------------------------------
# Tavily evidence reaching synthesis / key findings
# ---------------------------------------------------------------------------


def test_tavily_evidence_promoted_to_evidences(monkeypatch):
    """Normalized Tavily results are stored under result["evidences"] for downstream stages."""
    def mock_search(query, max_results=5, include_domains=None):
        return {
            "results": [
                {
                    "title": "NVIDIA Partnership",
                    "url": "https://example.com/nvidia-partner",
                    "content": "NVIDIA partners with X for AI.",
                    "score": 0.95,
                }
            ]
        }

    monkeypatch.setattr(
        "agents.followup_research.search_web", mock_search
    )

    gap_analysis = {
        "gaps": [
            {
                "gap_id": "G1",
                "task_id": "T1",
                "research_question": "What are NVIDIA's partnerships?",
            }
        ]
    }

    result = conduct_followup_research("driver", "client", gap_analysis)

    item = result["final_results"][0]
    # normalized_evidence present
    assert len(item["normalized_evidence"]) == 1
    # PROMOTED into evidences (the fix)
    assert "evidences" in item
    assert len(item["evidences"]) == 1
    ev = item["evidences"][0]
    assert ev["evidence_id"].startswith("tavily_")
    assert ev["text"] == "NVIDIA partners with X for AI."
    assert ev["source_title"] == "NVIDIA Partnership"
    assert ev["source_url"] == "https://example.com/nvidia-partner"
    assert "tavily" in ev["retrieval_methods"]
    assert item["error"] is None


def test_extract_key_findings_includes_web_evidence():
    """_extract_key_findings ingests web evidence from research_again evidences."""
    retrieval_res = {
        "completed_tasks": [
            {
                "task_id": "T1",
                "question": "NVIDIA revenue",
                "entities": ["NVIDIA"],
                "result": {
                    "evidences": [
                        {
                            "evidence_id": "G1",
                            "text": "Graph evidence about NVIDIA revenue.",
                            "source_title": "NVIDIA 10-K",
                            "source_url": "https://nvidia.com/10k",
                            "rerank_score": 8.0,
                            "retrieval_methods": ["entity"],
                        }
                    ],
                    "claims": {},
                },
            }
        ]
    }

    # research_again now has web evidence under result["evidences"] (the fix)
    research_again = {
        "final_results": [
            {
                "gap_id": "G1",
                "task_id": "T2",
                "research_question": "NVIDIA partnerships",
                "result": {
                    "results": [],
                    "evidences": [
                        {
                            "evidence_id": "tavily_abc123",
                            "text": "NVIDIA partners with Y for AI.",
                            "source_title": "TechCrunch",
                            "source_url": "https://techcrunch.com/nvidia-partner",
                            "rerank_score": 7.0,
                            "retrieval_methods": ["tavily"],
                        }
                    ],
                },
            }
        ]
    }

    findings = _extract_key_findings(retrieval_res, research_again)

    # Both graph and web evidence should appear as key findings.
    detail_texts = " ".join(f["detail"] for f in findings)
    assert "Graph evidence about NVIDIA revenue." in detail_texts
    assert "NVIDIA partners with Y for AI." in detail_texts

    # Web evidence carries its ID and provenance.
    web_findings = [f for f in findings if "tavily_abc123" in f["evidence_ids"]]
    assert len(web_findings) == 1
    assert web_findings[0]["source_title"] == "TechCrunch"
    assert web_findings[0]["source_url"] == "https://techcrunch.com/nvidia-partner"


def test_extract_key_findings_entity_diversity_preserved():
    """Key findings preserve entity diversity (not dominated by one entity)."""
    retrieval_res = {
        "completed_tasks": [
            {
                "task_id": "T1",
                "question": "Compare NVIDIA and AMD",
                "entities": ["NVIDIA", "AMD"],
                "result": {
                    "evidences": [
                        {
                            "evidence_id": "E1",
                            "text": "NVIDIA revenue detail.",
                            "source_title": "NVIDIA 10-K",
                            "source_url": "https://nvidia.com/10k",
                            "rerank_score": 9.0,
                            "retrieval_methods": ["entity"],
                        },
                        {
                            "evidence_id": "E2",
                            "text": "NVIDIA more revenue detail.",
                            "source_title": "NVIDIA Press",
                            "source_url": "https://nvidia.com/press",
                            "rerank_score": 8.5,
                            "retrieval_methods": ["entity"],
                        },
                        {
                            "evidence_id": "E3",
                            "text": "AMD revenue detail.",
                            "source_title": "AMD 10-K",
                            "source_url": "https://amd.com/10k",
                            "rerank_score": 7.0,
                            "retrieval_methods": ["entity"],
                        },
                    ],
                    "claims": {},
                },
            }
        ]
    }
    research_again = {"final_results": []}

    findings = _extract_key_findings(retrieval_res, research_again)

    # Should include both NVIDIA and AMD (entity diversity), not just top 2 NVIDIA.
    sources = [f["source_title"] for f in findings]
    assert "NVIDIA 10-K" in sources, f"NVIDIA missing: {sources}"
    assert "AMD 10-K" in sources, f"AMD missing (crowded out): {sources}"


# ---------------------------------------------------------------------------
# Evidence deduplication across graph and web
# ---------------------------------------------------------------------------


def test_evidence_dedup_across_graph_and_web():
    """Same evidence_id from graph and web is deduped in key findings."""
    retrieval_res = {
        "completed_tasks": [
            {
                "task_id": "T1",
                "result": {
                    "evidences": [
                        {
                            "evidence_id": "SHARED-1",
                            "text": "Shared evidence from graph.",
                            "source_title": "Graph Source",
                            "source_url": "https://graph.example.com",
                            "rerank_score": 8.0,
                        }
                    ],
                    "claims": {},
                },
            }
        ]
    }
    research_again = {
        "final_results": [
            {
                "gap_id": "G1",
                "task_id": "T2",
                "result": {
                    "results": [],
                    "evidences": [
                        {
                            "evidence_id": "SHARED-1",
                            "text": "Shared evidence from web (duplicate).",
                            "source_title": "Web Source",
                            "source_url": "https://web.example.com",
                            "rerank_score": 6.0,
                        }
                    ],
                },
            }
        ]
    }

    findings = _extract_key_findings(retrieval_res, research_again)

    # Deduped to a single record (SHARED-1 appears once).
    eids = [eid for f in findings for eid in f["evidence_ids"]]
    assert eids.count("SHARED-1") == 1, f"SHARED-1 not deduped: {eids}"


# ---------------------------------------------------------------------------
# Requirement coverage after follow-up
# ---------------------------------------------------------------------------


def test_gap_followup_resolves_requirements(monkeypatch):
    """Follow-up research covers requirements that graph evidence missed."""
    def mock_search(query, max_results=5, include_domains=None):
        return {
            "results": [
                {
                    "title": "NVIDIA Data Center Revenue",
                    "url": "https://example.com/nvidia-dc",
                    "content": "NVIDIA data center revenue grew 40%.",
                    "score": 0.9,
                }
            ]
        }

    monkeypatch.setattr(
        "agents.followup_research.search_web", mock_search
    )

    gap_analysis = {
        "gaps": [
            {
                "gap_id": "G1",
                "task_id": "T1",
                "req_id": "REQ-1",
                "research_question": "What is NVIDIA's data center revenue?",
                "missing_area": "data center revenue",
            }
        ]
    }

    result = conduct_followup_research("driver", "client", gap_analysis)

    item = result["final_results"][0]
    # Verification should mark it adequately covered (heuristic keyword overlap).
    assert item["verification"]["verified"] is True
    assert item["verification"]["status"] == "adequately_covered"
    # Evidence present for the requirement.
    assert len(item["evidences"]) == 1
    assert "data center" in item["evidences"][0]["text"].lower()


def test_failed_search_not_silent(monkeypatch):
    """Tavily failures are recorded as errors, not silently successful."""
    def mock_search(query, max_results=5, include_domains=None):
        raise RuntimeError("Tavily API unavailable")

    monkeypatch.setattr(
        "agents.followup_research.search_web", mock_search
    )

    gap_analysis = {
        "gaps": [
            {
                "gap_id": "G1",
                "task_id": "T1",
                "research_question": "What are NVIDIA's partnerships?",
            }
        ]
    }

    result = conduct_followup_research("driver", "client", gap_analysis)

    item = result["final_results"][0]
    assert item["error"] == "Tavily API unavailable"
    assert item["result"]["results"] == []
    assert item["result"].get("evidences") == []
    assert item["normalized_evidence"] == []
    assert item["evidences"] == []
    # Verification should reflect insufficiency.
    assert item["verification"]["verified"] is False


# ---------------------------------------------------------------------------
# Keyword filtering does not discard relevant multi-entity graph evidence
# ---------------------------------------------------------------------------


def test_entity_claims_not_discarded_by_keyword_filter():
    """Entity-retrieved claims matching query keywords are retained in key findings."""
    retrieval_res = {
        "completed_tasks": [
            {
                "task_id": "T1",
                "question": "NVIDIA AMD partnership",
                "entities": ["NVIDIA", "AMD"],
                "result": {
                    "evidences": [
                        {
                            "evidence_id": "E1",
                            "text": "NVIDIA and AMD signed a partnership agreement.",
                            "source_title": "Press Release",
                            "source_url": "https://example.com/press",
                            "rerank_score": 8.0,
                            "retrieval_methods": ["entity"],
                        },
                        {
                            "evidence_id": "E2",
                            "text": "AMD market share details.",
                            "source_title": "AMD 10-K",
                            "source_url": "https://amd.com/10k",
                            "rerank_score": 7.0,
                            "retrieval_methods": ["entity"],
                        },
                    ],
                    "claims": {},
                },
            }
        ]
    }
    research_again = {"final_results": []}

    findings = _extract_key_findings(retrieval_res, research_again)

    # Both entities' evidence retained (query keywords "NVIDIA", "AMD", "partnership" match).
    detail_texts = " ".join(f["detail"] for f in findings)
    assert "NVIDIA and AMD signed a partnership agreement." in detail_texts
    assert "AMD market share details." in detail_texts


def test_normalize_gap_results_deduplicates_by_url():
    """Tavily results deduplicated by canonical URL within a gap."""
    search_result = {
        "results": [
            {"title": "R1", "url": "https://example.com/page", "content": "c1", "score": 0.9},
            {"title": "R1 dup", "url": "https://example.com/page/", "content": "c2", "score": 0.8},
            {"title": "R2", "url": "https://example.com/other", "content": "c3", "score": 0.7},
        ]
    }
    gap = {"gap_id": "G1", "task_id": "T1"}
    evs = _normalize_gap_results(gap, search_result)

    # Trailing slash dedup: example.com/page and example.com/page/ are same URL.
    assert len(evs) == 2, f"Expected 2 deduped results, got {len(evs)}"
    urls = {e["source_url"] for e in evs}
    assert urls == {"https://example.com/page", "https://example.com/other"}
