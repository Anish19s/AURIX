"""Regression tests for validation-result propagation fix.

These tests verify that citation_validation and semantic_validation
fields are correctly preserved through the extraction and serialization pipeline.
"""

import json
from backend.core.research_adapter import (
    extract_workflow_artifacts,
    extract_web_only_artifacts,
)


def _make_driver():
    """Return None so graph-building functions return empty results."""
    return None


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


# =============================================================================
# Test 1: Both validation dictionaries populated - all fields survive
# =============================================================================
def test_both_validations_populated_survive_extraction():
    """When both citation_validation and semantic_validation are populated,
    all nested fields should survive extraction and serialization."""
    driver = _make_driver()

    nvidia_evidence = _make_evidence_record(
        "evidence_001",
        "NVIDIA revenue grew 162%.",
        "NVIDIA 10-K",
        "https://sec.gov/...",
        score=0.9,
        rerank_score=8.0,
        citation_index=1,
    )

    completed_tasks = [
        {
            "task_id": "T1",
            "question": "NVIDIA revenue?",
            "entities": ["NVIDIA"],
            "result": {
                "evidences": [nvidia_evidence],
                "claims": {},
            },
        }
    ]

    # Populated validation results (as returned by run_research_workflow)
    workflow_result = _make_workflow_result(completed_tasks, "NVIDIA revenue grew [evidence_001].")
    workflow_result["citation_validation"] = {
        "valid": True,
        "invalid_citations": [],
        "invalid_evidence_ids": [],
        "invalid_claim_ids": [],
        "invalid_urls": [],
        "valid_evidence_ids": ["evidence_001"],
        "valid_claim_ids": [],
        "valid_urls": [],
        "uncited_source_map": {
            "evidence_001": {
                "source_title": "NVIDIA 10-K",
                "source_url": "https://sec.gov/...",
                "resolved": True,
            }
        },
        "citation_coverage_valid": True,
    }
    workflow_result["semantic_validation"] = {
        "status": "completed",
        "results": [
            {
                "citation": "evidence_001",
                "statement": "NVIDIA revenue grew 162%.",
                "status": "supported",
                "reason": "Directly supported by 10-K filing.",
            }
        ],
        "supported": [{"citation": "evidence_001", "status": "supported"}],
        "partially_supported": [],
        "unsupported": [],
        "uncertain": [],
    }

    result = extract_workflow_artifacts(
        driver,
        "NVIDIA revenue analysis",
        workflow_result,
    )

    # Both validation dicts present
    assert "citation_validation" in result
    assert "semantic_validation" in result

    # citation_validation fields preserved
    cv = result["citation_validation"]
    assert cv["valid"] is True
    assert cv["citation_coverage_valid"] is True
    assert cv["uncited_source_map"]["evidence_001"]["resolved"] is True

    # semantic_validation fields preserved
    sv = result["semantic_validation"]
    assert sv["status"] == "completed"
    assert len(sv["results"]) == 1
    assert sv["results"][0]["status"] == "supported"
    assert sv["results"][0]["citation"] == "evidence_001"

    # Serialization round-trip
    json_str = json.dumps(result)
    parsed = json.loads(json_str)
    assert parsed["citation_validation"]["valid"] is True
    assert parsed["semantic_validation"]["status"] == "completed"


