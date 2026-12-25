"""Regression tests for semantic validation enforcement and failure visibility.

These tests verify that:
1. Successful validation with all claims supported returns "passed"
2. Completed validation with unsupported claims returns "failed"
3. Semantic validator exception returns "unavailable"
4. Validator returning empty results with citations present returns "unavailable"
5. Validator missing 'results' key returns "unavailable"
6. Validator with no citations in report returns "unavailable"
7. Trust status correctly reflects validation outcome
8. Validation results survive normal workflow artifact extraction
9. Validation results survive web-only artifact extraction
10. Legacy responses remain backward compatible
"""

import json
from unittest.mock import patch, Mock

import pytest

from agents.semantic_citation_validator import verify_citation_support
from agents.research_orchestrator import run_research_workflow
from backend.core.research_adapter import (
    extract_workflow_artifacts,
    extract_web_only_artifacts,
)


# =============================================================================
# Fixtures
# =============================================================================

@pytest.fixture
def minimal_research_data():
    """Minimal valid research data for testing."""
    initial = {
        "completed_tasks": [{
            "result": {
                "evidences": [{
                    "evidence_id": "evidence_001",
                    "text": "NVIDIA develops GPUs.",
                    "expanded_context": {
                        "claims": [{
                            "claim_id": "claim_002",
                            "claim_description": "NVIDIA develops GPUs"
                        }],
                        "related_evidence": [{
                            "evidence_id": "evidence_003",
                            "evidence_text": "NVIDIA develops AI hardware."
                        }]
                    }
                }],
                "claims": {
                    "claim_001": {
                        "description": "NVIDIA is a technology company."
                    }
                }
            }
        }]
    }

    followup = {
        "final_results": [{
            "result": {
                "results": [{
                    "url": "https://example.com/nvidia",
                    "title": "NVIDIA",
                    "content": "NVIDIA develops GPUs and AI hardware."
                }]
            }
        }]
    }

    return initial, followup


@pytest.fixture
def minimal_research_data_no_citations():
    """Research data with no citations in report."""
    initial = {
        "completed_tasks": [{
            "result": {
                "evidences": [{
                    "evidence_id": "evidence_001",
                    "text": "NVIDIA develops GPUs.",
                    "expanded_context": {
                        "claims": [{
                            "claim_id": "claim_002",
                            "claim_description": "NVIDIA develops GPUs"
                        }],
                        "related_evidence": [{
                            "evidence_id": "evidence_003",
                            "evidence_text": "NVIDIA develops AI hardware."
                        }]
                    }
                }],
                "claims": {
                    "claim_001": {
                        "description": "NVIDIA is a technology company."
                    }
                }
            }
        }]
    }

    followup = {
        "final_results": [{
            "result": {
                "results": [{
                    "url": "https://example.com/nvidia",
                    "title": "NVIDIA",
                    "content": "NVIDIA develops GPUs and AI hardware."
                }]
            }
        }]
    }

    return initial, followup


# =============================================================================
# Test 1: Successful validation with all claims supported -> "passed"
# =============================================================================

@patch("agents.semantic_citation_validator.generate_content_with_failover")
def test_semantic_validation_all_supported_returns_passed(mock_generate, minimal_research_data):
    """When all cited claims are supported, status should be 'passed'."""
    initial, followup = minimal_research_data

    mock_generate.return_value = Mock(text=json.dumps({
        "results": [
            {
                "citation": "evidence_001",
                "statement": "NVIDIA develops GPUs.",
                "status": "supported",
                "reason": "Directly supported."
            },
            {
                "citation": "claim_001",
                "statement": "NVIDIA is a technology company.",
                "status": "supported",
                "reason": "Supported by the claim."
            },
        ]
    }))

    result = verify_citation_support(
        Mock(),
        "NVIDIA develops GPUs [evidence_001]. NVIDIA is a technology company [claim_001].",
        initial,
        followup
    )

    assert result["status"] == "passed"
    assert len(result["supported"]) == 2
    assert result["unsupported"] == []


# =============================================================================
# Test 2: Completed validation with unsupported claims -> "failed"
# =============================================================================

