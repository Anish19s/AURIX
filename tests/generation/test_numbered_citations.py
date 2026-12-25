"""Deterministic tests for numbered-citation conversion and validation.

No LLM calls: these exercise the pure functions in
``generation/numbered_citations`` with synthetic report/reference/evidence
records.
"""
import pytest

from generation.numbered_citations import (
    convert_report_to_numbered,
    validate_numbered_report,
)


def _references():
    return [
        {"index": 1, "id": "src-01", "title": "NVIDIA 10-K",
         "url": "https://nvidia.com/10k", "publisher": "NVIDIA"},
        {"index": 2, "id": "src-02", "title": "NVIDIA Press",
         "url": "https://nvidia.com/press", "publisher": "NVIDIA"},
        {"index": 3, "id": "src-03", "title": "SEC Filing",
         "url": "https://sec.gov/filing", "publisher": "SEC"},
    ]


def _evidences():
    return [
        {"evidence_id": "evidence_001", "citation_index": 1},
        {"evidence_id": "evidence_002", "citation_index": 2},
        {"evidence_id": "evidence_003", "citation_index": 3},
    ]


def test_inline_evidence_ids_converted_to_numbers():
    report = "Revenue grew [evidence_001] and products launched [evidence_002]."
    result = convert_report_to_numbered(report, _references(), evidences=_evidences())
    assert "[1]" in result["report"]
    assert "[2]" in result["report"]
    assert "[evidence_001]" not in result["report"]
    assert result["unknown_citations"] == []


def test_legacy_simple_ids_converted():
    report = "NVIDIA expanded [E1] and GPUs [E2]."
    references = [
        {"index": 1, "id": "E1", "title": "Report", "url": "https://r1"},
        {"index": 2, "id": "E2", "title": "GPUs", "url": "https://r2"},
    ]
    result = convert_report_to_numbered(report, references)
    assert "[1]" in result["report"]
    assert "[2]" in result["report"]


def test_url_removed_from_prose_and_referenced():
    report = "Details are at https://nvidia.com/press for the numbers [evidence_002]."
    result = convert_report_to_numbered(report, _references(), evidences=_evidences())
    # URL removed from the prose body...
    assert "https://nvidia.com/press" not in result["report"].split("## References")[0]
    # ...and represented as a clean link in the References section.
    assert "<https://nvidia.com/press>" in result["report"]
    assert "## References" in result["report"]


def test_references_section_has_clean_clickable_links():
    report = "Claim [evidence_001]."
    result = convert_report_to_numbered(report, _references(), evidences=_evidences())
    assert "## References" in result["report"]
    assert "[1] NVIDIA 10-K" in result["report"]
    assert "<https://nvidia.com/10k>" in result["report"]


def test_unknown_citation_flagged_not_renumbered():
    report = "Claim [evidence_999] is unknown."
    result = convert_report_to_numbered(report, _references(), evidences=_evidences())
    # The unresolved token is left intact and reported.
    assert "[evidence_999]" in result["report"]
    assert "evidence_999" in result["unknown_citations"]
    validation = validate_numbered_report(result["report"], _references(), _evidences())
    assert validation["is_valid"] is False
    assert any(e["code"] == "unresolved_citation" for e in validation["errors"])


def test_no_references_leaves_report_and_flags_citations():
    report = "Claim [evidence_001]."
    result = convert_report_to_numbered(report, [])
    assert result["report"] == report
    assert "evidence_001" in result["unknown_citations"]
    assert result["references_section"] == ""


def test_duplicate_references_consolidated_by_number():
    # Two references entries pointing at the same underlying source should be
    # a concern of the caller; here we verify numbering stays sequential and
    # stable when references are already deduped.
    references = _references()
    result = convert_report_to_numbered(
        "A [evidence_001] B [evidence_002] C [evidence_003].",
        references,
        evidences=_evidences(),
    )
    # Numbers follow reference order, not first-appearance reordering.
    assert "[1]" in result["report"]
    assert "[2]" in result["report"]
    assert "[3]" in result["report"]