# =============================================================================
# Test 2: Semantic validation unavailable - status and error survive
# =============================================================================
def test_semantic_validation_unavailable_status_error_survive():
    """When semantic validation fails (status='unavailable'),
    the status and error should survive extraction."""
    driver = _make_driver()

    nvidia_evidence = _make_evidence_record(
        "evidence_001",
        "NVIDIA revenue grew.",
        "NVIDIA 10-K",
        "https://sec.gov/...",
    )

    completed_tasks = [
        {
            "task_id": "T1",
            "question": "NVIDIA revenue?",
            "entities": ["NVIDIA"],
            "result": {
                "evidences": [nvidia_evidence],
                "claims": {},
            },
        }
    ]

    workflow_result = _make_workflow_result(completed_tasks)
    workflow_result["citation_validation"] = {"valid": True, "invalid_citations": []}
    workflow_result["semantic_validation"] = {
        "status": "unavailable",
        "error": "LLM timeout after 120s",
        "results": [],
        "supported": [],
        "unsupported": [],
        "uncertain": [],
    }

    result = extract_workflow_artifacts(
        driver,
        "NVIDIA revenue analysis",
        workflow_result,
    )

    sv = result["semantic_validation"]
    assert sv["status"] == "unavailable"
    assert sv["error"] == "LLM timeout after 120s"
    assert sv["results"] == []

    # Serialization round-trip
    json_str = json.dumps(result)
    parsed = json.loads(json_str)
    assert parsed["semantic_validation"]["status"] == "unavailable"
    assert parsed["semantic_validation"]["error"] == "LLM timeout after 120s"


# =============================================================================
# Test 3: Citation validation with diagnostic details - details survive
# =============================================================================
def test_citation_validation_diagnostic_details_survive():
    """Citation validation diagnostic details (invalid IDs, uncited sentences)
    should survive extraction."""
    driver = _make_driver()

    nvidia_evidence = _make_evidence_record(
        "evidence_001",
        "NVIDIA revenue grew.",
        "NVIDIA 10-K",
        "https://sec.gov/...",
    )

    completed_tasks = [
        {
            "task_id": "T1",
            "question": "NVIDIA revenue?",
            "entities": ["NVIDIA"],
            "result": {
                "evidences": [nvidia_evidence],
                "claims": {},
            },
        }
    ]

    workflow_result = _make_workflow_result(completed_tasks)
    workflow_result["citation_validation"] = {
        "valid": False,
        "invalid_citations": ["evidence_999"],
        "invalid_evidence_ids": ["evidence_999"],
        "invalid_claim_ids": ["claim_999"],
        "invalid_urls": ["https://unknown.com"],
        "valid_evidence_ids": ["evidence_001"],
        "valid_claim_ids": [],
        "valid_urls": ["https://sec.gov/..."],
        "uncited_sentences": ["NVIDIA stock is rising."],
        "citation_coverage_valid": False,
    }
    workflow_result["semantic_validation"] = {"status": "completed", "results": []}

    result = extract_workflow_artifacts(
        driver,
        "NVIDIA revenue analysis",
        workflow_result,
    )

    cv = result["citation_validation"]
    assert cv["valid"] is False
    assert cv["invalid_evidence_ids"] == ["evidence_999"]
    assert cv["invalid_claim_ids"] == ["claim_999"]
    assert cv["invalid_urls"] == ["https://unknown.com"]
    assert cv["uncited_sentences"] == ["NVIDIA stock is rising."]
    assert cv["citation_coverage_valid"] is False

    # Serialization round-trip
    json_str = json.dumps(result)
    parsed = json.loads(json_str)
    assert parsed["citation_validation"]["invalid_evidence_ids"] == ["evidence_999"]


# =============================================================================
# Test 4: Legacy workflow result without validation fields - backward compatible
# =============================================================================
def test_legacy_workflow_without_validation_fields_backward_compatible():
    """Older workflow results that genuinely lack validation fields
    should not cause errors and should default to empty dicts."""
    driver = _make_driver()

    nvidia_evidence = _make_evidence_record(
        "evidence_001",
        "NVIDIA revenue grew.",
        "NVIDIA 10-K",
        "https://sec.gov/...",
    )

    completed_tasks = [
        {
            "task_id": "T1",
            "question": "NVIDIA revenue?",
            "entities": ["NVIDIA"],
            "result": {
                "evidences": [nvidia_evidence],
                "claims": {},
            },
        }
    ]

    # Legacy workflow result WITHOUT citation_validation or semantic_validation keys
    workflow_result = _make_workflow_result(completed_tasks)

    result = extract_workflow_artifacts(
        driver,
        "NVIDIA revenue analysis",
        workflow_result,
    )

    # Should default to empty dicts, not crash
    assert result["citation_validation"] == {}
    assert result["semantic_validation"] == {}

    # Serialization round-trip
    json_str = json.dumps(result)
    parsed = json.loads(json_str)
    assert parsed["citation_validation"] == {}
    assert parsed["semantic_validation"] == {}


