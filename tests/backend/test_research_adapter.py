
from backend.core.research_adapter import (
    _build_requirement_evidence_map,
    _collect_retrieval_items,
    extract_web_only_artifacts,
    extract_workflow_artifacts,
)
from backend.schemas.research import ResearchResponse


def test_extract_web_only_artifacts():
    workflow_result = {
        "research_plan": {
            "research_tasks": [
                {
                    "task_id": "T1",
                    "question": "What are NVIDIA's AI products?",
                    "priority": 1,
                }
            ]
        },
        "initial_results": {
            "completed_tasks": [
                {
                    "task_id": "T1",
                    "result": {
                        "results": [
                            {
                                "url": "https://example.com/nvidia",
                                "title": "NVIDIA AI",
                                "content": "NVIDIA develops AI infrastructure.",
                            },
                            {
                                "url": "https://example.com/nvidia",
                                "title": "NVIDIA AI duplicate",
                                "content": "Duplicate source.",
                            },
                        ]
                    },
                }
            ]
        },
        "gap_analysis": {"gaps": []},
        "followup_results": {"final_results": []},
        "final_report": (
            "NVIDIA develops AI infrastructure "
            "https://example.com/nvidia"
        ),
    }

    result = extract_web_only_artifacts(
        "Analyse NVIDIA",
        workflow_result,
    )

    # Validate the complete response against the API schema.
    response = ResearchResponse(**result)

    assert response.status == "completed"
    assert response.query == "Analyse NVIDIA"

    # Duplicate URLs must produce only one reference.
    assert len(response.references) == 1
    assert response.references[0].url == "https://example.com/nvidia"

    # Findings must reference the corresponding source.
    assert len(response.key_findings) == 1
    assert response.key_findings[0].citation_indices == [1]

    # Web-only mode must not fabricate Neo4j evidence or graph data.
    assert response.evidences == []
    assert response.knowledge_graph.nodes == []
    assert response.knowledge_graph.edges == []


def _make_evidence_record(eid, text, source_title, source_url, task_ids=None, score=0.9, rerank_score=4.0, citation_index=None):
    return {
        "evidence_id": eid,
        "text": text,
        "expanded_context": {
            "evidence_text": text,
            "claims": [],
            "sources": [{"source_title": source_title, "source_url": source_url}],
        },
        "source_title": source_title,
        "source_url": source_url,
        "score": score,
        "rerank_score": rerank_score,
        "citation_index": None,
        "section": None,
        "page_number": None,
        "evidence_type": "direct_quote",
        "retrieval_methods": ["vector"],
        "task_ids": task_ids or [],
        "gap_ids": [],
        "citation_index": citation_index,
    }


def _make_claim_record(cid, eid, text, subject, object_):
    return {
        "claim_id": cid,
        "description": text,
        "predicate": "related_to",
        "subject": subject,
        "object": object_,
        "evidence_id": eid,
        "evidence_text": text,
    }


def test_claims_do_not_inflate_evidence_bundle():
    """15 actual evidence records + thousands of claim associations must
    produce exactly 15 evidence entries (no claim-derived inflation)."""
    completed_tasks = [
        {
            "task_id": "T1",
            "question": "NVIDIA revenue?",
            "entities": ["NVIDIA"],
            "result": {
                "evidences": [
                    _make_evidence_record(
                        f"evidence_{i:04d}",
                        f"NVIDIA evidence {i}",
                        "NVIDIA 10-K",
                        f"https://sec.gov/nvidia-{i}",
                    )
                    for i in range(15)
                ],
                "claims": {
                    f"claim_{i:04d}": _make_claim_record(
                        f"claim_{i:04d}",
                        f"evidence_{i % 15:04d}",
                        f"claim text {i}",
                        "NVIDIA",
                        "revenue",
                    )
                    for i in range(3000)
                },
            },
        }
    ]

    evidences_by_id, claims_by_id = _collect_retrieval_items(completed_tasks, [])

    # Exactly 15 evidence records — thousands of claims must not inflate.
    assert len(evidences_by_id) == 15, f"expected 15 evidences, got {len(evidences_by_id)}"
    # All 3000 claims remain independently accessible.
    assert len(claims_by_id) == 3000, f"expected 3000 claims, got {len(claims_by_id)}"


def test_duplicate_evidence_dedupes_preserves_task_associations():
    """The same evidence_id appearing across multiple tasks must deduplicate
    to one entry while preserving both task associations."""
    shared_ev = _make_evidence_record(
        "evidence_shared",
        "Shared evidence text",
        "Source",
        "https://example.com/shared",
    )
    completed_tasks = [
        {
            "task_id": "T1",
            "question": "Task 1?",
            "entities": ["NVIDIA"],
            "result": {"evidences": [shared_ev], "claims": {}},
        },
        {
            "task_id": "T2",
            "question": "Task 2?",
            "entities": ["AMD"],
            "result": {"evidences": [shared_ev], "claims": {}},
        },
    ]

    evidences_by_id, claims_by_id = _collect_retrieval_items(completed_tasks, [])

    # Deduplicated to one evidence record.
    assert len(evidences_by_id) == 1
    entry = evidences_by_id["evidence_shared"]
    # Both task associations preserved.
    assert set(entry["task_ids"]) == {"T1", "T2"}
    # No claims were created.
    assert len(claims_by_id) == 0