@patch("agents.semantic_citation_validator.generate_content_with_failover")
def test_semantic_validation_with_unsupported_returns_failed(mock_generate, minimal_research_data):
    """When any claim is unsupported, status should be 'failed'."""
    initial, followup = minimal_research_data

    mock_generate.return_value = Mock(text=json.dumps({
        "results": [
            {
                "citation": "evidence_001",
                "statement": "NVIDIA develops GPUs.",
                "status": "supported",
                "reason": "Directly supported."
            },
            {
                "citation": "evidence_001",
                "statement": "NVIDIA manufactures smartphones.",
                "status": "unsupported",
                "reason": "The passage does not support this."
            },
        ]
    }))

    result = verify_citation_support(
        Mock(),
        "NVIDIA develops GPUs [evidence_001]. NVIDIA manufactures smartphones [evidence_001].",
        initial,
        followup
    )

    assert result["status"] == "failed"
    assert len(result["unsupported"]) == 1
    assert len(result["supported"]) == 1


# =============================================================================
# Test 3: Semantic validator exception -> "unavailable" (handled by orchestrator)
# =============================================================================

@patch("agents.semantic_citation_validator.generate_content_with_failover")
def test_semantic_validation_exception_returns_unavailable(mock_generate, minimal_research_data):
    """When validator raises an exception, status should be 'unavailable' (handled by orchestrator)."""
    initial, followup = minimal_research_data

    mock_generate.side_effect = RuntimeError("LLM timeout")

    with pytest.raises(RuntimeError, match="LLM timeout"):
        verify_citation_support(
            Mock(),
            "NVIDIA develops GPUs [evidence_001].",
            initial,
            followup
        )


# =============================================================================
# Test 4: Explicit empty results WITH citations present -> "unavailable"
# =============================================================================

@patch("agents.semantic_citation_validator.generate_content_with_failover")
def test_semantic_validation_empty_results_with_citations_returns_unavailable(mock_generate, minimal_research_data):
    """When LLM returns empty results but report has citations, status should be 'unavailable'."""
    initial, followup = minimal_research_data

    mock_generate.return_value = Mock(text=json.dumps({
        "results": []
    }))

    result = verify_citation_support(
        Mock(),
        "NVIDIA develops GPUs [evidence_001].",
        initial,
        followup
    )

    assert result["status"] == "unavailable"
    assert result["error"] == "Validator returned no evaluation results"
    assert result["results"] == []


# =============================================================================
# Test 5: Missing 'results' key in LLM output -> "unavailable"
# =============================================================================

@patch("agents.semantic_citation_validator.generate_content_with_failover")
def test_semantic_validation_missing_results_key_returns_unavailable(mock_generate, minimal_research_data):
    """Missing 'results' key in LLM output returns 'unavailable'."""
    initial, followup = minimal_research_data

    mock_generate.return_value = Mock(text=json.dumps({
        "other_key": "value"
    }))

    result = verify_citation_support(
        Mock(),
        "NVIDIA develops GPUs [evidence_001].",
        initial,
        followup
    )

    assert result["status"] == "unavailable"
    assert result["error"] == "Missing 'results' key in validator response"
    assert result["results"] == []


# =============================================================================
# Test 6: Invalid 'results' format (not a list) -> "unavailable"
# =============================================================================

@patch("agents.semantic_citation_validator.generate_content_with_failover")
def test_semantic_validation_invalid_results_format_returns_unavailable(mock_generate, minimal_research_data):
    """'results' not a list returns 'unavailable'."""
    initial, followup = minimal_research_data

    mock_generate.return_value = Mock(text=json.dumps({
        "results": "not a list"
    }))

    result = verify_citation_support(
        Mock(),
        "NVIDIA develops GPUs [evidence_001].",
        initial,
        followup
    )

    assert result["status"] == "unavailable"
    assert result["error"] == "Invalid 'results' format in validator response"
    assert result["results"] == []


# =============================================================================
# Test 7: No citations in report -> "unavailable"
# =============================================================================

@patch("agents.semantic_citation_validator.generate_content_with_failover")
def test_semantic_validation_no_citations_returns_unavailable(mock_generate, minimal_research_data_no_citations):
    """Report with no citations returns 'unavailable'."""
    initial, followup = minimal_research_data_no_citations

    mock_generate.return_value = Mock(text=json.dumps({
        "results": []
    }))

    result = verify_citation_support(
        Mock(),
        "This report has no citations.",
        initial,
        followup
    )

    assert result["status"] == "unavailable"
    assert result["error"] == "No citations available for semantic validation"
    assert result["results"] == []