# =============================================================================
# Test 5: Empty dictionaries supplied - remain empty
# =============================================================================
def test_empty_validation_dicts_remain_empty():
    """When workflow result explicitly supplies empty validation dicts,
    they should remain empty (not be replaced with defaults)."""
    driver = _make_driver()

    nvidia_evidence = _make_evidence_record(
        "evidence_001",
        "NVIDIA revenue grew.",
        "NVIDIA 10-K",
        "https://sec.gov/...",
    )

    completed_tasks = [
        {
            "task_id": "T1",
            "question": "NVIDIA revenue?",
            "entities": ["NVIDIA"],
            "result": {
                "evidences": [nvidia_evidence],
                "claims": {},
            },
        }
    ]

    workflow_result = _make_workflow_result(completed_tasks)
    workflow_result["citation_validation"] = {}
    workflow_result["semantic_validation"] = {}

    result = extract_workflow_artifacts(
        driver,
        "NVIDIA revenue analysis",
        workflow_result,
    )

    assert result["citation_validation"] == {}
    assert result["semantic_validation"] == {}


# =============================================================================
# Test 6: Web-only artifacts also preserve validation fields
# =============================================================================
def test_web_only_artifacts_preserve_validation():
    """extract_web_only_artifacts should also preserve validation fields."""
    workflow_result = {
        "research_plan": {"research_tasks": []},
        "initial_results": {"completed_tasks": []},
        "gap_analysis": {"gaps": []},
        "followup_results": {"final_results": []},
        "final_report": "Web research result.",
        "citation_validation": {"valid": True, "invalid_citations": []},
        "semantic_validation": {"status": "completed", "results": []},
    }

    result = extract_web_only_artifacts(
        "Web-only query",
        workflow_result,
    )

    assert result["citation_validation"]["valid"] is True
    assert result["semantic_validation"]["status"] == "completed"

    # Serialization round-trip
    json_str = json.dumps(result)
    parsed = json.loads(json_str)
    assert parsed["citation_validation"]["valid"] is True


# =============================================================================
# Test 7: Serialization through ResearchResponse schema (integration test)
# =============================================================================
def test_research_response_schema_includes_validation():
    """ResearchResponse Pydantic model should accept and serialize validation fields."""
    from backend.schemas.research import ResearchResponse

    # Build a minimal ResearchResponse with validation fields
    response_data = {
        "report_id": "test-123",
        "query": "Test query",
        "status": "completed",
        "generated_at": "2026-12-23T00:00:00Z",
        "final_report": "Test report.",
        "key_findings": [],
        "evidences": [],
        "references": [],
        "displayed_references": [],
        "research_gaps": [],
        "research_process": {
            "stages": [],
            "tasks": [],
            "followup_results": [],
        },
        "knowledge_graph": {
            "report_id": "test-123",
            "query_focus": "Test query",
            "nodes": [],
            "edges": [],
        },
        "citation_validation": {"valid": True, "invalid_citations": []},
        "semantic_validation": {"status": "completed", "results": []},
    }

    response = ResearchResponse(**response_data)

    # Fields should be accessible
    assert response.citation_validation["valid"] is True
    assert response.semantic_validation["status"] == "completed"

    # Serialization
    json_str = response.model_dump_json()
    parsed = json.loads(json_str)
    assert parsed["citation_validation"]["valid"] is True
    assert parsed["semantic_validation"]["status"] == "completed"


if __name__ == "__main__":
    import pytest
    pytest.main([__file__, "-v"])