def test_claims_remain_independently_accessible():
    """Claims must remain separately accessible in claims_by_id after
    evidence collection, with their evidence_id associations intact."""
    completed_tasks = [
        {
            "task_id": "T1",
            "question": "NVIDIA revenue?",
            "entities": ["NVIDIA"],
            "result": {
                "evidences": [
                    _make_evidence_record("evidence_0001", "NVIDIA evidence", "NVIDIA 10-K", "https://sec.gov/nvidia-1")
                ],
                "claims": {
                    "claim_0001": _make_claim_record(
                        "claim_0001", "evidence_0001", "NVIDIA grew revenue", "NVIDIA", "revenue"
                    ),
                    "claim_0002": _make_claim_record(
                        "claim_0002", "evidence_0001", "NVIDIA beat estimates", "NVIDIA", "earnings"
                    ),
                },
            },
        }
    ]

    evidences_by_id, claims_by_id = _collect_retrieval_items(completed_tasks, [])

    # Only one evidence record.
    assert len(evidences_by_id) == 1
    # Claims are separate and accessible.
    assert "claim_0001" in claims_by_id
    assert "claim_0002" in claims_by_id
    assert claims_by_id["claim_0001"]["evidence_id"] == "evidence_0001"
    assert claims_by_id["claim_0001"]["subject"] == "NVIDIA"
    assert claims_by_id["claim_0002"]["predicate"] == "related_to"


def test_tavily_normalized_evidence_retained():
    """Normalized Tavily evidence from follow-up items must still be
    collected, deduplicated, and available to the evidence bundle."""
    followup_items = [
        {
            "gap_id": "G1",
            "task_id": None,
            "result": {"evidences": [], "claims": {}},
            "normalized_evidence": [
                {
                    "evidence_id": "tavily_ev_001",
                    "text": "Tavily web evidence about Amazon AI.",
                    "source_title": "Amazon Blog",
                    "source_url": "https://aws.amazon.com/blog/",
                    "score": 0.85,
                    "rerank_score": 7.5,
                    "retrieval_methods": ["tavily"],
                },
                {
                    "evidence_id": "tavily_ev_001",
                    "text": "Tavily web evidence about Amazon AI duplicate.",
                    "source_title": "Amazon Blog",
                    "source_url": "https://aws.amazon.com/blog/",
                    "score": 0.82,
                    "rerank_score": 6.0,
                    "retrieval_methods": ["tavily"],
                },
            ],
        }
    ]

    evidences_by_id, claims_by_id = _collect_retrieval_items([], followup_items)

    # Deduped to one Tavily evidence record.
    assert len(evidences_by_id) == 1
    entry = evidences_by_id["tavily_ev_001"]
    assert "tavily" in entry["retrieval_methods"]
    assert entry["gap_ids"] == ["G1"]


def test_requirement_evidence_mapping_continues_working():
    """Requirement-to-evidence mapping must still resolve via task evidence
    and gap evidence after the evidence-bundle fix."""
    completed_tasks = [
        {
            "task_id": "T1",
            "question": "Alphabet revenue?",
            "entities": ["Alphabet"],
            "result": {
                "evidences": [
                    _make_evidence_record("evidence_alpha_1", "Alphabet revenue grew", "Alphabet 10-K", "https://abc.xyz/1")
                ],
                "claims": {},
            },
        }
    ]
    followup_items = []
    gap_analysis_raw = {
        "gaps": [
            {
                "gap_id": "G1",
                "req_id": "R1",
                "task_id": "T1",
                "missing_area": "Alphabet revenue growth",
                "research_question": "How did Alphabet revenue grow?",
                "priority": 1,
            }
        ]
    }
    followup_results_raw = {"final_results": followup_items}
    initial_results_raw = {"completed_tasks": completed_tasks}

    req_to_evidence = _build_requirement_evidence_map(
        initial_results_raw, gap_analysis_raw, followup_results_raw
    )

    # Requirement R1 should map to the evidence from task T1.
    assert "R1" in req_to_evidence
    assert "evidence_alpha_1" in req_to_evidence["R1"]


