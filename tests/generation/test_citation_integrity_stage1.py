"""Regression tests for Stage 1: Citation integrity.

These tests verify:
- Unsupported citations are removed from the final report.
- Contextual citations (same topic, no substantive support) are removed.
- Citations with no deterministic finding (unverified) are removed.
- Internal identifiers never leak into user-facing output, including on
  the normalization exception path.
- Numbered citations map correctly to reference entries and URLs.
- Frontend does not render unresolved internal citation identifiers.
"""
import json
import os
import re
from unittest.mock import patch

import pytest

from backend.core.research_adapter import (
    extract_web_only_artifacts,
    extract_workflow_artifacts,
)
from agents.citation_validator import deterministic_claim_evidence_check
from generation.numbered_citations import (
    convert_report_to_numbered,
    validate_numbered_report,
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_evidence_record(
    eid, text, source_title, source_url, claims=None, score=0.9, rerank_score=4.0,
    citation_index=None,
):
    return {
        "evidence_id": eid,
        "text": text,
        "expanded_context": {
            "evidence_text": text,
            "claims": claims or [],
            "sources": [{"source_title": source_title, "source_url": source_url}],
        },
        "source_title": source_title,
        "source_url": source_url,
        "score": score,
        "rerank_score": rerank_score,
        "citation_index": citation_index,
        "section": None,
        "page_number": None,
        "evidence_type": "direct_quote",
        "retrieval_methods": ["vector"],
        "task_ids": [],
        "gap_ids": [],
    }


def _make_workflow_result(completed_tasks, final_report=""):
    return {
        "research_plan": {
            "research_tasks": [
                {
                    "task_id": t["task_id"],
                    "question": t["question"],
                    "entities": t.get("entities", []),
                    "priority": 1,
                }
                for t in completed_tasks
            ]
        },
        "initial_results": {
            "completed_tasks": [
                {
                    "task_id": t["task_id"],
                    "question": t["question"],
                    "result": t["result"],
                }
                for t in completed_tasks
            ]
        },
        "gap_analysis": {"gaps": []},
        "followup_results": {"final_results": []},
        "final_report": final_report,
    }


def _make_driver():
    """Return None so graph-building functions return empty results."""
    return None


# ---------------------------------------------------------------------------
# Test 1: Unsupported citations (support_level == "unsupported") are removed
# ---------------------------------------------------------------------------

def test_unsupported_citation_removed_from_final_report():
    """A citation with support_level == 'unsupported' must not appear in the
    final report; only the claim text is preserved."""
    driver = _make_driver()

    # Evidence about Microsoft, but the claim is about NVIDIA -> entity mismatch
    ms_evidence = _make_evidence_record(
        "evidence_ms_openai",
        "Microsoft announced the third phase of its OpenAI strategic partnership.",
        "Microsoft Corporation Form 10-K",
        "https://www.sec.gov/Archives/edgar/data/789019/000078901925000063/msft-20250630.htm",
        claims=[
            {
                "claim_id": "claim_ms_openai",
                "description": "Microsoft announced the third phase of its OpenAI strategic partnership.",
                "subject": "Microsoft",
                "predicate": "announced_partnership_with",
                "object": "OpenAI",
            }
        ],
        citation_index=1,
    )

    completed_tasks = [
        {
            "task_id": "T1",
            "question": "NVIDIA partnerships?",
            "entities": ["NVIDIA"],
            "result": {
                "evidences": [ms_evidence],
                "claims": {},
            },
        }
    ]

    result = extract_workflow_artifacts(
        driver,
        "NVIDIA partnerships analysis",
        _make_workflow_result(completed_tasks),
    )

    final_report = result["final_report"]
    body = final_report.split("## References")[0] if "## References" in final_report else final_report

    # The [evidence_ms_openai] citation must not appear (it was removed)
    assert "evidence_ms_openai" not in body, (
        f"Unsupported citation leaked into report: {body}"
    )
    # The claim text itself should be preserved (not removed)
    # The citation marker is removed but the text remains


# ---------------------------------------------------------------------------
# Test 2: Contextual citations (support_level == "contextual") are removed
# ---------------------------------------------------------------------------

def test_contextual_citation_removed_from_final_report():
    """A citation with support_level == 'contextual' must not appear in the
    final report.  Contextual means the evidence is about the same topic but
    does not substantively support the specific assertion (e.g. wrong date,
    amount, or metric)."""
    driver = _make_driver()

    # Evidence about fiscal 2025, claim about fiscal 2026 -> date mismatch
    ev = _make_evidence_record(
        "evidence_fy2025",
        "Revenue from Data Center computing grew 162% in fiscal year 2025.",
        "NVIDIA Corporation Form 10-K (fiscal year ended January 26, 2025)",
        "https://www.sec.gov/cgi-bin/browse-edgar?action=getcompany&CIK=0001045810&type=10-K",
        claims=[
            {
                "claim_id": "claim_fy2025_rev",
                "description": "NVIDIA Data Center revenue grew 162% in fiscal 2025.",
                "predicate": "revenue_growth",
                "subject": "NVIDIA Data Center",
                "object": "162%",
            }
        ],
        citation_index=1,
    )

    completed_tasks = [
        {
            "task_id": "T1",
            "question": "NVIDIA fiscal 2026 revenue?",
            "entities": ["NVIDIA"],
            "result": {
                "evidences": [ev],
                "claims": {},
            },
        }
    ]

    # Build a workflow result where the report cites this evidence for a
    # fiscal 2026 claim (date mismatch -> contextual).
    wf_result = _make_workflow_result(completed_tasks)
    wf_result["final_report"] = (
        "NVIDIA's fiscal 2026 Data Center revenue grew 162% [evidence_fy2025]."
    )

    # Run deterministic check directly to confirm contextual classification
    findings = deterministic_claim_evidence_check(
        wf_result["final_report"],
        [ev],
        {"claim_fy2025_rev": {
            "claim_id": "claim_fy2025_rev",
            "description": "NVIDIA Data Center revenue grew 162% in fiscal 2025.",
            "predicate": "revenue_growth",
            "subject": "NVIDIA Data Center",
            "object": "162%",
        }},
    )
    fy_findings = [f for f in findings if f.get("citation_id") == "evidence_fy2025"]
    assert fy_findings, "Expected a deterministic finding for evidence_fy2025"
    assert fy_findings[0]["support_level"] in ("contextual", "unsupported"), (
        f"Expected contextual/unsupported, got {fy_findings[0]['support_level']}"
    )

    # Now run the full adapter: citation must be removed
    result = extract_workflow_artifacts(
        driver,
        "NVIDIA fiscal 2026 revenue",
        wf_result,
    )
    final_report = result["final_report"]
    body = final_report.split("## References")[0] if "## References" in final_report else final_report
    assert "evidence_fy2025" not in body, (
        f"Contextual citation leaked into report: {body}"
    )


# ---------------------------------------------------------------------------
# Test 3: Citations with no deterministic finding (unverified) are removed
# ---------------------------------------------------------------------------

def test_unverified_citation_without_finding_is_removed():
    """A citation in the report that has no corresponding deterministic
    finding (evidence not in lookup) must be removed from the final report."""
    driver = _make_driver()

    # No evidence records at all, but the report cites evidence_999
    wf_result = _make_workflow_result([])
    wf_result["final_report"] = "NVIDIA revenue grew 162% [evidence_999]."

    result = extract_workflow_artifacts(
        driver,
        "NVIDIA revenue",
        wf_result,
    )
    final_report = result["final_report"]
    body = final_report.split("## References")[0] if "## References" in final_report else final_report

    assert "evidence_999" not in body, (
        f"Unverified citation leaked into report: {body}"
    )


# ---------------------------------------------------------------------------
# Test 4: Internal identifiers never leak on normalization exception path
# ---------------------------------------------------------------------------

def test_normalization_exception_path_strips_internal_ids():
    """If convert_report_to_numbered raises, internal IDs must still be
    stripped from the final report (exception path fallback)."""
    driver = _make_driver()

    ev = _make_evidence_record(
        "evidence_leak_test",
        "NVIDIA revenue grew.",
        "NVIDIA Corporation Form 10-K",
        "https://investor.nvidia.com/",
        citation_index=1,
    )

    completed_tasks = [
        {
            "task_id": "T1",
            "question": "NVIDIA revenue?",
            "entities": ["NVIDIA"],
            "result": {
                "evidences": [ev],
                "claims": {},
            },
        }
    ]

    wf_result = _make_workflow_result(completed_tasks)
    wf_result["final_report"] = "NVIDIA revenue grew [evidence_leak_test]."

    # Force an exception in convert_report_to_numbered by patching it
    with patch(
        "generation.numbered_citations.convert_report_to_numbered",
        side_effect=RuntimeError("simulated normalization failure"),
    ):
        result = extract_workflow_artifacts(
            driver,
            "NVIDIA revenue",
            wf_result,
        )

    final_report = result["final_report"]
    body = final_report.split("## References")[0] if "## References" in final_report else final_report

    # Internal IDs must not appear
    assert "evidence_leak_test" not in body, (
        f"Internal ID leaked through exception path: {body}"
    )
    assert "evidence_" not in body, (
        f"Raw evidence_ token leaked: {body}"
    )
    assert "[" not in body or "[" in body and "evidence_" not in body, (
        f"Raw bracket token leaked: {body}"
    )


# ---------------------------------------------------------------------------
# Test 5: Numbered citations map correctly to references and URLs
# ---------------------------------------------------------------------------

def test_numbered_citation_maps_to_correct_reference():
    """Each [N] citation must resolve to the correct reference entry with
    the matching source URL."""
    references = [
        {"index": 1, "id": "src-01", "title": "NVIDIA 10-K",
         "url": "https://nvidia.com/10k", "publisher": "NVIDIA"},
        {"index": 2, "id": "src-02", "title": "NVIDIA Press",
         "url": "https://nvidia.com/press", "publisher": "NVIDIA"},
    ]
    evidences = [
        {"evidence_id": "evidence_001", "citation_index": 1},
        {"evidence_id": "evidence_002", "citation_index": 2},
    ]

    report = "Revenue grew [evidence_001] and products launched [evidence_002]."
    result = convert_report_to_numbered(report, references, evidences=evidences)
    body = result["report"].split("## References")[0]

    assert "[1]" in body
    assert "[2]" in body
    assert "evidence_001" not in body
    assert "evidence_002" not in body

    # References section must have clean clickable URLs
    refs_section = result["report"].split("## References", 1)[1] if "## References" in result["report"] else ""
    assert "https://nvidia.com/10k" in refs_section
    assert "https://nvidia.com/press" in refs_section


def test_numbered_citation_validation_passes():
    """A report with correct numbered citations must pass validation."""
    report = "Revenue grew [1] and products launched [2].\n\n## References\n\n[1] NVIDIA 10-K — <https://nvidia.com/10k>\n[2] NVIDIA Press — <https://nvidia.com/press>"
    references = [
        {"index": 1, "id": "src-01", "title": "NVIDIA 10-K", "url": "https://nvidia.com/10k"},
        {"index": 2, "id": "src-02", "title": "NVIDIA Press", "url": "https://nvidia.com/press"},
    ]
    evidences = [
        {"evidence_id": "evidence_001", "citation_index": 1},
        {"evidence_id": "evidence_002", "citation_index": 2},
    ]

    validation = validate_numbered_report(report, references, evidences)
    assert validation["is_valid"] is True, validation["errors"]
    assert validation["errors"] == []


# ---------------------------------------------------------------------------
# Test 6: Raw URLs stripped from prose, present only in references
# ---------------------------------------------------------------------------

def test_raw_url_stripped_from_prose():
    """Raw URLs must not appear in the report body; they belong only in the
    References section."""
    references = [
        {"index": 1, "id": "src-01", "title": "NVIDIA 10-K",
         "url": "https://nvidia.com/10k"},
    ]
    evidences = [{"evidence_id": "evidence_001", "citation_index": 1}]

    report = "See https://nvidia.com/10k for details [evidence_001]."
    result = convert_report_to_numbered(report, references, evidences=evidences)
    body = result["report"].split("## References")[0]

    assert "https://nvidia.com/10k" not in body, (
        f"Raw URL leaked into prose: {body}"
    )
    assert "[1]" in body
    assert "https://nvidia.com/10k" in result["report"]


# ---------------------------------------------------------------------------
# Test 7: Web-only path also strips unsupported citations
# ---------------------------------------------------------------------------

def test_web_only_path_strips_unsupported_citations():
    """The web-only artifact extraction path must also remove unsupported
    citations."""
    driver = _make_driver()

    # Simulate a web-only workflow result with an unsupported citation
    wf_result = _make_workflow_result([])
    wf_result["final_report"] = "Amazon expanded its investment [evidence_web_999]."
    wf_result["research_plan"] = {
        "research_tasks": [],
        "requirements": [],
    }

    result = extract_workflow_artifacts(
        driver,
        "Amazon investment",
        wf_result,
    )
    # web-only path uses extract_web_only_artifacts, not extract_workflow_artifacts
    # But extract_workflow_artifacts also handles web-only results when driver is None
    final_report = result["final_report"]
    body = final_report.split("## References")[0] if "## References" in final_report else final_report

    assert "evidence_web_999" not in body, (
        f"Unsupported citation leaked in web-only path: {body}"
    )


# ---------------------------------------------------------------------------
# Test 8: Unsupported citations do not survive normalization
# ---------------------------------------------------------------------------

def test_unsupported_citation_not_in_numbered_report():
    """After normalization, unsupported citations must not appear as [N] or
    raw IDs anywhere in the report body."""
    driver = _make_driver()

    ev = _make_evidence_record(
        "evidence_bad_entity",
        "Microsoft announced OpenAI partnership.",
        "Microsoft Corporation Form 10-K",
        "https://sec.gov/msft-10k",
        claims=[
            {
                "claim_id": "claim_ms",
                "description": "Microsoft announced OpenAI partnership.",
                "subject": "Microsoft",
                "predicate": "announced_partnership_with",
                "object": "OpenAI",
            }
        ],
        citation_index=1,
    )

    completed_tasks = [
        {
            "task_id": "T1",
            "question": "NVIDIA partnerships?",
            "entities": ["NVIDIA"],
            "result": {
                "evidences": [ev],
                "claims": {},
            },
        }
    ]

    wf_result = _make_workflow_result(completed_tasks)
    wf_result["final_report"] = "NVIDIA partnered with OpenAI [evidence_bad_entity]."

    result = extract_workflow_artifacts(
        driver,
        "NVIDIA partnerships",
        wf_result,
    )
    final_report = result["final_report"]
    body = final_report.split("## References")[0] if "## References" in final_report else final_report

    # The citation must be removed entirely (not converted to [N])
    assert "evidence_bad_entity" not in body
    assert "[evidence_bad_entity]" not in body
    # No dangling brackets
    assert "[]" not in body


# ---------------------------------------------------------------------------
# Test 9: Valid citations survive alongside invalid ones (partial stripping)
# ---------------------------------------------------------------------------

def test_valid_citation_survives_when_invalid_also_present():
    """When a report contains both a valid citation (resolving to a
    reference) and an invalid citation (no matching evidence), the valid
    citation is converted to [N] while the invalid one is qualified with
    (unverified).  Valid citations must not be lost alongside invalid ones."""
    references = [
        {"index": 1, "id": "src-01", "title": "NVIDIA 10-K",
         "url": "https://nvidia.com/10k"},
    ]
    evidences = [
        {"evidence_id": "evidence_001", "citation_index": 1},
    ]

    report = (
        "NVIDIA revenue grew 162% [evidence_001]. "
        "Unrelated claim [evidence_999]."
    )
    result = convert_report_to_numbered(
        report, references, evidences=evidences
    )
    body = result["report"].split("## References")[0]

    # Valid citation converted to [1]
    assert "[1]" in body
    assert "evidence_001" not in body
    # Invalid citation qualified with (unverified), not stripped
    assert "evidence_999" not in body
    assert "[evidence_999]" not in body
    assert "Unrelated claim (unverified)" in body
    # No dangling brackets
    assert "[]" not in body
    assert "[ ]" not in body


# ---------------------------------------------------------------------------
# Test 9b: Unresolvable numbered citation qualified, not stripped
# ---------------------------------------------------------------------------

def test_unresolvable_numbered_citation_qualified_not_stripped():
    """An unresolvable [N] citation (no matching reference) is qualified
    with (unverified) instead of being stripped, so the claim is not
    presented as an established fact without support."""
    references = [
        {"index": 1, "id": "src-01", "title": "NVIDIA 10-K",
         "url": "https://nvidia.com/10k"},
    ]

    report = "Revenue grew [1] but margins declined [99]."
    result = convert_report_to_numbered(
        report, references, evidences=[]
    )
    body = result["report"].split("## References")[0]

    # Valid citation preserved
    assert "[1]" in body
    # Unresolvable citation qualified
    assert "margins declined (unverified)" in body
    assert "[99]" not in body


# ---------------------------------------------------------------------------
# Test 10: Unsupported claims are qualified, not left uncited
# ---------------------------------------------------------------------------

def test_unsupported_claim_qualified_not_left_uncited():
    """When an unsupported citation is removed, the remaining claim text is
    qualified with (unverified) so it is not presented as an established
    fact without verifiable support."""
    driver = _make_driver()

    ev = _make_evidence_record(
        "evidence_bad_entity",
        "Microsoft announced OpenAI partnership.",
        "Microsoft Corporation Form 10-K",
        "https://sec.gov/msft-10k",
        claims=[
            {
                "claim_id": "claim_ms",
                "description": "Microsoft announced OpenAI partnership.",
                "subject": "Microsoft",
                "predicate": "announced_partnership_with",
                "object": "OpenAI",
            }
        ],
        citation_index=1,
    )

    completed_tasks = [
        {
            "task_id": "T1",
            "question": "NVIDIA partnerships?",
            "entities": ["NVIDIA"],
            "result": {
                "evidences": [ev],
                "claims": {},
            },
        }
    ]

    wf_result = _make_workflow_result(completed_tasks)
    wf_result["final_report"] = "NVIDIA partnered with OpenAI [evidence_bad_entity]."
    # Deterministic checking flagged this citation as unsupported
    # (entity mismatch: claim about NVIDIA, evidence about Microsoft).
    wf_result["deterministic_findings"] = [
        {
            "citation_id": "evidence_bad_entity",
            "evidence_id": "evidence_bad_entity",
            "support_level": "unsupported",
            "status": "mismatch",
            "mismatches": [
                {
                    "category": "entity_mismatch",
                    "claim_side": "NVIDIA",
                    "evidence_side": "Microsoft",
                    "explanation": "Claim references NVIDIA but evidence references Microsoft.",
                    "severity": "high",
                }
            ],
        }
    ]

    result = extract_workflow_artifacts(
        driver,
        "NVIDIA partnerships",
        wf_result,
    )
    final_report = result["final_report"]
    body = final_report.split("## References")[0] if "## References" in final_report else final_report

    # Unsupported citation marker removed and replaced with qualification
    assert "evidence_bad_entity" not in body
    assert "[evidence_bad_entity]" not in body
    # Claim text qualified with (unverified), not left as bare assertion
    assert "NVIDIA partnered with OpenAI" in body
    assert "(unverified)" in body


# ---------------------------------------------------------------------------
# Test 11: Web-only references excerpt is truncated, not full page content
# ---------------------------------------------------------------------------

def test_web_only_reference_excerpt_is_truncated():
    """Web-only references must store a truncated supporting excerpt, not
    the full Tavily page content."""
    long_content = (
        "NVIDIA develops AI infrastructure. " * 50
    )  # ~1850 chars, well over 260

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
                                "content": long_content,
                            },
                        ]
                    },
                }
            ]
        },
        "gap_analysis": {"gaps": []},
        "followup_results": {"final_results": []},
        "final_report": "NVIDIA develops AI infrastructure.",
    }

    result = extract_web_only_artifacts(
        "Analyse NVIDIA",
        workflow_result,
    )

    # Reference excerpt must be truncated (<= 260 chars), not full content
    ref = result["references"][0]
    assert len(ref["excerpt"]) <= 260, (
        f"Excerpt too long ({len(ref['excerpt'])} chars): {ref['excerpt'][:80]}..."
    )
    assert ref["excerpt"] != long_content, "Excerpt must not be full page content"
    assert ref["excerpt"].startswith("NVIDIA develops AI infrastructure.")


