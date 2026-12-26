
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


def test_extract_workflow_artifacts_normalizes_tavily_and_url_citations():
    """Adapter normalizes web-style evidence citations ([tavily_...] and bracketed
    URLs) to [N] and appends a References section; no raw ids / empty brackets."""
    completed_tasks = [
        {
            "task_id": "T1",
            "question": "NVIDIA Rubin vs Blackwell",
            "entities": ["NVIDIA"],
            "result": {
                "evidences": [
                    _make_evidence_record(
                        "tavily_aaaa1111", "Rubin is a new GPU architecture.",
                        "NVIDIA Rubin Blog", "https://nvidia.com/blog/rubin",
                        citation_index=1,
                    ),
                    _make_evidence_record(
                        "evidence_0042", "Blackwell Ultra is the prior flagship.",
                        "NVIDIA Blackwell Blog", "https://nvidia.com/blog/blackwell",
                        citation_index=2,
                    ),
                ],
                "claims": {},
            },
        }
    ]
    workflow_result = {
        "research_plan": {
            "research_tasks": [
                {"task_id": "T1", "question": "NVIDIA Rubin vs Blackwell", "entities": ["NVIDIA"], "priority": 1}
            ],
            "requirements": [{"req_id": "R1", "description": "Rubin vs Blackwell", "category": "technology"}],
        },
        "initial_results": {"completed_tasks": completed_tasks},
        "gap_analysis": {"gaps": []},
        "followup_results": {"final_results": []},
        "final_report": (
            "NVIDIA's Rubin architecture is a new GPU platform [tavily_aaaa1111]. "
            "Blackwell Ultra remains the prior flagship [evidence_0042] and is "
            "detailed at [https://nvidia.com/blog/rubin]."
        ),
        "citation_validation": {"valid": True},
        "semantic_validation": {"status": "completed"},
    }

    result = extract_workflow_artifacts(None, "NVIDIA Rubin vs Blackwell", workflow_result)

    report = result["final_report"]
    body = report.split("## References")[0]
    # No raw evidence ids or empty brackets remain in prose.
    assert "tavily_" not in body
    assert "evidence_0042" not in body
    assert "[]" not in body
    # Numbered citations present, numbering matches references order.
    assert "[1]" in body and "[2]" in body
    # References section has clean clickable URLs for both sources.
    assert "<https://nvidia.com/blog/rubin>" in report
    assert "<https://nvidia.com/blog/blackwell>" in report
    # Validation recorded and clean.
    rv = result["citation_validation"].get("report_validation")
    assert rv is not None and rv["is_valid"] is True, (rv or {}).get("errors")


def test_extract_workflow_artifacts_removes_unresolved_questions_section():
    """A trailing 'Unresolved Questions' section is stripped deterministically;
    limitations remain in the body and no such section is returned."""
    completed_tasks = [
        {
            "task_id": "T1",
            "question": "Anthropic partnerships",
            "entities": ["Anthropic"],
            "result": {
                "evidences": [
                    _make_evidence_record(
                        "evidence_0001", "Anthropic partnered with NVIDIA.",
                        "Anthropic News", "https://anthropic.com/news/1",
                        citation_index=1,
                    ),
                ],
                "claims": {},
            },
        }
    ]
    workflow_result = {
        "research_plan": {
            "research_tasks": [
                {"task_id": "T1", "question": "Anthropic partnerships", "entities": ["Anthropic"], "priority": 1}
            ],
            "requirements": [],
        },
        "initial_results": {"completed_tasks": completed_tasks},
        "gap_analysis": {"gaps": []},
        "followup_results": {"final_results": []},
        "final_report": (
            "Anthropic has partnerships [evidence_0001].\n\n"
            "## Unresolved Questions\n"
            "- What equity stake did Anthropic receive?\n"
            "- Which other partners are involved?\n"
        ),
        "citation_validation": {"valid": True},
        "semantic_validation": {"status": "completed"},
    }

    result = extract_workflow_artifacts(None, "Anthropic partnerships", workflow_result)
    report = result["final_report"]
    assert "Unresolved Questions" not in report
    assert "open questions" not in report.lower()
    # The supported finding remains.
    assert "Anthropic has partnerships" in report
    assert "[1]" in report
    # References section present and cites the one source.
    assert "## References" in report
    assert "<https://anthropic.com/news/1>" in report


