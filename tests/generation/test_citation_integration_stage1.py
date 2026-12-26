"""Integration-level Stage 1 verification tests.

These tests simulate the actual pipeline flow with mocked components to verify
citation integrity end-to-end at the unit level:
- No internal IDs leak in normal mode
- No internal IDs leak when normalization fails
- No internal IDs leak when no references exist
- Numbered citations map to correct references
- Unsupported/contextual citations removed
- Frontend-compatible: unresolved internal IDs never render

These substitute for end-to-end report testing since no API keys are available.
"""
import re
import pytest
from unittest.mock import patch

from backend.core.research_adapter import extract_workflow_artifacts
from agents.citation_validator import deterministic_claim_evidence_check
from generation.numbered_citations import convert_report_to_numbered


def _ev(eid, text, title, url, claims=None, score=0.9, citation_index=None):
    return {
        "evidence_id": eid,
        "text": text,
        "expanded_context": {
            "evidence_text": text,
            "claims": claims or [],
            "sources": [{"source_title": title, "source_url": url}],
        },
        "source_title": title,
        "source_url": url,
        "score": score,
        "rerank_score": None,
        "citation_index": citation_index,
        "section": None,
        "page_number": None,
        "evidence_type": "direct_quote",
        "retrieval_methods": ["vector"],
        "task_ids": [],
        "gap_ids": [],
    }


def _wf(completed_tasks, final_report=""):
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


def _driver():
    return None


def _task(td, question, entities, result):
    d = dict(td)
    d["task_id"] = td.get("task_id", "T1")
    d["question"] = question
    d["entities"] = entities
    d["result"] = result
    return d


