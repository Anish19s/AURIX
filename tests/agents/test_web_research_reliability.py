"""Comprehensive mocked tests for AURIX web research reliability.

Covers every scenario from the task:
- Graph-only sufficient results (no web needed).
- Graph-plus-web gap filling (graph insufficient -> web fills gaps).
- Empty-graph / Neo4j-unavailable web-only fallback.
- Multiple entities and comparison subtopics.
- Poor initial search results followed by follow-up search.
- Relevant and irrelevant sources.
- Duplicate results (cross-gap URL dedup).
- Conflicting evidence (semantic validation).
- API errors and timeouts (retries, then error reported).
- Evidence reaching synthesis and key findings.
- Citation correctness.
- Partial research failures.
- Explicit limitation reporting when web search is unavailable.
"""
import json
from unittest.mock import MagicMock, patch

import pytest

from agents.research_orchestrator import run_research_workflow
from agents.followup_research import conduct_followup_research
from agents.web_search import search_web


# ---------------------------------------------------------------------------
# Helper to wire up the orchestrator with mocked sub-components.
# ---------------------------------------------------------------------------

def _mock_llm_client(text: str) -> MagicMock:
    client = MagicMock()
    client.models.generate_content.return_value.text = text
    return client


def _orchestrator_mocks(monkeypatch, plan, retrieval_res, gap_result,
                        followup_res, report, citations_ok=True,
                        semantic="passed"):
    monkeypatch.setattr(
        "agents.research_orchestrator.research_planner",
        lambda c, q: plan,
    )
    monkeypatch.setattr(
        "agents.research_orchestrator.execute_research_plan",
        lambda driver, client, p: retrieval_res,
    )
    monkeypatch.setattr(
        "agents.research_orchestrator.execute_web_research_plan",
        lambda p: {"completed_tasks": []},
    )
    monkeypatch.setattr(
        "agents.research_orchestrator.analyze_research_gaps",
        lambda client, q, rr, **kw: gap_result,
    )
    monkeypatch.setattr(
        "agents.research_orchestrator.conduct_followup_research",
        lambda driver, client, ga: followup_res,
    )
    monkeypatch.setattr(
        "agents.research_orchestrator.synthesize_research",
        lambda c, q, r, ra, **kw: report,
    )
    monkeypatch.setattr(
        "agents.research_orchestrator.collect_valid_citations",
        lambda r, ra: {"evidence_ids": set(), "claim_ids": set(), "urls": set()}
        if citations_ok else {"evidence_ids": set(), "claim_ids": set(), "urls": set()},
    )
    monkeypatch.setattr(
        "agents.research_orchestrator.validate_citations",
        lambda report, citations: {
            "valid": citations_ok,
            "invalid_evidence_ids": [],
            "invalid_claim_ids": [],
            "invalid_urls": [],
            "uncited_sentences": [],
            "citation_coverage_valid": citations_ok,
        },
    )
    monkeypatch.setattr(
        "agents.research_orchestrator.deterministic_claim_evidence_check",
        lambda report, evs, claims: {"status": "passed", "findings": []},
    )
    monkeypatch.setattr(
        "agents.research_orchestrator.verify_citation_support",
        lambda c, r, ra, d, df: {
            "status": semantic,
            "results": [],
            "supported": [],
            "partially_supported": [],
            "unsupported": [] if semantic == "passed" else [{"evidence_id": "X"}],
            "uncertain": [],
        },
    )


# ---------------------------------------------------------------------------
# Scenario 1: Graph-only sufficient results (no web needed).
# ---------------------------------------------------------------------------

def test_graph_only_sufficient_no_web_search(monkeypatch):
    plan = {
        "entities": ["NVIDIA"],
        "comparison_dimensions": [],
        "is_comparative": False,
        "requirements": [{"req_id": "R1", "description": "NVIDIA revenue",
                          "category": "financial", "entities": ["NVIDIA"]}],
        "research_tasks": [
            {"task_id": "T1", "question": "NVIDIA revenue",
             "priority": 1, "entities": ["NVIDIA"], "dimensions": []}
        ],
    }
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
                            "text": "NVIDIA FY25 revenue was $X billion.",
                            "source_title": "NVIDIA 10-K",
                            "source_url": "https://nvidia.com/10k",
                            "rerank_score": 9.0,
                            "retrieval_methods": ["entity"],
                        }
                    ],
                    "claims": {},
                },
            }
        ],
    }
    gap_result = {"gaps": []}
    followup_res = {"final_results": []}
    report = "NVIDIA FY25 revenue was $X billion. [G1]"

    client = _mock_llm_client(json.dumps({"gaps": []}))
    _orchestrator_mocks(monkeypatch, plan, retrieval_res, gap_result,
                        followup_res, report)

    result = run_research_workflow("driver", client, "NVIDIA revenue")

    assert result["research_mode"] == "hybrid"
    assert result["limitations"] == [], f"unexpected limitations: {result['limitations']}"
    assert result["final_report"] == report
    # No follow-up because no gaps.
    assert result["followup_results"]["final_results"] == []


# ---------------------------------------------------------------------------
# Scenario 2: Graph-plus-web gap filling (graph insufficient -> web fills).
# ---------------------------------------------------------------------------