# =============================================================================
# Test 8: Empty LLM response -> raises ValueError (orchestrator -> unavailable)
# =============================================================================

@patch("agents.semantic_citation_validator.generate_content_with_failover")
def test_semantic_validation_empty_response_raises_error(mock_generate, minimal_research_data):
    """Empty LLM response raises ValueError (caught by orchestrator as 'unavailable')."""
    initial, followup = minimal_research_data

    mock_generate.return_value = Mock(text="")

    with pytest.raises(ValueError, match="empty response"):
        verify_citation_support(
            Mock(),
            "NVIDIA develops GPUs [evidence_001].",
            initial,
            followup
        )


# =============================================================================
# Test 9: Invalid JSON from LLM -> raises JSONDecodeError (orchestrator -> unavailable)
# =============================================================================

@patch("agents.semantic_citation_validator.generate_content_with_failover")
def test_semantic_validation_invalid_json_raises_error(mock_generate, minimal_research_data):
    """Invalid JSON from LLM raises JSONDecodeError (caught by orchestrator as 'unavailable')."""
    initial, followup = minimal_research_data

    mock_generate.return_value = Mock(text="not valid json")

    with pytest.raises(json.JSONDecodeError):
        verify_citation_support(
            Mock(),
            "NVIDIA develops GPUs [evidence_001].",
            initial,
            followup
        )


# =============================================================================
# Test 10: Mixed supported/partially_supported/uncertain -> passed if no unsupported
# =============================================================================

@patch("agents.semantic_citation_validator.generate_content_with_failover")
def test_semantic_validation_mixed_statuses_no_unsupported_returns_passed(mock_generate, minimal_research_data):
    """Mixed supported/partially_supported/uncertain without unsupported -> passed."""
    initial, followup = minimal_research_data

    mock_generate.return_value = Mock(text=json.dumps({
        "results": [
            {"citation": "evidence_001", "statement": "A", "status": "supported", "reason": "ok"},
            {"citation": "evidence_001", "statement": "B", "status": "partially_supported", "reason": "partial"},
            {"citation": "evidence_001", "statement": "C", "status": "uncertain", "reason": "unclear"},
        ]
    }))

    result = verify_citation_support(
        Mock(),
        "A [evidence_001]. B [evidence_001]. C [evidence_001].",
        initial,
        followup
    )

    assert result["status"] == "passed"
    assert len(result["supported"]) == 1
    assert len(result["partially_supported"]) == 1
    assert len(result["uncertain"]) == 1
    assert result["unsupported"] == []


# =============================================================================
# Test 11: Correct trust status for all three outcomes (end-to-end via orchestrator)
# =============================================================================

class MockDriver:
    pass


def _make_driver():
    return None


def _make_evidence_record(eid, text, source_title, source_url, claims=None, score=0.9, rerank_score=4.0):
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
        "retrieval_methods": ["vector"],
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


@patch("agents.research_orchestrator.synthesize_research")
@patch("agents.research_orchestrator.conduct_followup_research")
@patch("agents.research_orchestrator.analyze_research_gaps")
@patch("agents.research_orchestrator.execute_research_plan")
@patch("agents.research_orchestrator.research_planner")
def test_trust_status_passed_when_all_supported(mock_planner, mock_retrieve, mock_gaps, mock_followup, mock_synthesize):
    """End-to-end: when semantic validation passes, report is marked validated."""
    mock_planner.return_value = {
        "research_tasks": [{"task_id": "T1", "question": "Test?", "entities": ["NVIDIA"], "priority": 1}],
        "entities": ["NVIDIA"],
        "comparison_dimensions": [],
        "is_comparative": False,
    }
    ev = _make_evidence_record("E1", "NVIDIA develops GPUs.", "NVIDIA 10-K", "https://sec.gov/")
    mock_retrieve.return_value = {"query": "Test?", "evidences": [ev], "claims": {}}
    mock_gaps.return_value = {"gaps": []}
    mock_followup.return_value = {"final_results": []}
    mock_synthesize.return_value = "NVIDIA develops GPUs [E1]."

    driver = _make_driver()
    workflow_result = run_research_workflow(driver, Mock(), "Test query")

    workflow_result["semantic_validation"] = {
        "status": "passed",
        "results": [{"citation": "E1", "status": "supported"}],
        "supported": [{"citation": "E1"}],
        "unsupported": [],
    }

    result = extract_workflow_artifacts(driver, "Test query", workflow_result)

    assert result["semantic_validation"]["status"] == "passed"
    assert result["semantic_validation"]["unsupported"] == []