def test_displayed_references_are_cited_only_and_preserve_numbering():
    """displayed_references contains exactly the cited sources (not unused
    retrieved ones) and keeps the original inline numbering."""
    completed_tasks = [
        {
            "task_id": "T1",
            "question": "multi",
            "entities": ["X"],
            "result": {
                "evidences": [
                    _make_evidence_record("evidence_0001", "claim one", "Src A", "https://a.com", citation_index=1),
                    _make_evidence_record("evidence_0002", "unused retrieved", "Src Unused", "https://unused.com", citation_index=2),
                    _make_evidence_record("evidence_0003", "claim three", "Src C", "https://c.com", citation_index=3),
                ],
                "claims": {},
            },
        }
    ]
    workflow_result = {
        "research_plan": {
            "research_tasks": [
                {"task_id": "T1", "question": "multi", "entities": ["X"], "priority": 1}
            ],
            "requirements": [],
        },
        "initial_results": {"completed_tasks": completed_tasks},
        "gap_analysis": {"gaps": []},
        "followup_results": {"final_results": []},
        # Body cites 1 and 3, NOT 2 (the unused retrieved source).
        "final_report": "First [evidence_0001] and third [evidence_0003].",
        "citation_validation": {"valid": True},
        "semantic_validation": {"status": "completed"},
    }

    result = extract_workflow_artifacts(None, "multi", workflow_result)
    displayed = result["displayed_references"]
    displayed_indices = [r["index"] for r in displayed]
    # Only cited 1 and 3; the unused index 2 is excluded; numbering preserved.
    assert 2 not in displayed_indices, f"unused source leaked into displayed: {displayed_indices}"
    assert 1 in displayed_indices and 3 in displayed_indices
    # The References section in the report lists the same cited entries.
    assert "<https://a.com>" in result["final_report"]
    assert "<https://c.com>" in result["final_report"]
    assert "<https://unused.com>" not in result["final_report"]


def test_extract_workflow_artifacts_surfaces_entity_denial_warning():
    """When the report denies evidence for an entity that actually has retrieved
    evidence, the adapter records an evidence_denied_but_present warning (does
    not fabricate or rewrite)."""
    completed_tasks = [
        {
            "task_id": "T1",
            "question": "Anthropic partnerships",
            "entities": ["Anthropic", "Amazon"],
            "result": {
                "evidences": [
                    _make_evidence_record(
                        "evidence_0001", "Anthropic partnered with Amazon.",
                        "Amazon Press", "https://amazon.com/news/1",
                        citation_index=1,
                    ),
                ],
                "claims": {},
            },
        }
    ]
    workflow_result = {
        "research_plan": {
            "research_tasks": [
                {"task_id": "T1", "question": "Anthropic partnerships", "entities": ["Anthropic", "Amazon"], "priority": 1}
            ],
            "requirements": [],
        },
        "initial_results": {"completed_tasks": completed_tasks},
        "gap_analysis": {"gaps": []},
        "followup_results": {"final_results": []},
        "final_report": (
            "Anthropic partnered with Amazon [evidence_0001]. "
            "Amazon evidence was not retrieved for this query."
        ),
        "citation_validation": {"valid": True},
        "semantic_validation": {"status": "completed"},
    }

    result = extract_workflow_artifacts(None, "Anthropic partnerships", workflow_result)
    rv = result["citation_validation"].get("report_validation") or {}
    codes = {w.get("code") for w in (rv.get("warnings") or [])}
    assert "evidence_denied_but_present" in codes, codes