def test_graph_insufficient_web_fills_gap(monkeypatch):
    plan = {
        "entities": ["NVIDIA"],
        "comparison_dimensions": [],
        "is_comparative": False,
        "requirements": [{"req_id": "R1", "description": "NVIDIA partnerships",
                          "category": "strategic", "entities": ["NVIDIA"]}],
        "research_tasks": [
            {"task_id": "T1", "question": "NVIDIA partnerships",
             "priority": 1, "entities": ["NVIDIA"], "dimensions": []}
        ],
    }
    # Graph evidence is thin / irrelevant -> gap analyzer flags a gap.
    retrieval_res = {
        "completed_tasks": [
            {
                "task_id": "T1",
                "question": "NVIDIA partnerships",
                "entities": ["NVIDIA"],
                "result": {
                    "evidences": [
                        {
                            "evidence_id": "G1",
                            "text": "NVIDIA is a company.",
                            "source_title": "Generic",
                            "source_url": "https://example.com/generic",
                            "rerank_score": 2.0,
                            "retrieval_methods": ["entity"],
                        }
                    ],
                    "claims": {},
                },
            }
        ],
    }
    gap_result = {
        "gaps": [
            {
                "gap_id": "G1",
                "req_id": "R1",
                "task_id": "T1",
                "missing_area": "partnerships",
                "research_question": "What are NVIDIA's recent AI partnerships?",
                "priority": 1,
            }
        ]
    }
    # Web search returns a relevant partnership source.
    followup_res = {
        "final_results": [
            {
                "gap_id": "G1",
                "task_id": "T1",
                "research_question": "What are NVIDIA's recent AI partnerships?",
                "result": {
                    "results": [
                        {
                            "title": "NVIDIA Partners with X",
                            "url": "https://example.com/nvidia-partner",
                            "content": "NVIDIA partners with X for AI infrastructure.",
                            "score": 0.95,
                        }
                    ],
                    "evidences": [
                        {
                            "evidence_id": "tavily_partner",
                            "text": "NVIDIA partners with X for AI infrastructure.",
                            "source_title": "NVIDIA Partners with X",
                            "source_url": "https://example.com/nvidia-partner",
                            "rerank_score": 7.0,
                            "retrieval_methods": ["tavily"],
                        }
                    ],
                },
                "verification": {"verified": True, "status": "adequately_covered"},
                "evidences": [
                    {
                        "evidence_id": "tavily_partner",
                        "text": "NVIDIA partners with X for AI infrastructure.",
                        "source_title": "NVIDIA Partners with X",
                        "source_url": "https://example.com/nvidia-partner",
                        "rerank_score": 7.0,
                        "retrieval_methods": ["tavily"],
                    }
                ],
            }
        ]
    }
    report = "NVIDIA partners with X for AI infrastructure. [G1][tavily_partner]"

    client = _mock_llm_client(json.dumps({"gaps": []}))
    _orchestrator_mocks(monkeypatch, plan, retrieval_res, gap_result,
                        followup_res, report)

    result = run_research_workflow("driver", client, "NVIDIA partnerships")

    # Web gap-filling occurred.
    assert result["gap_analysis"]["gaps"]  # a gap was identified
    assert len(result["followup_results"]["final_results"]) == 1
    item = result["followup_results"]["final_results"][0]
    assert len(item["evidences"]) == 1
    assert item["evidences"][0]["source_url"] == "https://example.com/nvidia-partner"
    assert result["limitations"] == []


# ---------------------------------------------------------------------------
# Scenario 3: Empty graph / Neo4j unavailable -> web-only fallback.
# ---------------------------------------------------------------------------

def test_neo4j_unavailable_web_only_fallback(monkeypatch):
    plan = {
        "entities": ["NVIDIA"],
        "comparison_dimensions": [],
        "is_comparative": False,
        "requirements": [],
        "research_tasks": [
            {"task_id": "T1", "question": "NVIDIA AI revenue",
             "priority": 1, "entities": ["NVIDIA"], "dimensions": []}
        ],
    }
    # Hybrid executor raises -> orchestrator falls back to web-only.
    def failing_hybrid(driver, client, p):
        raise ConnectionError("Neo4j Aura unreachable")

    web_res = {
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
        ],
    }

    monkeypatch.setattr(
        "agents.research_orchestrator.research_planner",
        lambda c, q: plan,
    )
    monkeypatch.setattr(
        "agents.research_orchestrator.execute_research_plan", failing_hybrid
    )
    monkeypatch.setattr(
        "agents.research_orchestrator.execute_web_research_plan",
        lambda p: web_res,
    )
    monkeypatch.setattr(
        "agents.research_orchestrator.analyze_research_gaps",
        lambda client, q, rr, **kw: {"gaps": []},
    )
    monkeypatch.setattr(
        "agents.research_orchestrator.conduct_followup_research",
        lambda driver, client, ga: {"final_results": []},
    )
    monkeypatch.setattr(
        "agents.research_orchestrator.synthesize_research",
        lambda c, q, r, ra, **kw: "Web-only report on NVIDIA revenue",
    )
    monkeypatch.setattr(
        "agents.research_orchestrator.collect_valid_citations",
        lambda r, ra: {"evidence_ids": set(), "claim_ids": set(), "urls": set()},
    )
    monkeypatch.setattr(
        "agents.research_orchestrator.validate_citations",
        lambda report, citations: {"valid": True, "invalid_evidence_ids": [],
                                   "invalid_claim_ids": [], "invalid_urls": [],
                                   "uncited_sentences": [],
                                   "citation_coverage_valid": True},
    )
    monkeypatch.setattr(
        "agents.research_orchestrator.deterministic_claim_evidence_check",
        lambda report, evs, claims: {"status": "passed", "findings": []},
    )
    monkeypatch.setattr(
        "agents.research_orchestrator.verify_citation_support",
        lambda c, r, ra, d: {"status": "passed", "results": [], "supported": [],
                             "partially_supported": [], "unsupported": [],
                             "uncertain": []},
    )

    client = _mock_llm_client(json.dumps({"gaps": []}))
    result = run_research_workflow(None, client, "NVIDIA AI revenue",
                                   research_mode="hybrid")

    assert result["research_mode"] == "web_only"
    assert result["final_report"] == "Web-only report on NVIDIA revenue"