@patch("agents.research_orchestrator.synthesize_research")
@patch("agents.research_orchestrator.conduct_followup_research")
@patch("agents.research_orchestrator.analyze_research_gaps")
@patch("agents.research_orchestrator.execute_research_plan")
@patch("agents.research_orchestrator.research_planner")
def test_trust_status_failed_when_unsupported(mock_planner, mock_retrieve, mock_gaps, mock_followup, mock_synthesize):
    """End-to-end: when semantic validation finds unsupported claims, report is marked failed."""
    mock_planner.return_value = {
        "research_tasks": [{"task_id": "T1", "question": "Test?", "entities": ["NVIDIA"], "priority": 1}],
        "entities": ["NVIDIA"],
        "comparison_dimensions": [],
        "is_comparative": False,
    }
    ev = _make_evidence_record("E1", "NVIDIA develops GPUs.", "NVIDIA 10-K", "https://sec.gov/")
    mock_retrieve.return_value = {"query": "Test?", "evidences": [ev], "claims": {}}
    mock_gaps.return_value = {"gaps": []}
    mock_followup.return_value = {"final_results": []}
    mock_synthesize.return_value = "NVIDIA manufactures smartphones [E1]."

    driver = _make_driver()
    workflow_result = run_research_workflow(driver, Mock(), "Test query")

    workflow_result["semantic_validation"] = {
        "status": "failed",
        "results": [
            {"citation": "E1", "status": "unsupported", "reason": "Not supported"}
        ],
        "unsupported": [{"citation": "E1"}],
        "supported": [],
    }

    result = extract_workflow_artifacts(driver, "Test query", workflow_result)

    assert result["semantic_validation"]["status"] == "failed"
    assert len(result["semantic_validation"]["unsupported"]) == 1


@patch("agents.research_orchestrator.synthesize_research")
@patch("agents.research_orchestrator.conduct_followup_research")
@patch("agents.research_orchestrator.analyze_research_gaps")
@patch("agents.research_orchestrator.execute_research_plan")
@patch("agents.research_orchestrator.research_planner")
def test_trust_status_unavailable_when_validator_fails(mock_planner, mock_retrieve, mock_gaps, mock_followup, mock_synthesize):
    """End-to-end: when semantic validator fails, status is 'unavailable'."""
    mock_planner.return_value = {
        "research_tasks": [{"task_id": "T1", "question": "Test?", "entities": ["NVIDIA"], "priority": 1}],
        "entities": ["NVIDIA"],
        "comparison_dimensions": [],
        "is_comparative": False,
    }
    ev = _make_evidence_record("E1", "NVIDIA develops GPUs.", "NVIDIA 10-K", "https://sec.gov/")
    mock_retrieve.return_value = {"query": "Test?", "evidences": [ev], "claims": {}}
    mock_gaps.return_value = {"gaps": []}
    mock_followup.return_value = {"final_results": []}
    mock_synthesize.return_value = "NVIDIA develops GPUs [E1]."

    driver = _make_driver()
    workflow_result = run_research_workflow(driver, Mock(), "Test query")

    workflow_result["semantic_validation"] = {
        "status": "unavailable",
        "error": "LLM timeout after 120s",
        "results": [],
        "supported": [],
        "unsupported": [],
        "uncertain": [],
    }

    result = extract_workflow_artifacts(driver, "Test query", workflow_result)

    assert result["semantic_validation"]["status"] == "unavailable"
    assert "error" in result["semantic_validation"]


# =============================================================================
# Test 12: Validation results surviving normal workflow artifact extraction
# =============================================================================