def test_extract_workflow_artifacts_consolidates_repetitive_generic_filler():
    """A report repeating generic 'evidence not retrieved' filler across
    sections is consolidated to a single disclosure; specific findings and
    the References section are preserved, and no generic filler remains."""
    completed_tasks = [
        {
            "task_id": "T1",
            "question": "Anthropic partnerships",
            "entities": ["Anthropic", "Amazon"],
            "result": {
                "evidences": [
                    _make_evidence_record(
                        "evidence_0001", "Anthropic partnered with Amazon.",
                        "Amazon Press", "https://amazon.com/news/1",
                        citation_index=1,
                    ),
                ],
                "claims": {},
            },
        }
    ]
    workflow_result = {
        "research_plan": {
            "research_tasks": [
                {"task_id": "T1", "question": "Anthropic partnerships", "entities": ["Anthropic", "Amazon"], "priority": 1}
            ],
            "requirements": [],
        },
        "initial_results": {"completed_tasks": completed_tasks},
        "gap_analysis": {"gaps": []},
        "followup_results": {"final_results": []},
        "final_report": (
            "## Partnerships\nAnthropic partnered with Amazon [evidence_0001].\n"
            "Evidence not retrieved.\n"
            "## Investments\nInformation not available in retrieved evidence.\n"
            "## Strategy\nNo relevant evidence was retrieved.\n"
            "## Conclusion\nSummary.\n"
            "## References\n[1] Amazon Press — <https://amazon.com/news/1>\n"
        ),
        "citation_validation": {"valid": True},
        "semantic_validation": {"status": "completed"},
    }

    result = extract_workflow_artifacts(None, "Anthropic partnerships", workflow_result)
    report = result["final_report"]
    # No generic filler remains.
    assert "evidence not retrieved" not in report.lower()
    assert "information not available" not in report.lower()
    assert "no relevant evidence was retrieved" not in report.lower()
    # A single consolidated disclosure is present.
    assert report.count("_Note: Some requested information") == 1
    # Real finding and References preserved.
    assert "Anthropic partnered with Amazon" in report
    assert "<https://amazon.com/news/1>" in report


# =============================================================================
# Key Findings conciseness regression tests
# =============================================================================


def test_key_findings_are_concise_not_essays():
    """Key finding detail must be truncated to at most ~2 sentences / 260 chars,
    not the full evidence paragraph."""
    from backend.core.research_adapter import _truncate_to_sentences

    long_text = (
        "Amazon has expanded its financial commitment to Anthropic through "
        "staged investment arrangements. The initial investment was $1.25 "
        "billion in September 2023, followed by an additional $2.75 billion "
        "in March 2024, bringing the total commitment to $4 billion. "
        "This multi-billion dollar investment represents one of the largest "
        "venture investments in AI history and includes AWS compute credits "
        "valued at several hundred million dollars over multiple years. "
        "The partnership gives Anthropic preferred access to AWS Trainium "
        "and Inferentia chips for training and inference workloads."
    )
    truncated = _truncate_to_sentences(long_text, max_chars=260)
    # Should be at most 2 sentences and under the char limit.
    assert len(truncated) <= 260
    # Should end at a sentence boundary.
    assert truncated.endswith(".") or truncated.endswith("!") or truncated.endswith("?")
    # Should not contain the full multi-sentence paragraph.
    assert "multi-billion dollar investment" not in truncated
    assert "Trainium" not in truncated


def test_short_finding_preserved_as_is():
    """Findings already short enough must not be modified."""
    from backend.core.research_adapter import _truncate_to_sentences

    short = "Amazon invested $4 billion in Anthropic."
    result = _truncate_to_sentences(short, max_chars=260)
    assert result == short


def test_empty_text_returns_empty():
    from backend.core.research_adapter import _truncate_to_sentences
    assert _truncate_to_sentences("", max_chars=260) == ""


# =============================================================================
# Citation accuracy regression tests: unsupported citation removal
# =============================================================================


def _make_workflow_result(
    report: str,
    evidence_records: list[dict] | None = None,
    deterministic_findings: list[dict] | None = None,
    entities: list[str] | None = None,
) -> dict:
    """Build a minimal workflow_result for extract_workflow_artifacts."""
    return {
        "research_plan": {
            "research_tasks": [
                {
                    "task_id": "T1",
                    "question": "NVIDIA vs Amazon?",
                    "entities": entities or ["NVIDIA", "Amazon"],
                    "priority": 1,
                }
            ],
            "requirements": [],
        },
        "initial_results": {
            "completed_tasks": [
                {
                    "task_id": "T1",
                    "question": "NVIDIA vs Amazon?",
                    "result": {
                        "evidences": evidence_records or [],
                        "claims": {},
                    },
                }
            ]
        },
        "gap_analysis": {"gaps": []},
        "followup_results": {"final_results": []},
        "final_report": report,
        "citation_validation": {"valid": True},
        "semantic_validation": {"status": "completed"},
        "deterministic_findings": deterministic_findings or [],
    }