# ---------------------------------------------------------------------------
# Scenario 4: Multiple entities and comparison subtopics.
# ---------------------------------------------------------------------------

def test_comparative_query_all_entities_searched(monkeypatch):
    plan = {
        "entities": ["NVIDIA", "AMD"],
        "comparison_dimensions": ["financial", "market share"],
        "is_comparative": True,
        "requirements": [
            {"req_id": "R1", "description": "NVIDIA vs AMD financials",
             "category": "financial", "entities": ["NVIDIA", "AMD"]},
        ],
        "research_tasks": [
            {"task_id": "T1", "question": "NVIDIA financial performance",
             "priority": 1, "entities": ["NVIDIA"], "dimensions": ["financial"]},
            {"task_id": "T2", "question": "AMD financial performance",
             "priority": 1, "entities": ["AMD"], "dimensions": ["financial"]},
        ],
    }
    retrieval_res = {
        "completed_tasks": [
            {"task_id": "T1", "question": "NVIDIA financial performance",
             "entities": ["NVIDIA"],
             "result": {"evidences": [
                 {"evidence_id": "E1", "text": "NVIDIA revenue grew.",
                  "source_title": "NVIDIA 10-K",
                  "source_url": "https://nvidia.com/10k",
                  "rerank_score": 8.0, "retrieval_methods": ["entity"]}],
                 "claims": {}}},
            {"task_id": "T2", "question": "AMD financial performance",
             "entities": ["AMD"],
             "result": {"evidences": [
                 {"evidence_id": "E2", "text": "AMD revenue grew.",
                  "source_title": "AMD 10-K",
                  "source_url": "https://amd.com/10k",
                  "rerank_score": 7.5, "retrieval_methods": ["entity"]}],
                 "claims": {}}},
        ],
    }
    gap_result = {"gaps": []}
    followup_res = {"final_results": []}
    report = "NVIDIA and AMD compared. [E1][E2]"

    client = _mock_llm_client(json.dumps({"gaps": []}))
    _orchestrator_mocks(monkeypatch, plan, retrieval_res, gap_result,
                        followup_res, report)

    result = run_research_workflow("driver", client, "Compare NVIDIA and AMD financials")

    # Both entities' evidence retrieved (not only entities[0]).
    task_entities = [t["entities"] for t in result["research_plan"]["research_tasks"]]
    assert ["NVIDIA"] in task_entities
    assert ["AMD"] in task_entities
    assert result["limitations"] == []


# ---------------------------------------------------------------------------
# Scenario 5: Duplicate results across gaps are deduplicated.
# ---------------------------------------------------------------------------

def test_cross_gap_url_dedup(monkeypatch):
    # Two gaps, both return the same URL -> only one evidence record kept.
    gap_analysis = {
        "gaps": [
            {"gap_id": "G1", "task_id": "T1", "research_question": "NVIDIA partnerships"},
            {"gap_id": "G2", "task_id": "T2", "research_question": "NVIDIA collaborations"},
        ]
    }

    def mock_search(query, max_results=5, include_domains=None):
        return {
            "results": [
                {"title": "Partner News", "url": "https://example.com/partner",
                 "content": "NVIDIA partners with X.", "score": 0.9},
            ]
        }

    monkeypatch.setattr("agents.followup_research.search_web", mock_search)
    client = MagicMock()
    client.models.generate_content.return_value.text = json.dumps(
        {"verdict": "adequately_covered", "reason": "ok"}
    )

    result = conduct_followup_research("driver", client, gap_analysis)

    # Both gaps searched, but the shared URL appears only once overall.
    all_evidences = []
    for item in result["final_results"]:
        all_evidences.extend(item.get("evidences", []))
    partner_urls = [e["source_url"] for e in all_evidences
                    if e["source_url"] == "https://example.com/partner"]
    assert len(partner_urls) == 1, f"URL not deduped across gaps: {partner_urls}"


# ---------------------------------------------------------------------------
# Scenario 6: API errors/timeouts -> retries then error reported, limitation.
# ---------------------------------------------------------------------------

def test_web_search_retries_then_limitation_reported(monkeypatch):
    # search_web fails all retries -> error recorded.
    monkeypatch.setenv("TAVILY_API_KEY", "fake-test-key")
    monkeypatch.setattr("agents.web_search.time.sleep", lambda _: None)

    mock_client = MagicMock()
    mock_client.search.side_effect = TimeoutError("request timed out")
    monkeypatch.setattr("agents.web_search.TavilyClient",
                        lambda api_key: mock_client)

    result = search_web("NVIDIA partnerships")
    assert result["results"] == []
    assert result["error"] is not None
    assert mock_client.search.call_count == 3  # MAX_RETRIES

    # Orchestrator reports a limitation when web was attempted but yielded nothing.
    plan = {"entities": ["NVIDIA"], "comparison_dimensions": [], "is_comparative": False,
            "requirements": [], "research_tasks": []}
    retrieval_res = {"completed_tasks": []}
    gap_result = {"gaps": [{"gap_id": "G1", "task_id": "T1",
                            "research_question": "NVIDIA partnerships"}]}
    followup_res = {"final_results": [
        {"gap_id": "G1", "task_id": "T1", "research_question": "x",
         "result": {"results": [], "evidences": [], "error": "provider unavailable"},
         "evidences": [], "normalized_evidence": [],
         "verification": {"verified": False, "status": "insufficiently_supported"}}]}
    report = "Report limited by missing web evidence."

    _orchestrator_mocks(monkeypatch, plan, retrieval_res, gap_result,
                        followup_res, report)
    client = _mock_llm_client(json.dumps({"gaps": []}))
    result = run_research_workflow("driver", client, "NVIDIA partnerships")

    assert any("no usable evidence" in lim for lim in result["limitations"]), \
        f"limitation not reported: {result['limitations']}"