def test_extract_workflow_artifacts_with_large_claims_pool():
    """Full workflow extraction with 15 evidences + thousands of claims
    must not inflate the evidence bundle; downstream fields must survive."""
    driver = None

    completed_tasks = [
        {
            "task_id": "T1",
            "question": "NVIDIA revenue?",
            "entities": ["NVIDIA"],
            "result": {
                "evidences": [
                    _make_evidence_record(
                        f"evidence_{i:04d}",
                        f"NVIDIA evidence {i}",
                        "NVIDIA 10-K",
                        f"https://sec.gov/nvidia-{i}",
                        score=0.9,
                        rerank_score=8.0,
                        citation_index=i + 1,
                    )
                    for i in range(15)
                ],
                "claims": {
                    f"claim_{i:04d}": _make_claim_record(
                        f"claim_{i:04d}",
                        f"evidence_{i % 15:04d}",
                        f"claim text {i}",
                        "NVIDIA",
                        "revenue",
                    )
                    for i in range(5000)
                },
            },
        }
    ]

    workflow_result = {
        "research_plan": {
            "research_tasks": [
                {"task_id": "T1", "question": "NVIDIA revenue?", "entities": ["NVIDIA"], "priority": 1}
            ]
        },
        "initial_results": {
            "completed_tasks": [
                {"task_id": "T1", "question": "NVIDIA revenue?", "result": completed_tasks[0]["result"]}
            ]
        },
        "gap_analysis": {"gaps": []},
        "followup_results": {"final_results": []},
        "final_report": "NVIDIA revenue grew.",
        "citation_validation": {
            "valid": True,
            "invalid_citations": [],
            "invalid_evidence_ids": [],
            "invalid_claim_ids": [],
            "invalid_urls": [],
            "valid_evidence_ids": ["evidence_0001"],
            "valid_claim_ids": [],
            "valid_urls": [],
            "uncited_source_map": {},
        },
        "semantic_validation": {
            "status": "completed",
            "results": [],
            "supported": [],
            "partially_supported": [],
            "unsupported": [],
            "uncertain": [],
        },
    }

    result = extract_workflow_artifacts(driver, "NVIDIA revenue analysis", workflow_result)

    # Evidence bundle must not be inflated by 5000 claims.
    assert len(result["evidences"]) == 15, f"expected 15 evidences, got {len(result['evidences'])}"
    # Knowledge graph was built (empty when driver is None).
    assert result["knowledge_graph"]["nodes"] == []
    assert result["knowledge_graph"]["edges"] == []
    # Citation validation survives.
    assert result["citation_validation"]["valid"] is True
    # Research process stage description reflects actual evidence count.
    synth_stage = [s for s in result["research_process"]["stages"] if s["id"] == "synthesis"][0]
    assert "15 evidence records" in synth_stage["detail"]



def test_extract_workflow_artifacts_normalizes_citations_and_appends_references():
    """Deterministic post-processing: evidence citations -> [N], references
    section appended, and a report_validation record stored."""
    driver = None

    completed_tasks = [
        {
            "task_id": "T1",
            "question": "NVIDIA revenue?",
            "entities": ["NVIDIA"],
            "result": {
                "evidences": [
                    _make_evidence_record(
                        "evidence_0001", "NVIDIA revenue grew.", "NVIDIA 10-K",
                        "https://sec.gov/nvidia-1", rerank_score=8.0, citation_index=1,
                    ),
                    _make_evidence_record(
                        "evidence_0002", "NVIDIA launched GPUs.", "NVIDIA Press",
                        "https://nvidia.com/press", rerank_score=7.0, citation_index=2,
                    ),
                ],
                "claims": {},
            },
        }
    ]

    workflow_result = {
        "research_plan": {
            "research_tasks": [
                {"task_id": "T1", "question": "NVIDIA revenue?", "entities": ["NVIDIA"], "priority": 1}
            ],
            "requirements": [
                {"req_id": "R1", "description": "NVIDIA revenue", "category": "financial"},
            ],
        },
        "initial_results": {
            "completed_tasks": [
                {"task_id": "T1", "question": "NVIDIA revenue?", "result": completed_tasks[0]["result"]}
            ],
        },
        "gap_analysis": {
            "gaps": [
                # Deterministic requirement->task->evidence linkage: the gap
                # carries req_id R1 and task_id T1, which chain to the initial
                # task's evidence records.
                {"gap_id": "G1", "req_id": "R1", "task_id": "T1",
                 "research_question": "NVIDIA revenue?", "priority": 1}
            ]
        },
        "followup_results": {"final_results": []},
        "final_report": (
            "NVIDIA revenue grew [evidence_0001] and it launched GPUs [evidence_0002]."
        ),
        "citation_validation": {"valid": True},
        "semantic_validation": {"status": "completed"},
    }

    result = extract_workflow_artifacts(driver, "NVIDIA revenue analysis", workflow_result)

    report = result["final_report"]
    # Inline citations converted to stable numbers matching reference order.
    assert "[evidence_001]" not in report
    assert "[evidence_002]" not in report
    assert "[1]" in report and "[2]" in report
    # A numbered References section with clean clickable URLs appended.
    assert "## References" in report
    assert "<https://sec.gov/nvidia-1>" in report
    assert "<https://nvidia.com/press>" in report

    # Validation recorded and clean.
    rv = result["citation_validation"].get("report_validation")
    assert rv is not None
    assert rv["is_valid"] is True
    assert rv["errors"] == []

    # Requirement sufficiency metadata is attached deterministically.
    req = result["requirements"][0]
    assert req["req_id"] == "R1"
    suff = req.get("sufficiency")
    assert suff is not None
    assert suff["evidence_count"] == 2
    assert suff["distinct_source_count"] == 2
    assert suff["has_sufficient_metadata"] is True
