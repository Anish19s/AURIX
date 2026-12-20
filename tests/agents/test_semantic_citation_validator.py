import json
from unittest.mock import patch, Mock

import pytest

from agents.semantic_citation_validator import verify_citation_support


@pytest.fixture
def research_data():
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


@patch("agents.semantic_citation_validator.generate_content_with_failover")
def test_verify_citation_support_collects_all_source_types(
    mock_generate, research_data
):
    initial, followup = research_data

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
            {
                "citation": "https://example.com/nvidia",
                "statement": "NVIDIA develops AI hardware.",
                "status": "uncertain",
                "reason": "The source is not conclusive."
            }
        ]
    }))

    result = verify_citation_support(
        Mock(),
        "NVIDIA develops GPUs [evidence_001]. "
        "NVIDIA is a technology company [claim_001]. "
        "NVIDIA GPU development is documented [claim_002]. "
        "Related AI hardware evidence [evidence_003]. "
        "Further details: https://example.com/nvidia",
        initial,
        followup
    )

    prompt = mock_generate.call_args.args[1]

    assert "NVIDIA develops GPUs." in prompt
    assert "claim_001" in prompt
    assert "claim_002" in prompt
    assert "evidence_003" in prompt
    assert "https://example.com/nvidia" in prompt
    assert len(result["supported"]) == 2
    assert len(result["uncertain"]) == 1
    assert result["unsupported"] == []


@patch("agents.semantic_citation_validator.generate_content_with_failover")
def test_verify_citation_support_classifies_unsupported(
    mock_generate, research_data
):
    initial, followup = research_data

    mock_generate.return_value = Mock(text=json.dumps({
        "results": [{
            "citation": "evidence_001",
            "statement": "NVIDIA manufactures smartphones.",
            "status": "unsupported",
            "reason": "The passage does not support this."
        }]
    }))

    result = verify_citation_support(
        Mock(),
        "NVIDIA manufactures smartphones [evidence_001].",
        initial,
        followup
    )

    assert len(result["unsupported"]) == 1
    assert result["supported"] == []


@patch("agents.semantic_citation_validator.generate_content_with_failover")
def test_verify_citation_support_rejects_empty_response(
    mock_generate, research_data
):
    initial, followup = research_data
    mock_generate.return_value = Mock(text="")

    with pytest.raises(ValueError):
        verify_citation_support(
            Mock(),
            "NVIDIA develops GPUs [evidence_001].",
            initial,
            followup
        )


@patch("agents.semantic_citation_validator.generate_content_with_failover")
def test_verify_citation_support_rejects_invalid_json(
    mock_generate, research_data
):
    initial, followup = research_data
    mock_generate.return_value = Mock(text="not valid json")

    with pytest.raises(json.JSONDecodeError):
        verify_citation_support(
            Mock(),
            "NVIDIA develops GPUs [evidence_001].",
            initial,
            followup
        )



@patch("agents.semantic_citation_validator.generate_content_with_failover")
def test_verify_citation_support_collects_initial_web_sources(mock_generate):
    initial = {
        "completed_tasks": [{
            "task_id": "task_001",
            "result": {
                "results": [{
                    "url": "https://example.com/initial",
                    "title": "AI Infrastructure Report",
                    "content": "NVIDIA develops AI infrastructure and GPUs."
                }]
            }
        }]
    }

    followup = {"final_results": []}

    mock_generate.return_value = Mock(text=json.dumps({
        "results": [{
            "citation": "https://example.com/initial",
            "statement": "NVIDIA develops AI infrastructure.",
            "status": "supported",
            "reason": "Directly supported by the source."
        }]
    }))

    result = verify_citation_support(
        Mock(),
        "NVIDIA develops AI infrastructure. "
        "Source: https://example.com/initial",
        initial,
        followup
    )

    prompt = mock_generate.call_args.args[1]

    assert "AI Infrastructure Report" in prompt
    assert "NVIDIA develops AI infrastructure and GPUs." in prompt
    assert "https://example.com/initial" in prompt
    assert len(result["supported"]) == 1