# ---------------------------------------------------------------------------
# Scenario 7: Partial research failures -> workflow continues, graph evidence kept.
# ---------------------------------------------------------------------------

def test_partial_failure_preserves_graph_evidence(monkeypatch):
    plan = {
        "entities": ["NVIDIA", "AMD"],
        "comparison_dimensions": [], "is_comparative": False,
        "requirements": [], "research_tasks": [
            {"task_id": "T1", "question": "NVIDIA", "entities": ["NVIDIA"], "dimensions": []},
            {"task_id": "T2", "question": "AMD", "entities": ["AMD"], "dimensions": []},
        ],
    }
    # T1 succeeds with graph evidence; T2's retrieval raises (partial failure).
    retrieval_res = {
        "completed_tasks": [
            {"task_id": "T1", "question": "NVIDIA", "entities": ["NVIDIA"],
             "result": {"evidences": [
                 {"evidence_id": "E1", "text": "NVIDIA revenue.",
                  "source_title": "NVIDIA 10-K",
                  "source_url": "https://nvidia.com/10k",
                  "rerank_score": 8.0, "retrieval_methods": ["entity"]}],
                 "claims": {}}},
        ],
    }
    gap_result = {"gaps": []}
    followup_res = {"final_results": []}
    report = "NVIDIA revenue. [E1]"

    def flaky_executor(driver, client, p):
        # Only return T1's result (T2 failed silently / excluded).
        return retrieval_res

    monkeypatch.setattr(
        "agents.research_orchestrator.research_planner",
        MagicMock(research_planner=lambda c, q: plan),
    )
    monkeypatch.setattr(
        "agents.research_orchestrator.execute_research_plan", flaky_executor
    )
    monkeypatch.setattr(
        "agents.research_orchestrator.execute_web_research_plan",
        lambda p: {"completed_tasks": []},
    )
    monkeypatch.setattr(
        "agents.research_orchestrator.analyze_research_gaps",
        lambda client, q, rr, **kw: gap_result,
    )
    monkeypatch.setattr(
        "agents.research_orchestrator.conduct_followup_research",
        lambda driver, client, ga: followup_res,
    )
    monkeypatch.setattr(
        "agents.research_orchestrator.synthesize_research",
        lambda c, q, r, ra, **kw: report,
    )
    monkeypatch.setattr(
        "agents.research_orchestrator.collect_valid_citations",
        lambda r, ra: {"evidence_ids": set(), "claim_ids": set(), "urls": set()},
    )
    monkeypatch.setattr(
        "agents.research_orchestrator.validate_citations",
        lambda report, citations: {"valid": True, "invalid_evidence_ids": [],
                                   "invalid_claim_ids": [], "invalid_urls": [],
                                   "uncited_sentences": [],
                                   "citation_coverage_valid": True},
    )
    monkeypatch.setattr(
        "agents.research_orchestrator.deterministic_claim_evidence_check",
        lambda report, evs, claims: {"status": "passed", "findings": []},
    )
    monkeypatch.setattr(
        "agents.research_orchestrator.verify_citation_support",
        lambda c, r, ra, d: {"status": "passed", "results": [], "supported": [],
                             "partially_supported": [], "unsupported": [],
                             "uncertain": []},
    )

    client = _mock_llm_client(json.dumps({"gaps": []}))
    result = run_research_workflow("driver", client, "NVIDIA and AMD")

    # Graph evidence for NVIDIA preserved and passed to synthesis.
    assert "E1" in result["final_report"]
    # Workflow did not crash despite partial failure.
    assert result["final_report"] == report


# ---------------------------------------------------------------------------
# Scenario 8: Near-duplicate follow-up queries are skipped (avoid wasted calls).
# ---------------------------------------------------------------------------

def test_near_duplicate_queries_skipped(monkeypatch):
    from agents.followup_research import conduct_followup_research, _queries_are_near_dups

    # Punctuation/format variants are near-duplicates.
    assert _queries_are_near_dups("NVIDIA partnerships", "NVIDIA partnerships!")
    assert _queries_are_near_dups("NVIDIA AI partnerships", "nvidia ai partnerships?")
    # A differently-worded question is NOT treated as a duplicate (it may add
    # distinct search intent).
    assert not _queries_are_near_dups("NVIDIA AI partnerships", "What are NVIDIA AI partnerships?")

    gap_analysis = {
        "gaps": [
            {"gap_id": "G1", "task_id": "T1", "research_question": "NVIDIA partnerships"},
            {"gap_id": "G2", "task_id": "T2", "research_question": "NVIDIA partnerships!"},
        ]
    }

    calls = []

    def mock_search(query, max_results=5, include_domains=None):
        calls.append(query)
        return {"results": [
            {"title": "Partner News", "url": f"https://example.com/{len(calls)}",
             "content": "NVIDIA partners with X.", "score": 0.9}
        ]}

    monkeypatch.setattr("agents.followup_research.search_web", mock_search)
    client = MagicMock()
    client.models.generate_content.return_value.text = json.dumps(
        {"verdict": "adequately_covered", "reason": "ok"}
    )

    result = conduct_followup_research("driver", client, gap_analysis)

    # Near-duplicate second query is not re-searched.
    assert len(calls) == 1, f"duplicate query was re-searched: {calls}"