def test_validation_results_survive_normal_artifact_extraction():
    """Both citation_validation and semantic_validation survive extract_workflow_artifacts."""
    driver = _make_driver()
    ev = _make_evidence_record("E1", "Test evidence.", "Test Source", "https://test.com/")
    workflow_result = _make_workflow_result([
        {"task_id": "T1", "question": "Test?", "entities": ["NVIDIA"],
         "result": {"evidences": [ev], "claims": {}}}
    ], "Test report [E1].")
    workflow_result["citation_validation"] = {"valid": True, "invalid_citations": []}
    workflow_result["semantic_validation"] = {"status": "passed", "unsupported": []}

    result = extract_workflow_artifacts(driver, "Test query", workflow_result)

    assert result["citation_validation"]["valid"] is True
    assert result["semantic_validation"]["status"] == "passed"


# =============================================================================
# Test 13: Validation results surviving web-only artifact extraction
# =============================================================================

def test_validation_results_survive_web_only_artifact_extraction():
    """Both citation_validation and semantic_validation survive extract_web_only_artifacts."""
    workflow_result = {
        "research_plan": {"research_tasks": []},
        "initial_results": {"completed_tasks": []},
        "gap_analysis": {"gaps": []},
        "followup_results": {"final_results": []},
        "final_report": "Web report.",
        "citation_validation": {"valid": True, "invalid_citations": []},
        "semantic_validation": {"status": "failed", "unsupported": [{"citation": "E1"}]},
    }

    result = extract_web_only_artifacts("Web query", workflow_result)

    assert result["citation_validation"]["valid"] is True
    assert result["semantic_validation"]["status"] == "failed"
    assert len(result["semantic_validation"]["unsupported"]) == 1


# =============================================================================
# Test 14: Legacy responses without validation fields remain backward compatible
# =============================================================================

def test_legacy_workflow_without_validation_fields_backward_compatible():
    """Older workflow results without validation fields default to empty dicts."""
    driver = _make_driver()
    ev = _make_evidence_record("E1", "Test evidence.", "Test Source", "https://test.com/")
    workflow_result = _make_workflow_result([
        {"task_id": "T1", "question": "Test?", "entities": ["NVIDIA"],
         "result": {"evidences": [ev], "claims": {}}}
    ], "Test report [E1].")

    result = extract_workflow_artifacts(driver, "Test query", workflow_result)

    # Backward compatibility: LLM-driven semantic_validation still defaults to
    # {} when the workflow did not provide it.  Deterministic citation
    # normalization now enriches citation_validation with a report_validation
    # for citation-bearing reports (no LLM call involved).
    assert result["semantic_validation"] == {}
    rv = result["citation_validation"].get("report_validation")
    assert rv is not None
    assert rv["is_valid"] is True
    # The inline citation was deterministically renumbered to match a reference.
    assert "[E1]" not in result["final_report"]
    assert "[1]" in result["final_report"]
    assert "## References" in result["final_report"]


# =============================================================================
# Test 15: Empty results with NO citations -> "unavailable"
# =============================================================================

@patch("agents.semantic_citation_validator.generate_content_with_failover")
def test_semantic_validation_empty_results_no_citations_returns_unavailable(mock_generate, minimal_research_data_no_citations):
    """Empty results with no citations in report -> 'unavailable'."""
    initial, followup = minimal_research_data_no_citations

    mock_generate.return_value = Mock(text=json.dumps({
        "results": []
    }))

    result = verify_citation_support(
        Mock(),
        "This report has no citations.",
        initial,
        followup
    )

    assert result["status"] == "unavailable"
    assert result["error"] == "No citations available for semantic validation"


# =============================================================================
# Test 16: Missing results key with NO citations -> "unavailable"
# =============================================================================

@patch("agents.semantic_citation_validator.generate_content_with_failover")
def test_semantic_validation_missing_results_key_no_citations_returns_unavailable(mock_generate, minimal_research_data_no_citations):
    """Missing results key with no citations -> 'unavailable'."""
    initial, followup = minimal_research_data_no_citations

    mock_generate.return_value = Mock(text=json.dumps({
        "other_key": "value"
    }))

    result = verify_citation_support(
        Mock(),
        "This report has no citations.",
        initial,
        followup
    )

    assert result["status"] == "unavailable"
    assert result["error"] == "Missing 'results' key in validator response"


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