# ---------------------------------------------------------------------------
# Validation: section 5 cases
# ---------------------------------------------------------------------------

def test_validation_clean_report_is_valid():
    report = "Revenue grew [1] and products launched [2].\n\n## References\n\n[1] A — <https://a.com>\n[2] B — <https://b.com>"
    references = _references()[:2]
    validation = validate_numbered_report(report, references, _evidences()[:2])
    assert validation["is_valid"] is True
    assert validation["errors"] == []


def test_validation_uncited_reference_is_warning():
    report = "Only [1] is cited.\n\n## References\n\n[1] A\n[2] B"
    references = _references()[:2]
    validation = validate_numbered_report(report, references, _evidences()[:2])
    assert validation["is_valid"] is True  # warning, not error
    assert any(w["code"] == "uncited_references" for w in validation["warnings"])
    assert 2 in [n for w in validation["warnings"] if w["code"] == "uncited_references" for n in w["numbers"]]


def test_validation_numbered_citation_without_source():
    report = "Text [99].\n\n## References\n\n[1] A"
    validation = validate_numbered_report(report, _references()[:1])
    assert validation["is_valid"] is False
    assert any(e["code"] == "numbered_citation_without_source" for e in validation["errors"])


def test_validation_duplicate_reference_numbering():
    references = [
        {"index": 1, "title": "A"},
        {"index": 1, "title": "B"},
    ]
    validation = validate_numbered_report("Text [1].", references)
    assert validation["is_valid"] is False
    assert any(e["code"] == "duplicate_reference_numbering" for e in validation["errors"])


def test_validation_raw_urls_in_prose_warning():
    report = "See https://a.com/x for details [1].\n\n## References\n\n[1] A — <https://a.com/x>"
    references = _references()[:1]
    validation = validate_numbered_report(report, references, _evidences()[:1])
    assert any(w["code"] == "raw_urls_in_prose" for w in validation["warnings"])


def test_validation_invalid_reference_url_warning():
    references = [{"index": 1, "title": "x", "url": "ftp://x.com"}]
    validation = validate_numbered_report("Text [1].", references)
    assert any(w["code"] == "invalid_reference_url" for w in validation["warnings"])


def test_validation_citations_without_references():
    validation = validate_numbered_report("Claim [evidence_9].", [])
    assert validation["is_valid"] is False
    codes = {e["code"] for e in validation["errors"]}
    assert "citations_without_references" in codes


def test_validation_non_http_url_and_missing_title_url():
    references = [
        {"index": 1, "title": "ok", "url": "https://ok.com"},
        {"index": 2, "title": "bad", "url": "javascript:alert(1)"},
        {"index": 3},
    ]
    validation = validate_numbered_report("Text [1] [2] [3].", references)
    codes = {w["code"] for w in validation["warnings"]}
    assert "invalid_reference_url" in codes
    assert "reference_without_title_or_url" in codes


def test_conversion_is_idempotent():
    """Running conversion twice yields the same result and one References block."""
    references = _references()
    evidences = _evidences()
    first = "Claim [evidence_001] and [evidence_002] and [evidence_003]."
    once = convert_report_to_numbered(first, references, evidences=evidences)
    twice = convert_report_to_numbered(once["report"], references, evidences=evidences)
    assert twice["report"] == once["report"]
    assert twice["report"].count("## References") == 1


def test_citation_free_report_does_not_gain_references_section():
    references = _references()
    result = convert_report_to_numbered("NVIDIA revenue grew.", references)
    assert result["report"] == "NVIDIA revenue grew."
    assert result["references_section"] == ""
    assert "## References" not in result["report"]


def test_already_numbered_report_is_not_renumbered_and_keeps_section():
    references = _references()[:2]
    already = "Claim [1] and [2].\n\n## References\n\n[1] A — <https://a.com>\n[2] B — <https://b.com>"
    result = convert_report_to_numbered(already, references)
    assert result["report"].count("## References") == 1
    assert "[1]" in result["report"].split("## References")[0]
    assert "[2]" in result["report"].split("## References")[0]