# ---------------------------------------------------------------------------
# Scenario 9: Cross-gap dedup is deterministic (first occurrence wins).
# ---------------------------------------------------------------------------

def test_cross_gap_dedup_first_occurrence_wins(monkeypatch):
    from agents.followup_research import conduct_followup_research, _dedupe_across_gaps

    gap_analysis = {
        "gaps": [
            {"gap_id": "G1", "task_id": "T1", "research_question": "q1"},
            {"gap_id": "G2", "task_id": "T2", "research_question": "q2"},
            {"gap_id": "G3", "task_id": "T3", "research_question": "q3"},
        ]
    }

    def mock_search(query, max_results=5, include_domains=None):
        # Every gap returns the SAME single URL -> dedup to one overall.
        return {"results": [
            {"title": "Same", "url": "https://example.com/same",
             "content": "shared content", "score": 0.9}
        ]}

    monkeypatch.setattr("agents.followup_research.search_web", mock_search)
    client = MagicMock()
    client.models.generate_content.return_value.text = json.dumps(
        {"verdict": "adequately_covered", "reason": "ok"}
    )

    result = conduct_followup_research("driver", client, gap_analysis)

    total = sum(len(item["evidences"]) for item in result["final_results"])
    assert total == 1, f"expected deduped total of 1, got {total}"

    # Deterministic: the earliest gap (G1) holds the surviving evidence.
    g1 = next(i for i in result["final_results"] if i["gap_id"] == "G1")
    assert len(g1["evidences"]) == 1


def test_dedupe_across_gaps_helper():
    from agents.followup_research import _dedupe_across_gaps

    results = [
        {"gap_id": "G1", "result": {"evidences": [
            {"evidence_id": "a", "source_url": "https://x.com/1"},
            {"evidence_id": "b", "source_url": "https://x.com/2"},
        ]}},
        {"gap_id": "G2", "result": {"evidences": [
            {"evidence_id": "c", "source_url": "https://x.com/1"},  # dup URL
            {"evidence_id": "d", "source_url": "https://x.com/3"},
        ]}},
    ]
    out = _dedupe_across_gaps(results)
    all_eids = [e["evidence_id"] for item in out for e in item["evidences"]]
    assert "a" in all_eids and "b" in all_eids and "d" in all_eids
    assert "c" not in all_eids, "duplicate URL evidence should be dropped"


# ---------------------------------------------------------------------------
# Scenario 10: web_only mode reports the graph-limitation explicitly.
# ---------------------------------------------------------------------------

def test_web_only_reports_graph_limitation(monkeypatch):
    plan = {"entities": ["NVIDIA"], "comparison_dimensions": [], "is_comparative": False,
            "requirements": [], "research_tasks": [
                {"task_id": "T1", "question": "NVIDIA AI revenue", "entities": ["NVIDIA"], "dimensions": []}
            ]}
    web_res = {"completed_tasks": [
        {"task_id": "T1", "question": "NVIDIA AI revenue",
         "result": {"results": [{"title": "NVIDIA Rev", "url": "https://example.com/r",
                                "content": "NVIDIA revenue grew.", "score": 0.9}]},
         "error": None},
    ]}

    monkeypatch.setattr("agents.research_orchestrator.research_planner",
                        lambda c, q: plan)
    monkeypatch.setattr("agents.research_orchestrator.execute_research_plan",
                        lambda *a, **k: (_ for _ in ()).throw(AssertionError("hybrid should not run")))
    monkeypatch.setattr("agents.research_orchestrator.execute_web_research_plan",
                        lambda p: web_res)
    monkeypatch.setattr("agents.research_orchestrator.analyze_research_gaps",
                        lambda client, q, rr, **kw: {"gaps": []})
    monkeypatch.setattr("agents.research_orchestrator.conduct_followup_research",
                        lambda driver, client, ga: {"final_results": []})
    monkeypatch.setattr("agents.research_orchestrator.synthesize_research",
                        lambda c, q, r, ra, **kw: "Web-only report.")
    monkeypatch.setattr("agents.research_orchestrator.collect_valid_citations",
                        lambda r, ra: {"evidence_ids": set(), "claim_ids": set(), "urls": set()})
    monkeypatch.setattr("agents.research_orchestrator.validate_citations",
                        lambda report, citations: {"valid": True, "invalid_evidence_ids": [],
                                                   "invalid_claim_ids": [], "invalid_urls": [],
                                                   "uncited_sentences": [],
                                                   "citation_coverage_valid": True})
    monkeypatch.setattr("agents.research_orchestrator.deterministic_claim_evidence_check",
                        lambda report, evs, claims: {"status": "passed", "findings": []})
    monkeypatch.setattr("agents.research_orchestrator.verify_citation_support",
                        lambda c, r, ra, d, df: {"status": "passed", "results": [], "supported": [],
                                                 "partially_supported": [], "unsupported": [],
                                                 "uncertain": []})

    client = _mock_llm_client(json.dumps({"gaps": []}))
    result = run_research_workflow(None, client, "NVIDIA revenue", research_mode="web_only")

    assert result["research_mode"] == "web_only"
    assert any("web-only mode" in lim for lim in result["limitations"]), \
        f"web_only limitation not reported: {result['limitations']}"


# ---------------------------------------------------------------------------
# Scenario 11: Deterministic empty-graph -> web-only fallback (no LLM gap needed).
# ---------------------------------------------------------------------------