def test_unsupported_citation_removed_from_report():
    """When deterministic checking finds support_level == "unsupported"
    (entity mismatch), the citation marker is removed from the report
    before numbered conversion, preventing false attribution."""
    driver = None

    evidence_records = [
        _make_evidence_record(
            "evidence_0001",
            "NVIDIA revenue grew 30% in FY2024.",
            "NVIDIA 10-K",
            "https://sec.gov/nvidia-1",
            citation_index=1,
        ),
        _make_evidence_record(
            "evidence_0002",
            "Amazon invested $4 billion in Anthropic.",
            "Amazon Press",
            "https://amazon.com/news/1",
            citation_index=2,
        ),
    ]

    # deterministic_check found evidence_0001 does NOT support its claim
    # (entity mismatch - evidence about NVIDIA, claim about Amazon).
    deterministic_findings = [
        {
            "citation_id": "evidence_0001",
            "evidence_id": "evidence_0001",
            "support_level": "unsupported",
            "status": "mismatch",
            "mismatches": [
                {
                    "category": "entity_mismatch",
                    "claim_side": "Amazon",
                    "evidence_side": "NVIDIA",
                    "explanation": "Claim subject 'Amazon' not found as main subject in evidence.",
                    "severity": "high",
                }
            ],
        },
        # evidence_0002 is clean - direct support.
        {
            "citation_id": "evidence_0002",
            "evidence_id": "evidence_0002",
            "support_level": "direct",
            "status": "clean",
            "mismatches": [],
        },
    ]

    workflow_result = _make_workflow_result(
        report=(
            "Amazon's investment in Anthropic [evidence_0001] "
            "and the cloud partnership [evidence_0002]."
        ),
        evidence_records=evidence_records,
        deterministic_findings=deterministic_findings,
    )

    result = extract_workflow_artifacts(
        driver, "Amazon Anthropic investment", workflow_result
    )

    report = result["final_report"]
    # The unsupported citation [evidence_0001] must be removed.
    assert "[evidence_0001]" not in report
    # The supported citation [evidence_0002] must be converted to [2]
    # (keeping its original citation_index since only it remains).
    assert "[2]" in report
    # The claim text itself must be preserved.
    assert "Amazon's investment in Anthropic" in report
    assert "cloud partnership" in report
    # No dangling double spaces.
    assert "  " not in report


def test_cross_investigation_evidence_not_attributed():
    """Evidence belonging to a different investigation (different entity)
    must not be cited as supporting a claim in this investigation."""
    driver = None

    evidence_records = [
        _make_evidence_record(
            "evidence_msft",
            "Microsoft invested $13 billion in OpenAI.",
            "Microsoft 10-K",
            "https://sec.gov/microsoft-1",
            citation_index=1,
        ),
    ]

    # Deterministic check: entity mismatch - evidence about Microsoft,
    # claim about Amazon -> unsupported.
    deterministic_findings = [
        {
            "citation_id": "evidence_msft",
            "evidence_id": "evidence_msft",
            "support_level": "unsupported",
            "status": "mismatch",
            "mismatches": [
                {
                    "category": "entity_mismatch",
                    "claim_side": "Amazon",
                    "evidence_side": "Microsoft",
                    "explanation": "Claim subject 'Amazon' not found as main subject in evidence.",
                    "severity": "high",
                }
            ],
        },
    ]

    workflow_result = _make_workflow_result(
        report=(
            "Amazon's cloud commitment to Anthropic [evidence_msft] "
            "represents a strategic partnership."
        ),
        evidence_records=evidence_records,
        deterministic_findings=deterministic_findings,
    )

    result = extract_workflow_artifacts(
        driver, "Amazon Anthropic", workflow_result
    )

    report = result["final_report"]
    # Cross-investigation citation must be removed.
    assert "[evidence_msft]" not in report
    assert "evidence_msft" not in report
    # Claim text preserved.
    assert "Amazon's cloud commitment to Anthropic" in report


