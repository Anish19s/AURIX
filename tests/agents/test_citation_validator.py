from agents.citation_validator import (
    collect_valid_citations,
    validate_citations,
)


def test_collect_valid_citations_from_initial_and_followup_results():
    initial = {
        "completed_tasks": [{
            "result": {
                "evidences": [
                    {"evidence_id": "evidence_001"}
                ],
                "claims": {
                    "claim_001": {"description": "A claim"}
                },
                "results": [{
                    "url": "https://example.com/initial"
                }]
            }
        }]
    }

    followup = {
        "final_results": [{
            "result": {
                "results": [{
                    "url": "https://example.com/followup"
                }]
            }
        }]
    }

    valid = collect_valid_citations(initial, followup)

    assert valid["evidence_ids"] == {"evidence_001"}
    assert valid["claim_ids"] == {"claim_001"}
    assert valid["urls"] == {
        "https://example.com/initial",
        "https://example.com/followup",
    }


def test_validate_citations_accepts_initial_web_url():
    initial = {
        "completed_tasks": [{
            "result": {
                "results": [{
                    "url": "https://example.com/initial"
                }]
            }
        }]
    }

    valid = collect_valid_citations(initial, {"final_results": []})

    report = (
        "NVIDIA develops AI hardware according to this source "
        "https://example.com/initial"
    )

    result = validate_citations(report, valid)

    assert result["valid"] is True
    assert result["invalid_urls"] == []
    assert result["uncited_sentences"] == []


def test_validate_citations_rejects_unknown_web_url():
    valid = {
        "evidence_ids": set(),
        "claim_ids": set(),
        "urls": {"https://example.com/known"},
    }

    report = "NVIDIA develops AI hardware https://example.com/unknown"

    result = validate_citations(report, valid)

    assert result["valid"] is False
    assert result["invalid_urls"] == ["https://example.com/unknown"]


def test_validate_citations_preserves_evidence_and_claim_validation():
    valid = {
        "evidence_ids": {"evidence_001"},
        "claim_ids": {"claim_001"},
        "urls": set(),
    }

    report = (
        "NVIDIA develops GPUs [evidence_001]. "
        "NVIDIA is a technology company [claim_001]."
    )

    result = validate_citations(report, valid)

    assert result["valid"] is True
    assert result["invalid_evidence_ids"] == []
    assert result["invalid_claim_ids"] == []

def test_deterministic_claim_evidence_check_none_subject_no_crash():
    """A claim clause with no subject/entities must not crash the check.

    Regression: ``claim_subject`` could be None and was used in ``in`` against
    a string evidence subject, raising TypeError and aborting validation.
    """
    from agents.citation_validator import deterministic_claim_evidence_check

    report = "The results were positive. [evidence_E1]"
    evidence_records = [{
        "evidence_id": "evidence_E1",
        "text": "NVIDIA data center revenue grew.",
        "claims": [{
            "description": "NVIDIA data center revenue grew.",
            "subject": "NVIDIA",
            "predicate": "grew",
            "object": "revenue",
        }],
    }]
    claim_records = {}

    findings = deterministic_claim_evidence_check(
        report, evidence_records, claim_records
    )
    # No crash, and the entity-less clause is not mis-flagged as a high entity
    # mismatch (there is no claim subject to mismatch).
    assert findings, "expected a finding for the citation"
    assert all(f["severity"] != "high" or "entity_mismatch" not in
               [m["category"] for m in f["mismatches"]]
               for f in findings)