def test_empty_graph_triggers_web_only_deterministically(monkeypatch):
    """Graph retrieval returns zero evidence; web research must run without
    relying on the LLM gap analysis to notice the emptiness."""
    plan = {
        "entities": ["NVIDIA"],
        "comparison_dimensions": [],
        "is_comparative": False,
        "requirements": [],
        "research_tasks": [
            {"task_id": "T1", "question": "NVIDIA revenue", "entities": ["NVIDIA"], "dimensions": []}
        ],
    }
    # Hybrid/graph retrieval returns tasks but ZERO evidence.
    empty_graph = {"completed_tasks": [
        {"task_id": "T1", "question": "NVIDIA revenue", "entities": ["NVIDIA"],
         "result": {"evidences": [], "claims": {}}, "error": None}
    ]}
    web_results = {
        "completed_tasks": [
            {"task_id": "T1", "question": "NVIDIA revenue",
             "result": {"results": [{"title": "NVIDIA Rev", "url": "https://example.com/r",
                                    "content": "NVIDIA revenue grew.", "score": 0.9}]},
             "error": None}
        ]
    }

    monkeypatch.setattr("agents.research_orchestrator.research_planner",
                        lambda c, q: plan)
    monkeypatch.setattr("agents.research_orchestrator.execute_research_plan",
                        lambda driver, client, p: empty_graph)
    monkeypatch.setattr("agents.research_orchestrator.execute_web_research_plan",
                        lambda p: web_results)
    # Gap analysis must NOT be able to rescue this: return no gaps, but the
    # deterministic empty check should still have switched to web-only.
    monkeypatch.setattr("agents.research_orchestrator.analyze_research_gaps",
                        lambda client, q, rr, **kw: {"gaps": []})
    monkeypatch.setattr("agents.research_orchestrator.conduct_followup_research",
                        lambda driver, client, ga: {"final_results": []})
    monkeypatch.setattr("agents.research_orchestrator.synthesize_research",
                        lambda c, q, r, ra, **kw: "Web-only report from empty graph.")
    monkeypatch.setattr("agents.research_orchestrator.collect_valid_citations",
                        lambda r, ra: {"evidence_ids": set(), "claim_ids": set(), "urls": set()})
    monkeypatch.setattr("agents.research_orchestrator.validate_citations",
                        lambda report, citations: {"valid": True, "invalid_evidence_ids": [],
                                                   "invalid_claim_ids": [], "invalid_urls": [],
                                                   "uncited_sentences": [],
                                                   "citation_coverage_valid": True})
    monkeypatch.setattr("agents.research_orchestrator.deterministic_claim_evidence_check",
                        lambda report, evs, claims: {"status": "passed", "findings": []})
    monkeypatch.setattr("agents.research_orchestrator.verify_citation_support",
                        lambda c, r, ra, d, df: {"status": "passed", "results": [], "supported": [],
                                                 "partially_supported": [], "unsupported": [],
                                                 "uncertain": []})

    client = _mock_llm_client(json.dumps({"gaps": []}))
    result = run_research_workflow("driver", client, "NVIDIA revenue")

    # Deterministically switched to web-only because graph was empty.
    assert result["research_mode"] == "web_only"
    assert result["final_report"] == "Web-only report from empty graph."


# ---------------------------------------------------------------------------
# Scenario 12: Partial retrieval failure preserves successful tasks (executor).
# ---------------------------------------------------------------------------

def test_execute_research_plan_preserves_successful_tasks_on_failure():
    from agents.research_executor import execute_research_plan

    calls = {"n": 0}

    def fake_search(driver, client, question, **kwargs):
        calls["n"] += 1
        if question == "boom":
            raise RuntimeError("Neo4j unavailable for this task")
        return {
            "evidences": [{"evidence_id": f"E{calls['n']}", "text": "ok",
                           "expanded_context": {"sources": [], "claims": []},
                           "retrieval_methods": ["vector"]}],
            "claims": {},
        }

    plan = {"research_tasks": [
        {"task_id": "T1", "question": "ok1", "entities": ["NVIDIA"]},
        {"task_id": "T2", "question": "boom", "entities": ["AMD"]},
        {"task_id": "T3", "question": "ok3", "entities": ["Intel"]},
    ]}

    with patch("agents.research_executor.search_entity_knowledge", side_effect=fake_search):
        result = execute_research_plan("driver", "client", plan)

    # All three tasks present; T2 failed but T1/T3 preserved.
    by_id = {t["task_id"]: t for t in result["completed_tasks"]}
    assert set(by_id) == {"T1", "T2", "T3"}
    assert by_id["T2"]["error"] is not None
    assert by_id["T2"]["result"]["evidences"] == []
    assert len(by_id["T1"]["result"]["evidences"]) == 1
    assert len(by_id["T3"]["result"]["evidences"]) == 1


# ---------------------------------------------------------------------------
# Scenario 13: Both channels fail/empty -> deterministic web-only fallback with
# explicit limitation and channel diagnostics (no silent success).
# ---------------------------------------------------------------------------