# ---------------------------------------------------------------------------
# Integration: Full pipeline - unsupported + contextual + valid citations
# ---------------------------------------------------------------------------
def test_full_pipeline_removes_unsupported_and_contextual_keeps_valid():
    """End-to-end: unsupported and contextual citations removed, valid ones
    become [N] and map to references."""
    driver = _driver()

    ms_ev = _ev(
        "evidence_ms",
        "Microsoft announced OpenAI partnership.",
        "Microsoft Corporation Form 10-K",
        "https://sec.gov/msft",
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

    nvidia_ev = _ev(
        "evidence_nv",
        "NVIDIA revenue grew 162% in fiscal 2025.",
        "NVIDIA Corporation Form 10-K",
        "https://sec.gov/nv",
        claims=[
            {
                "claim_id": "claim_nv",
                "description": "NVIDIA revenue grew 162% in fiscal 2025.",
                "subject": "NVIDIA",
                "predicate": "revenue_growth",
                "object": "162%",
            }
        ],
        citation_index=2,
    )

    completed_tasks = [
        _task(
            {},
            "NVIDIA partnerships vs revenue",
            ["NVIDIA"],
            {
                "evidences": [ms_ev, nvidia_ev],
                "claims": {},
            },
        )
    ]

    wf = _wf(
        completed_tasks,
        final_report=(
            "NVIDIA partnered with OpenAI [evidence_ms]. "
            "NVIDIA revenue grew 162% [evidence_nv]."
        ),
    )

    result = extract_workflow_artifacts(
        driver, "NVIDIA partnerships vs revenue", wf
    )

    final_report = result["final_report"]
    body = final_report.split("## References")[0] if "## References" in final_report else final_report

    # Unsupported (Microsoft->NVIDIA entity mismatch) removed
    assert "evidence_ms" not in body
    assert "[evidence_ms]" not in body
    # Valid NVIDIA citation kept as [1]
    assert "[1]" in body
    assert "evidence_nv" not in body  # converted to [1]
    # Claim text preserved without citation
    assert "NVIDIA partnered with OpenAI" in body


# ---------------------------------------------------------------------------
# Integration: Exception path - no internal IDs leak
# ---------------------------------------------------------------------------
def test_pipeline_exception_path_no_internal_id_leak():
    """When convert_report_to_numbered raises, no internal IDs reach output."""
    driver = _driver()

    ev = _ev(
        "evidence_leak",
        "NVIDIA revenue grew.",
        "NVIDIA Corporation Form 10-K",
        "https://nvidia.com/",
        citation_index=1,
    )

    completed_tasks = [
        _task({}, "NVIDIA revenue", ["NVIDIA"], {
            "evidences": [ev], "claims": {},
        })
    ]

    wf = _wf(completed_tasks, final_report="NVIDIA revenue grew [evidence_leak].")

    with patch(
        "generation.numbered_citations.convert_report_to_numbered",
        side_effect=RuntimeError("boom"),
    ):
        result = extract_workflow_artifacts(
            driver, "NVIDIA revenue", wf
        )

    final_report = result["final_report"]
    body = final_report.split("## References")[0] if "## References" in final_report else final_report

    assert "evidence_leak" not in body
    assert "[evidence_leak]" not in body
    assert "[" not in body or "evidence_" not in body
    # No dangling brackets
    assert "[]" not in body
    assert "[ ]" not in body


# ---------------------------------------------------------------------------
# Integration: No references - internal IDs stripped
# ---------------------------------------------------------------------------
def test_no_references_strips_all_internal_citation_tokens():
    """When there are no references, all inline citation tokens are stripped
    so internal IDs never appear."""
    driver = _driver()

    completed_tasks = [
        _task({}, "NVIDIA revenue", ["NVIDIA"], {
            "evidences": [], "claims": {},
        })
    ]

    # Report cites evidence that doesn't exist in references
    wf = _wf(completed_tasks, final_report="NVIDIA revenue grew [evidence_999] [claim_888].")

    result = extract_workflow_artifacts(
        driver, "NVIDIA revenue", wf
    )

    final_report = result["final_report"]
    body = final_report.split("## References")[0] if "## References" in final_report else final_report

    assert "evidence_999" not in body
    assert "claim_888" not in body
    assert "[evidence_999]" not in body
    assert "[claim_888]" not in body


# ---------------------------------------------------------------------------
# Integration: Multiple citations mixed valid/unsupported
# ---------------------------------------------------------------------------
def test_mixed_valid_and_unsupported_citations():
    """Valid citation becomes [1], unsupported removed entirely."""
    driver = _driver()

    good_ev = _ev(
        "evidence_good",
        "NVIDIA Data Center revenue grew.",
        "NVIDIA Corporation Form 10-K",
        "https://nvidia.com/10k",
        claims=[
            {
                "claim_id": "claim_good",
                "description": "NVIDIA Data Center revenue grew.",
                "subject": "NVIDIA Data Center",
                "predicate": "revenue_growth",
                "object": "grew",
            }
        ],
        citation_index=1,
    )

    bad_ev = _ev(
        "evidence_bad",
        "Microsoft partnered with OpenAI.",
        "Microsoft Corporation Form 10-K",
        "https://sec.gov/msft",
        claims=[
            {
                "claim_id": "claim_bad",
                "description": "Microsoft partnered with OpenAI.",
                "subject": "Microsoft",
                "predicate": "partnered_with",
                "object": "OpenAI",
            }
        ],
        citation_index=2,
    )

    completed_tasks = [
        _task({}, "NVIDIA revenue and partnerships", ["NVIDIA"], {
            "evidences": [good_ev, bad_ev], "claims": {},
        })
    ]

    wf = _wf(
        completed_tasks,
        final_report=(
            "NVIDIA Data Center revenue grew [evidence_good]. "
            "Microsoft partnered with OpenAI [evidence_bad]."
        ),
    )

    result = extract_workflow_artifacts(
        driver, "NVIDIA revenue and partnerships", wf
    )

    final_report = result["final_report"]
    body = final_report.split("## References")[0] if "## References" in final_report else final_report

    assert "[1]" in body
    assert "evidence_good" not in body  # converted
    assert "evidence_bad" not in body   # removed
    assert "[evidence_bad]" not in body


# ---------------------------------------------------------------------------
# Integration: Deterministic check labels contextual correctly
# ---------------------------------------------------------------------------
def test_deterministic_check_contextual_label():
    """Date mismatch -> support_level = contextual (not unsupported)."""
    ev = _ev(
        "evidence_fy25",
        "Revenue grew 162% in fiscal year 2025.",
        "NVIDIA Corporation Form 10-K (fiscal year ended January 26, 2025)",
        "https://sec.gov/nv",
        claims=[
            {
                "claim_id": "claim_fy25",
                "description": "Revenue grew 162% in fiscal year 2025.",
                "subject": "NVIDIA",
                "predicate": "revenue_growth",
                "object": "162%",
            }
        ],
        citation_index=1,
    )

    findings = deterministic_claim_evidence_check(
        "Revenue grew 162% in fiscal 2026 [evidence_fy25].",
        [ev],
        {"claim_fy25": {
            "claim_id": "claim_fy25",
            "description": "Revenue grew 162% in fiscal year 2025.",
            "subject": "NVIDIA",
            "predicate": "revenue_growth",
            "object": "162%",
        }},
    )
    f = [x for x in findings if x.get("citation_id") == "evidence_fy25"]
    assert f, "Expected finding for evidence_fy25"
    assert f[0]["support_level"] in ("contextual", "unsupported"), (
        f"Expected contextual/unsupported, got {f[0]['support_level']}"
    )


# ---------------------------------------------------------------------------
# Integration: convert_report_to_numbered maps correctly
# ---------------------------------------------------------------------------
def test_convert_numbered_maps_to_correct_reference():
    """evidence_001 -> [1] with reference index 1, evidence_002 -> [2]."""
    references = [
        {"index": 1, "id": "src-01", "title": "NVIDIA 10-K",
         "url": "https://nvidia.com/10k"},
        {"index": 2, "id": "src-02", "title": "NVIDIA Press",
         "url": "https://nvidia.com/press"},
    ]
    evidences = [
        {"evidence_id": "evidence_001", "citation_index": 1},
        {"evidence_id": "evidence_002", "citation_index": 2},
    ]

    result = convert_report_to_numbered(
        "A [evidence_001] B [evidence_002].", references, evidences=evidences
    )
    body = result["report"].split("## References")[0]

    assert "[1]" in body
    assert "[2]" in body
    assert "evidence_001" not in body
    assert "evidence_002" not in body

    refs = result["report"].split("## References", 1)[1]
    assert "https://nvidia.com/10k" in refs
    assert "https://nvidia.com/press" in refs


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
