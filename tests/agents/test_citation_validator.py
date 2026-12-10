from agents.citation_validator import (
    collect_valid_citations,
    validate_citations,
    find_uncited_sentences
)


def test_collect_valid_citations():
    initial = {
        "completed_tasks": [
            {
                "result": {
                    "evidences": [
                        {"evidence_id": "evidence_001"}
                    ],
                    "claims": {
                        "claim_001": {"description": "Test claim"}
                    }
                }
            }
        ]
    }

    followup = {
        "final_results": [
            {
                "result": {
                    "results": [
                        {"url": "https://example.com/source"}
                    ]
                }
            }
        ]
    }

    result = collect_valid_citations(initial, followup)

    assert "evidence_001" in result["evidence_ids"]
    assert "claim_001" in result["claim_ids"]
    assert "https://example.com/source" in result["urls"]


def test_validate_citations_accepts_valid_references():
    valid = {
        "evidence_ids": {"evidence_001"},
        "claim_ids": {"claim_001"},
        "urls": {"https://example.com/source"}
    }

    report = """
    NVIDIA produces GPUs [evidence_001].
    NVIDIA has partnerships [claim_001].
    Source: https://example.com/source
    """

    result = validate_citations(report, valid)

    assert result["valid"] is True
    assert result["invalid_evidence_ids"] == []
    assert result["invalid_urls"] == []


def test_validate_citations_detects_fabricated_references():
    valid = {
        "evidence_ids": {"evidence_001"},
        "claim_ids": {"claim_001"},
        "urls": {"https://example.com/source"}
    }

    report = """
    NVIDIA produces GPUs [evidence_999].
    NVIDIA has partnerships [claim_999].
    Source: https://fake-source.com/article
    """

    result = validate_citations(report, valid)

    assert result["valid"] is False
    assert "evidence_999" in result["invalid_evidence_ids"]
    assert "claim_999" in result["invalid_claim_ids"]    
    assert "https://fake-source.com/article" in result["invalid_urls"]



def test_find_uncited_sentences():
    report = (
        "NVIDIA produces GPUs [evidence_001]. "
        "Its revenue increased significantly. "
        "Source details are available at https://example.com/source"
    )

    result = find_uncited_sentences(report)

    assert len(result) == 1
    assert "Its revenue increased significantly." in result


def test_find_uncited_sentences_empty_report():
    assert find_uncited_sentences("") == []