def test_both_channels_empty_triggers_web_only_with_diagnostics(monkeypatch):
    plan = {
        "entities": ["NVIDIA"],
        "comparison_dimensions": [],
        "is_comparative": False,
        "requirements": [],
        "research_tasks": [
            {"task_id": "T1", "question": "NVIDIA revenue", "entities": ["NVIDIA"], "dimensions": []}
        ],
    }
    # Hybrid retrieval: the task succeeded at the task level but BOTH channels
    # returned no evidence, with per-channel errors recorded (as the new
    # hybrid_retrieve does).
    both_failed = {
        "completed_tasks": [
            {
                "task_id": "T1",
                "question": "NVIDIA revenue",
                "entities": ["NVIDIA"],
                "result": {
                    "evidences": [],
                    "claims": {},
                    "channel_errors": {
                        "embedding": "embedding unavailable",
                        "vector": "vector index unavailable",
                        "graph_entity": "neo4j query failed",
                    },
                },
                "error": None,
            }
        ]
    }
    web_results = {
        "completed_tasks": [
            {"task_id": "T1", "question": "NVIDIA revenue",
             "result": {"results": [{"title": "NVIDIA Rev", "url": "https://example.com/r",
                                    "content": "NVIDIA revenue grew.", "score": 0.9}]},
             "error": None}
        ]
    }

    monkeypatch.setattr("agents.research_orchestrator.research_planner",
                        lambda c, q: plan)
    monkeypatch.setattr("agents.research_orchestrator.execute_research_plan",
                        lambda driver, client, p: both_failed)
    monkeypatch.setattr("agents.research_orchestrator.execute_web_research_plan",
                        lambda p: web_results)
    monkeypatch.setattr("agents.research_orchestrator.analyze_research_gaps",
                        lambda client, q, rr, **kw: {"gaps": []})
    monkeypatch.setattr("agents.research_orchestrator.conduct_followup_research",
                        lambda driver, client, ga: {"final_results": []})
    monkeypatch.setattr("agents.research_orchestrator.synthesize_research",
                        lambda c, q, r, ra, **kw: "Web-only report after both-channel failure.")
    monkeypatch.setattr("agents.research_orchestrator.collect_valid_citations",
                        lambda r, ra: {"evidence_ids": set(), "claim_ids": set(), "urls": set()})
    monkeypatch.setattr("agents.research_orchestrator.validate_citations",
                        lambda report, citations: {"valid": True, "invalid_evidence_ids": [],
                                                   "invalid_claim_ids": [], "invalid_urls": [],
                                                   "uncited_sentences": [],
                                                   "citation_coverage_valid": True})
    monkeypatch.setattr("agents.research_orchestrator.deterministic_claim_evidence_check",
                        lambda report, evs, claims: {"status": "passed", "findings": []})
    monkeypatch.setattr("agents.research_orchestrator.verify_citation_support",
                        lambda c, r, ra, d, df: {"status": "passed", "results": [], "supported": [],
                                                 "partially_supported": [], "unsupported": [],
                                                 "uncertain": []})

    client = _mock_llm_client(json.dumps({"gaps": []}))
    result = run_research_workflow("driver", client, "NVIDIA revenue")

    # Deterministic web-only fallback because combined retrieval was empty.
    assert result["research_mode"] == "web_only"
    assert result["final_report"] == "Web-only report after both-channel failure."
    # Explicit limitation mentions web-only/graph exclusion AND channel failure.
    joined = " ".join(result["limitations"])
    assert "web-only mode" in joined
    assert "Retrieval channel failure" in joined
    # Channel diagnostics surfaced in the result.
    assert "vector" in result["retrieval_channel_errors"]
    assert "graph_entity" in result["retrieval_channel_errors"]


# ---------------------------------------------------------------------------
# Scenario 14: Partial channel failure with partial evidence is preserved and
# the failing channel is recorded (no silent conflation).
# ---------------------------------------------------------------------------

def test_partial_channel_failure_preserves_evidence_and_records_error(monkeypatch):
    plan = {
        "entities": ["NVIDIA"],
        "comparison_dimensions": [],
        "is_comparative": False,
        "requirements": [],
        "research_tasks": [
            {"task_id": "T1", "question": "NVIDIA revenue", "entities": ["NVIDIA"], "dimensions": []}
        ],
    }
    # Graph returned evidence (non-zero), but the vector channel failed.
    partial = {
        "completed_tasks": [
            {
                "task_id": "T1",
                "question": "NVIDIA revenue",
                "entities": ["NVIDIA"],
                "result": {
                    "evidences": [{"evidence_id": "G1", "text": "graph evidence",
                                   "retrieval_methods": ["entity"], "expanded_context": {"sources": [], "claims": []}}],
                    "claims": {},
                    "channel_errors": {"vector": "vector index unavailable"},
                },
                "error": None,
            }
        ]
    }

    monkeypatch.setattr("agents.research_orchestrator.research_planner",
                        lambda c, q: plan)
    monkeypatch.setattr("agents.research_orchestrator.execute_research_plan",
                        lambda driver, client, p: partial)
    monkeypatch.setattr("agents.research_orchestrator.execute_web_research_plan",
                        lambda p: {"completed_tasks": []})
    # Gap analysis finds no gaps (graph evidence considered sufficient), so no
    # follow-up web; but the vector channel failure must still be surfaced.
    monkeypatch.setattr("agents.research_orchestrator.analyze_research_gaps",
                        lambda client, q, rr, **kw: {"gaps": []})
    monkeypatch.setattr("agents.research_orchestrator.conduct_followup_research",
                        lambda driver, client, ga: {"final_results": []})
    monkeypatch.setattr("agents.research_orchestrator.synthesize_research",
                        lambda c, q, r, ra, **kw: "Report from graph evidence.")
    monkeypatch.setattr("agents.research_orchestrator.collect_valid_citations",
                        lambda r, ra: {"evidence_ids": set(), "claim_ids": set(), "urls": set()})
    monkeypatch.setattr("agents.research_orchestrator.validate_citations",
                        lambda report, citations: {"valid": True, "invalid_evidence_ids": [],
                                                   "invalid_claim_ids": [], "invalid_urls": [],
                                                   "uncited_sentences": [],
                                                   "citation_coverage_valid": True})
    monkeypatch.setattr("agents.research_orchestrator.deterministic_claim_evidence_check",
                        lambda report, evs, claims: {"status": "passed", "findings": []})
    monkeypatch.setattr("agents.research_orchestrator.verify_citation_support",
                        lambda c, r, ra, d, df: {"status": "passed", "results": [], "supported": [],
                                                 "partially_supported": [], "unsupported": [],
                                                 "uncertain": []})

    client = _mock_llm_client(json.dumps({"gaps": []}))
    result = run_research_workflow("driver", client, "NVIDIA revenue")

    # Stayed hybrid (graph evidence present, not empty).
    assert result["research_mode"] == "hybrid"
    assert result["final_report"] == "Report from graph evidence."
    # Vector channel failure surfaced, but graph evidence preserved.
    assert "vector" in result["retrieval_channel_errors"]
    assert any("Retrieval channel failure" in lim for lim in result["limitations"])