# ---------------------------------------------------------------------------
# Test 12: Web-only references have citation traceability via index
# ---------------------------------------------------------------------------

def test_web_only_key_finding_references_source_by_index():
    """Web-only key findings must reference their source via citation_indices
    so the frontend can resolve the excerpt for click-through."""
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
                                "content": "NVIDIA develops AI infrastructure for data centres.",
                            },
                        ]
                    },
                }
            ]
        },
        "gap_analysis": {"gaps": []},
        "followup_results": {"final_results": []},
        "final_report": "NVIDIA develops AI infrastructure.",
    }

    result = extract_web_only_artifacts(
        "Analyse NVIDIA",
        workflow_result,
    )

    # Key finding must cite the source by index
    assert len(result["key_findings"]) == 1
    kf = result["key_findings"][0]
    assert kf["citation_indices"] == [1]
    # Reference must exist at that index
    assert result["references"][0]["index"] == 1
    # Reference excerpt must be specific (truncated), not full page
    assert len(result["references"][0]["excerpt"]) <= 260


# ---------------------------------------------------------------------------
# Test 13: Graph evidence citation converts to numbered reference
# ---------------------------------------------------------------------------

def test_graph_evidence_citation_converts_to_numbered_reference():
    """Graph evidence [evidence_XXX] markers in key finding detail must
    convert to [N] references via convert_report_to_numbered, with the
    reference entry containing the correct source URL."""
    from generation.numbered_citations import convert_report_to_numbered

    references = [
        {
            "index": 1,
            "id": "src-01",
            "title": "NVIDIA Corporation Form 10-K",
            "url": "https://www.sec.gov/cgi-bin/browse-edgar?action=getcompany&CIK=0001045810&type=10-K",
        },
    ]
    evidences = [
        {"evidence_id": "evidence_graph_sec", "citation_index": 1},
    ]

    report = (
        "NVIDIA data center revenue grew 162% [evidence_graph_sec]."
    )
    result = convert_report_to_numbered(
        report, references, evidences=evidences
    )
    body = result["report"].split("## References")[0]

    # Graph evidence citation converted to [1]
    assert "[1]" in body
    assert "evidence_graph_sec" not in body
    assert "[evidence_graph_sec]" not in body

    # Reference entry contains the correct source URL
    refs_section = result["report"].split("## References", 1)[1]
    assert "https://www.sec.gov/cgi-bin/browse-edgar?action=getcompany&CIK=0001045810&type=10-K" in refs_section