def test_incorrect_figures_citation_removed():
    """When evidence cites a different amount than the claim (amount_mismatch),
    support_level is "contextual" not "unsupported".  Contextual means the
    evidence does not substantively support the specific assertion, so the
    citation is removed — the claim text is preserved without false
    attribution.  Only "direct" and "partial" support levels keep citations."""
    driver = None

    evidence_records = [
        _make_evidence_record(
            "evidence_0001",
            "NVIDIA revenue was $10 billion in Q2.",
            "NVIDIA 10-K",
            "https://sec.gov/nvidia-1",
            citation_index=1,
        ),
    ]

    # Amount mismatch -> support_level = "contextual".  The evidence does not
    # substantively support the $100 billion claim, so the citation is removed.
    deterministic_findings = [
        {
            "citation_id": "evidence_0001",
            "evidence_id": "evidence_0001",
            "support_level": "contextual",
            "status": "mismatch",
            "mismatches": [
                {
                    "category": "amount_mismatch",
                    "claim_side": "$100 billion",
                    "evidence_side": "$10 billion",
                    "explanation": "Claim references $100 billion but evidence references $10 billion.",
                    "severity": "high",
                }
            ],
        },
    ]

    workflow_result = _make_workflow_result(
        report="NVIDIA revenue was $100 billion [evidence_0001].",
        evidence_records=evidence_records,
        deterministic_findings=deterministic_findings,
    )

    result = extract_workflow_artifacts(
        driver, "NVIDIA revenue", workflow_result
    )

    report = result["final_report"]
    # Contextual citation is REMOVED (not "unsupported" but still no substantive support).
    assert "evidence_0001" not in report
    assert "[1]" not in report
    # Claim text is preserved without the citation marker.
    assert "NVIDIA revenue was $100 billion" in report


def test_multiple_citations_one_unsupported():
    """With multiple citations, only the unsupported one is removed;
    valid ones are preserved and numbered."""
    driver = None

    evidence_records = [
        _make_evidence_record(
            "evidence_0001",
            "NVIDIA makes GPUs.",
            "NVIDIA Press",
            "https://nvidia.com/press",
            citation_index=1,
        ),
        _make_evidence_record(
            "evidence_0002",
            "Amazon runs AWS.",
            "Amazon Press",
            "https://amazon.com/aws",
            citation_index=2,
        ),
    ]

    # evidence_0001: entity mismatch (claim about Amazon, evidence about NVIDIA) -> unsupported
    # evidence_0002: direct support -> kept
    deterministic_findings = [
        {
            "citation_id": "evidence_0001",
            "evidence_id": "evidence_0001",
            "support_level": "unsupported",
            "status": "mismatch",
            "mismatches": [
                {
                    "category": "entity_mismatch",
                    "claim_side": "Amazon",
                    "evidence_side": "NVIDIA",
                    "explanation": "Entity mismatch.",
                    "severity": "high",
                }
            ],
        },
        {
            "citation_id": "evidence_0002",
            "evidence_id": "evidence_0002",
            "support_level": "direct",
            "status": "clean",
            "mismatches": [],
        },
    ]

    workflow_result = _make_workflow_result(
        report=(
            "Amazon makes GPUs [evidence_0001] and runs AWS [evidence_0002]."
        ),
        evidence_records=evidence_records,
        deterministic_findings=deterministic_findings,
    )

    result = extract_workflow_artifacts(
        driver, "Amazon AWS", workflow_result
    )

    report = result["final_report"]
    # Unsupported citation removed.
    assert "[evidence_0001]" not in report
    # Valid citation converted to [2] (keeping its original citation_index
    # since only evidence_0002 remains).
    assert "[2]" in report
    # Claim text for both preserved.
    assert "Amazon makes GPUs" in report
    assert "runs AWS" in report