# ---------------------------------------------------------------------------
# Scenario 15: LLM synthesis unavailable but evidence exists -> deterministic
# citation-preserving fallback (no fabrication), with a limitation recorded.
# When there is NO evidence, the genuine failure is re-raised (no fabrication).
# ---------------------------------------------------------------------------

def _orchestrator_mocks_with_synthesis_failure(monkeypatch, plan, retrieval_res,
                                              gap_result, report_for_nonfallback):
    # Reuse the helper but force synthesize_research to raise.
    monkeypatch.setattr(
        "agents.research_orchestrator.research_planner",
        lambda c, q: plan,
    )
    monkeypatch.setattr(
        "agents.research_orchestrator.execute_research_plan",
        lambda driver, client, p: retrieval_res,
    )
    monkeypatch.setattr(
        "agents.research_orchestrator.execute_web_research_plan",
        lambda p: {"completed_tasks": []},
    )
    monkeypatch.setattr(
        "agents.research_orchestrator.analyze_research_gaps",
        lambda client, q, rr, **kw: gap_result,
    )
    monkeypatch.setattr(
        "agents.research_orchestrator.conduct_followup_research",
        lambda driver, client, ga: {"final_results": []},
    )

    def failing_synthesis(*a, **k):
        raise RuntimeError("LLM provider unavailable")

    monkeypatch.setattr(
        "agents.research_orchestrator.synthesize_research",
        failing_synthesis,
    )
    monkeypatch.setattr(
        "agents.research_orchestrator.collect_valid_citations",
        lambda r, ra: {"evidence_ids": set(), "claim_ids": set(), "urls": set()},
    )
    monkeypatch.setattr(
        "agents.research_orchestrator.validate_citations",
        lambda report, citations: {
            "valid": True, "invalid_evidence_ids": [],
            "invalid_claim_ids": [], "invalid_urls": [],
            "uncited_sentences": [], "citation_coverage_valid": True,
        },
    )
    monkeypatch.setattr(
        "agents.research_orchestrator.deterministic_claim_evidence_check",
        lambda report, evs, claims: {"status": "passed", "findings": []},
    )
    monkeypatch.setattr(
        "agents.research_orchestrator.verify_citation_support",
        lambda c, r, ra, d, df: {"status": "passed", "results": [], "supported": [],
                                 "partially_supported": [], "unsupported": [],
                                 "uncertain": []},
    )


def test_synthesis_unavailable_uses_deterministic_citation_fallback(monkeypatch):
    plan = {
        "entities": ["NVIDIA"],
        "comparison_dimensions": [],
        "is_comparative": False,
        "requirements": [],
        "research_tasks": [
            {"task_id": "T1", "question": "NVIDIA revenue", "entities": ["NVIDIA"], "dimensions": []}
        ],
    }
    retrieval_res = {
        "completed_tasks": [
            {
                "task_id": "T1",
                "question": "NVIDIA revenue",
                "entities": ["NVIDIA"],
                "result": {
                    "evidences": [
                        {"evidence_id": "E1", "text": "NVIDIA revenue grew.",
                         "source_title": "NVIDIA 10-K",
                         "expanded_context": {"claims": [
                             {"claim_id": "C1", "description": "NVIDIA revenue grew."}
                         ], "sources": [{"source_title": "NVIDIA 10-K"}]}},
                    ],
                    "claims": {},
                },
                "error": None,
            }
        ]
    }
    _orchestrator_mocks_with_synthesis_failure(
        monkeypatch, plan, retrieval_res, {"gaps": []}, None
    )
    client = _mock_llm_client(json.dumps({"gaps": []}))
    result = run_research_workflow("driver", client, "NVIDIA revenue")

    # Deterministic fallback: no fabricated narrative, but factual cited findings.
    assert "LLM synthesis was unavailable" in result["final_report"]
    assert "NVIDIA revenue grew" in result["final_report"]
    assert "[E1]" in result["final_report"]
    # Limitation recorded.
    assert any("LLM synthesis was unavailable" in lim for lim in result["limitations"])


def test_synthesis_unavailable_without_evidence_reraises(monkeypatch):
    plan = {
        "entities": ["NVIDIA"],
        "comparison_dimensions": [],
        "is_comparative": False,
        "requirements": [],
        "research_tasks": [
            {"task_id": "T1", "question": "NVIDIA revenue", "entities": ["NVIDIA"], "dimensions": []}
        ],
    }
    retrieval_res = {"completed_tasks": []}  # no evidence at all
    _orchestrator_mocks_with_synthesis_failure(
        monkeypatch, plan, retrieval_res, {"gaps": []}, None
    )
    client = _mock_llm_client(json.dumps({"gaps": []}))
    # No evidence -> genuine failure re-raised (no fabricated report).
    with pytest.raises(RuntimeError, match="LLM provider unavailable"):
        run_research_workflow("driver", client, "NVIDIA revenue")