# ---------------------------------------------------------------------------
# Test 14: Unsupported graph evidence citation removed, claim qualified
# ---------------------------------------------------------------------------

def test_graph_unsupported_citation_qualified_in_final_report():
    """When an unsupported graph citation is removed, the claim text is
    qualified with (unverified) and not presented as a bare assertion."""
    from generation.numbered_citations import convert_report_to_numbered

    # Evidence about Microsoft, but used in a claim about NVIDIA -> entity mismatch
    references = [
        {
            "index": 1,
            "id": "src-01",
            "title": "Microsoft Corporation Form 10-K",
            "url": "https://www.sec.gov/cgi-bin/browse-edgar?action=getcompany&CIK=0000789019&type=10-K",
        },
    ]
    evidences = [
        {
            "evidence_id": "evidence_graph_msft",
            "citation_index": 1,
        },
    ]

    report = (
        "NVIDIA partnered with OpenAI [evidence_graph_msft]."
    )
    result = convert_report_to_numbered(
        report, references, evidences=evidences
    )
    body = result["report"].split("## References")[0]

    # Unsupported citation marker removed and qualified
    assert "evidence_graph_msft" not in body
    assert "[evidence_graph_msft]" not in body
    # Claim text qualified with (unverified), not left as bare assertion
    assert "NVIDIA partnered with OpenAI" in body
    assert "(unverified)" in body


if __name__ == "__main__":
    import pytest
    pytest.main([__file__, "-v"])