def test_valid_direct_citation_preserved():
    """When deterministic checking finds support_level == "direct",
    the citation is preserved and converted to [N]."""
    driver = None

    evidence_records = [
        _make_evidence_record(
            "evidence_0001",
            "NVIDIA makes GPUs.",
            "NVIDIA Press",
            "https://nvidia.com/press",
            citation_index=1,
        ),
    ]

    deterministic_findings = [
        {
            "citation_id": "evidence_0001",
            "evidence_id": "evidence_0001",
            "support_level": "direct",
            "status": "clean",
            "mismatches": [],
        },
    ]

    workflow_result = _make_workflow_result(
        report="NVIDIA makes GPUs [evidence_0001].",
        evidence_records=evidence_records,
        deterministic_findings=deterministic_findings,
    )

    result = extract_workflow_artifacts(
        driver, "NVIDIA GPUs", workflow_result
    )

    report = result["final_report"]
    assert "[1]" in report
    assert "[evidence_0001]" not in report
    assert "NVIDIA makes GPUs" in report


def test_no_deterministic_findings_preserves_all_citations():
    """When no deterministic_findings are provided, all citations
    are preserved and converted normally (no regression)."""
    driver = None

    evidence_records = [
        _make_evidence_record(
            "evidence_0001",
            "NVIDIA makes GPUs.",
            "NVIDIA Press",
            "https://nvidia.com/press",
            citation_index=1,
        ),
    ]

    workflow_result = _make_workflow_result(
        report="NVIDIA makes GPUs [evidence_0001].",
        evidence_records=evidence_records,
        deterministic_findings=[],  # empty - no findings
    )

    result = extract_workflow_artifacts(
        driver, "NVIDIA GPUs", workflow_result
    )

    report = result["final_report"]
    assert "[1]" in report
    assert "[evidence_0001]" not in report


def test_partial_support_citation_preserved():
    """When support_level == "partial", the citation is preserved
    (partial support is still valid support)."""
    driver = None

    evidence_records = [
        _make_evidence_record(
            "evidence_0001",
            "NVIDIA revenue grew 30%.",
            "NVIDIA 10-K",
            "https://sec.gov/nvidia-1",
            citation_index=1,
        ),
    ]

    deterministic_findings = [
        {
            "citation_id": "evidence_0001",
            "evidence_id": "evidence_0001",
            "support_level": "partial",
            "status": "mismatch",
            "mismatches": [
                {
                    "category": "qualifier_strengthening",
                    "claim_side": "unqualified claim",
                    "evidence_side": "up to",
                    "explanation": "Evidence uses qualifier 'up to' but claim presents value without qualifier.",
                    "severity": "medium",
                }
            ],
        },
    ]

    workflow_result = _make_workflow_result(
        report="NVIDIA revenue grew 50% [evidence_0001].",
        evidence_records=evidence_records,
        deterministic_findings=deterministic_findings,
    )

    result = extract_workflow_artifacts(
        driver, "NVIDIA revenue", workflow_result
    )

    report = result["final_report"]
    # Partial support citation is KEPT and converted.
    assert "[1]" in report
    assert "[evidence_0001]" not in report


def test_unsupported_citation_removed_web_only_path():
    """The web-only artifact path also removes unsupported citations."""
    driver = None

    workflow_result = {
        "research_plan": {
            "research_tasks": [
                {"task_id": "T1", "question": "NVIDIA?", "entities": ["NVIDIA"], "priority": 1}
            ],
            "requirements": [],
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
                                "content": "NVIDIA develops AI.",
                            }
                        ]
                    },
                }
            ]
        },
        "gap_analysis": {"gaps": []},
        "followup_results": {"final_results": []},
        "final_report": (
            "Microsoft invested in NVIDIA [evidence_msft] and NVIDIA develops AI."
        ),
        "citation_validation": {"valid": True},
        "semantic_validation": {"status": "completed"},
        "deterministic_findings": [
            {
                "citation_id": "evidence_msft",
                "evidence_id": "evidence_msft",
                "support_level": "unsupported",
                "status": "mismatch",
                "mismatches": [
                    {
                        "category": "entity_mismatch",
                        "claim_side": "Microsoft",
                        "evidence_side": "NVIDIA",
                        "explanation": "Entity mismatch.",
                        "severity": "high",
                    }
                ],
            }
        ],
    }

    result = extract_web_only_artifacts(
        "Analyse NVIDIA", workflow_result
    )

    report = result["final_report"]
    assert "[evidence_msft]" not in report
    assert "evidence_msft" not in report
    assert "NVIDIA develops AI" in report
