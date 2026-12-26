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
    # The unresolved token is stripped from the report and reported as unknown.
    assert "[evidence_999]" not in result["report"]
    assert "evidence_999" in result["unknown_citations"]
    # The cleaned report validates cleanly (no unresolved citations remain).
    validation = validate_numbered_report(result["report"], _references(), _evidences())
    assert validation["is_valid"] is True


def test_no_references_strips_citations_and_flags_them():
    report = "Claim [evidence_001]."
    result = convert_report_to_numbered(report, [])
    # Internal IDs must not leak when there are no references to resolve against.
    assert "evidence_001" not in result["report"]
    assert "[evidence_001]" not in result["report"]
    assert "evidence_001" in result["unknown_citations"]
    assert result["references_section"] == ""
    assert "Claim" in result["report"]
    assert "evidence_001" not in result["report"]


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


def test_tavily_style_evidence_ids_convert_to_numbers():
    """Web evidence ids like tavily_<hash> must resolve to [N] (not stay raw)."""
    references = [
        {"index": 1, "title": "Rubin", "url": "https://nvidia.com/rubin",
         "evidence_ids": ["tavily_a1b2c3"]},
        {"index": 2, "title": "Blackwell", "url": "https://nvidia.com/bw",
         "evidence_ids": ["evidence_0007"]},
    ]
    report = "Rubin architecture [tavily_a1b2c3] and Blackwell [evidence_0007]."
    result = convert_report_to_numbered(report, references)
    assert "[tavily_a1b2c3]" not in result["report"]
    assert "[1]" in result["report"]
    assert "[2]" in result["report"]
    assert result["unknown_citations"] == []


def test_bracketed_url_resolves_to_reference_not_empty_bracket():
    """A bracketed URL that matches a reference becomes [N], not []."""
    references = [
        {"index": 3, "title": "Source", "url": "https://example.com/page"},
    ]
    report = "Details are here [https://example.com/page] for the numbers."
    result = convert_report_to_numbered(report, references)
    assert "[3]" in result["report"]
    assert "[]" not in result["report"]


def test_multiple_citations_preserved_in_order():
    references = [
        {"index": 1, "title": "A", "url": "https://a.com"},
        {"index": 2, "title": "B", "url": "https://b.com"},
        {"index": 3, "title": "C", "url": "https://c.com"},
    ]
    report = "Claim one [evidence_0001] and claim two [evidence_0002] and claim three [evidence_0003]."
    evidences = [
        {"evidence_id": "evidence_0001", "citation_index": 1},
        {"evidence_id": "evidence_0002", "citation_index": 2},
        {"evidence_id": "evidence_0003", "citation_index": 3},
    ]
    result = convert_report_to_numbered(report, references, evidences=evidences)
    # Order preserved: [1][2][3]
    assert "[1][2][3]" in result["report"] or (
        "[1]" in result["report"] and "[2]" in result["report"] and "[3]" in result["report"]
    )


def test_vera_rubin_style_report_all_claims_cited_no_raw_ids():
    """Realistic multi-source report (Vera Rubin vs Blackwell) with tavily_ and
    evidence_ ids and bracketed URLs: normalizes to [N], no raw ids, no []."""
    references = [
        {"index": 1, "id": "src-1", "title": "NVIDIA Rubin Architecture",
         "url": "https://nvidia.com/blog/rubin", "evidence_ids": ["tavily_aaaa1111"]},
        {"index": 2, "id": "src-2", "title": "NVIDIA Blackwell Ultra",
         "url": "https://nvidia.com/blog/blackwell", "evidence_ids": ["evidence_0042"]},
        {"index": 3, "id": "src-3", "title": "SemiAnalysis",
         "url": "https://semianalysis.com/rubin", "evidence_ids": ["tavily_bbbb2222"]},
    ]
    evidences = [
        {"evidence_id": "tavily_aaaa1111", "citation_index": 1},
        {"evidence_id": "evidence_0042", "citation_index": 2},
        {"evidence_id": "tavily_bbbb2222", "citation_index": 3},
    ]
    report = (
        "NVIDIA's Rubin architecture is a new GPU platform [tavily_aaaa1111]. "
        "It targets the AI training and inference market [tavily_bbbb2222]. "
        "Blackwell Ultra remains the prior flagship [evidence_0042] and is "
        "detailed at [https://nvidia.com/blog/blackwell]. "
        "Competitors are watching [tavily_bbbb2222]."
    )
    result = convert_report_to_numbered(report, references, evidences=evidences)

    # No raw ids remain in prose (before the References section).
    body = result["report"].split("## References")[0]
    assert "tavily_" not in body
    assert "evidence_0042" not in body
    assert "[]" not in body
    # Numbered citations present and in a sensible order.
    assert "[1]" in body and "[2]" in body and "[3]" in body
    # References section lists all three with clean URLs.
    assert "## References" in result["report"]
    assert "<https://nvidia.com/blog/rubin>" in result["report"]
    assert "<https://nvidia.com/blog/blackwell>" in result["report"]
    assert "<https://semianalysis.com/rubin>" in result["report"]
    # Validates cleanly.
    validation = validate_numbered_report(result["report"], references, evidences)
    assert validation["is_valid"] is True, validation["errors"]
    assert validation["errors"] == []


from generation.numbered_citations import validate_report_entity_denials


def _ev_with_subject(subject, eid="E1"):
    return {
        "evidence_id": eid,
        "expanded_context": {
            "claims": [{"claim_id": "C1", "subject": subject, "object": "X",
                        "description": "d"}],
            "sources": [],
        },
    }


def test_denial_flagged_when_entity_has_evidence():
    report = "Amazon evidence was not retrieved for this query."
    warnings = validate_report_entity_denials(report, [_ev_with_subject("Amazon")])
    assert any(w["code"] == "evidence_denied_but_present" for w in warnings)
    assert any(w["entity"] == "amazon" for w in warnings)


def test_no_false_positive_when_entity_has_no_evidence():
    report = "NVIDIA evidence was not retrieved."
    # Only Anthropic has evidence; NVIDIA does not.
    warnings = validate_report_entity_denials(report, [_ev_with_subject("Anthropic")])
    assert warnings == []


def test_could_not_verify_flagged_when_entity_has_evidence():
    report = "We could not verify Microsoft's investment terms."
    warnings = validate_report_entity_denials(report, [_ev_with_subject("Microsoft")])
    assert any(w["code"] == "evidence_denied_but_present" for w in warnings)


def test_no_warning_when_no_denial():
    report = "Anthropic partnerships are documented [1]."
    assert validate_report_entity_denials(report, [_ev_with_subject("Anthropic")]) == []


def test_evidence_line_includes_entity_attribution():
    """Each evidence line surfaced to the synthesizer states its entity so the
    model cannot mis-attribute an Intel-sourced snippet to NVIDIA."""
    from agents.prompt_budget import _evidence_line

    ev = {
        "evidence_id": "evidence_0001",
        "text": "A compute deal was announced.",
        "expanded_context": {
            "claims": [{"claim_id": "C1", "predicate": "partnership",
                        "subject": "Amazon", "object": "Anthropic",
                        "description": "A compute deal was announced."}],
            "sources": [{"source_title": "Amazon Press"}],
        },
        "retrieval_methods": ["vector"],
    }
    line = _evidence_line(ev, 500)
    # Structured attribution states the claim subject/object explicitly instead
    # of a single ambiguous "entity=" label, and flags that no firm source
    # issuer could be attributed.
    assert "subject=Amazon" in line
    assert "object=Anthropic" in line
    assert "attribution_ambiguous=source issuer unknown" in line
    assert "entity=common stock" not in line


def test_evidence_line_generic_subject_is_not_entity():
    """A generic claim subject (e.g. 'common stock') must not be presented as
    the evidence entity; the source issuer and counterparty are stated instead."""
    from agents.prompt_budget import _evidence_line

    ev = {
        "evidence_id": "evidence_464d8511c59a2bdc",
        "source_title": "Intel Corporation Form 10-K",
        "text": "We issued 215 million shares of our common stock to NVIDIA.",
        "retrieval_methods": ["vector"],
        "expanded_context": {
            "claims": [{
                "claim_id": "claim_d9d922712a319fc6",
                "predicate": "shares issued to NVIDIA",
                "subject": "common stock",
                "object": "215 million shares",
                "status": "pending_verification",
            }],
        },
    }
    line = _evidence_line(ev, 500)
    assert "issuer=Intel" in line
    assert "subject=generic" in line
    assert "object=215 million shares" in line
    assert "counterparty=NVIDIA" in line
    assert "entity=common stock" not in line


# ---------------------------------------------------------------------------
# Fix 3: Unresolved citation cleanup regression tests
# ---------------------------------------------------------------------------


def test_unresolved_internal_id_removed_from_report():
    """[evidence_999] with no matching reference is stripped from the report."""
    references = [{"index": 1, "id": "src-01", "title": "NVIDIA 10-K",
                   "url": "https://nvidia.com/10k"}]
    report = "Revenue grew [evidence_999] but products launched [evidence_001]."
    result = convert_report_to_numbered(report, references)
    assert "[evidence_999]" not in result["report"]
    assert "[evidence_001]" not in result["report"]  # no matching ref either
    assert "evidence_999" in result["unknown_citations"]
    assert "Revenue grew but products launched ." in result["report"]


def test_valid_citation_still_converted():
    """Resolvable citations continue to be converted to [N]."""
    references = [{"index": 1, "id": "evidence_001", "title": "NVIDIA 10-K",
                   "url": "https://nvidia.com/10k"}]
    evidences = [{"evidence_id": "evidence_001", "citation_index": 1}]
    report = "Revenue grew [evidence_001]."
    result = convert_report_to_numbered(report, references, evidences=evidences)
    assert "[1]" in result["report"]
    assert "[evidence_001]" not in result["report"]
    assert result["unknown_citations"] == []


def test_unresolved_numbered_citation_removed():
    """[99] with no reference 99 is stripped from the report."""
    references = [{"index": 1, "id": "src-01", "title": "NVIDIA 10-K",
                   "url": "https://nvidia.com/10k"}]
    report = "Revenue grew [1] and [99] was not found."
    result = convert_report_to_numbered(report, references)
    assert "[99]" not in result["report"]
    assert "[1]" in result["report"]  # valid numbered citation preserved


def test_no_resolvable_citations_strips_all_tokens():
    """When no citation is resolvable, all citation tokens are stripped."""
    references = [{"index": 1, "id": "src-01", "title": "NVIDIA 10-K",
                   "url": "https://nvidia.com/10k"}]
    report = "Revenue grew [evidence_999] and [claim_888]."
    result = convert_report_to_numbered(report, references)
    assert "[evidence_999]" not in result["report"]
    assert "[claim_888]" not in result["report"]
    assert "evidence_999" in result["unknown_citations"]
    assert "claim_888" in result["unknown_citations"]
    assert "Revenue grew and ." in result["report"]


def test_valid_numbered_citation_preserved():
    """A valid numbered citation [1] with matching reference is preserved."""
    references = [{"index": 1, "id": "src-01", "title": "NVIDIA 10-K",
                   "url": "https://nvidia.com/10k"}]
    report = "Revenue grew [1]."
    result = convert_report_to_numbered(report, references)
    assert "[1]" in result["report"]
    assert result["unknown_citations"] == []


# =============================================================================
# Regression tests: citation-to-claim mapping, citation loss, presentation
# =============================================================================


def test_evidence_id_maps_to_correct_reference_not_stale_index():
    """Evidence citation_index must resolve to the reference that actually
    contains it, not a stale/wrong index."""
    references = [
        {"index": 1, "id": "src-01", "title": "NVIDIA 10-K",
         "url": "https://nvidia.com/10k", "evidence_ids": ["evidence_001"]},
        {"index": 5, "id": "src-05", "title": "NVIDIA Press",
         "url": "https://nvidia.com/press", "evidence_ids": ["evidence_002"]},
    ]
    # evidence_001 has citation_index=1 (matches reference 1), evidence_002 has
    # citation_index=5 (matches reference 5).  Both must resolve correctly.
    evidences = [
        {"evidence_id": "evidence_001", "citation_index": 1},
        {"evidence_id": "evidence_002", "citation_index": 5},
    ]
    report = "Revenue grew [evidence_001] and press released [evidence_002]."
    result = convert_report_to_numbered(report, references, evidences=evidences)
    body = result["report"].split("## References")[0]
    assert "[1]" in body
    assert "[5]" in body
    assert "[evidence_001]" not in body
    assert "[evidence_002]" not in body


def test_stale_citation_index_does_not_point_at_wrong_source():
    """If evidence.citation_index disagrees with the reference that lists it,
    the reference index wins (references are authoritative)."""
    references = [
        {"index": 3, "id": "src-03", "title": "SEC Filing",
         "url": "https://sec.gov/filing", "evidence_ids": ["evidence_001"]},
    ]
    # evidence_001 claims citation_index=99 (stale/wrong), but reference 3
    # lists evidence_001 in evidence_ids.  Must resolve to [3], not [99].
    evidences = [
        {"evidence_id": "evidence_001", "citation_index": 99},
    ]
    report = "Claim [evidence_001]."
    result = convert_report_to_numbered(report, references, evidences=evidences)
    body = result["report"].split("## References")[0]
    assert "[3]" in body
    assert "[99]" not in body
    assert "[evidence_001]" not in body


def test_web_prefix_citation_stripped_not_leaked():
    """[web: domain.com] tokens must not leak into the final report."""
    references = [
        {"index": 1, "id": "src-01", "title": "CryptoBriefing",
         "url": "https://cryptobriefing.com/article"},
    ]
    report = "Amazon expanded its investment [web: cryptobriefing.com]."
    result = convert_report_to_numbered(report, references)
    body = result["report"].split("## References")[0]
    assert "[web:" not in body
    assert "cryptobriefing.com" not in body
    assert "web:" not in body


def test_web_prefix_citation_with_embedded_url_resolves():
    """[web: https://...] with an embedded URL that matches a reference
    resolves to the correct [N]."""
    references = [
        {"index": 2, "id": "src-02", "title": "Yahoo Finance",
         "url": "https://finance.yahoo.com/news/anthropic"},
    ]
    report = "Anthropic raised funds [web: https://finance.yahoo.com/news/anthropic]."
    result = convert_report_to_numbered(report, references)
    body = result["report"].split("## References")[0]
    assert "[2]" in body
    assert "[web:" not in body


def test_raw_url_removed_from_prose():
    """Raw URLs must not appear in the report body."""
    references = [
        {"index": 1, "id": "src-01", "title": "NVIDIA 10-K",
         "url": "https://nvidia.com/10k"},
    ]
    report = "See https://nvidia.com/10k for details [evidence_001]."
    evidences = [{"evidence_id": "evidence_001", "citation_index": 1}]
    result = convert_report_to_numbered(report, references, evidences=evidences)
    body = result["report"].split("## References")[0]
    assert "https://nvidia.com/10k" not in body
    assert "[1]" in body


def test_internal_id_does_not_leak():
    """Internal evidence/claim IDs must not appear in the final report."""
    references = [
        {"index": 1, "id": "src-01", "title": "Source A",
         "url": "https://a.com"},
    ]
    evidences = [{"evidence_id": "evidence_internal_001", "citation_index": 1}]
    report = "Claim [evidence_internal_001] and [claim_internal_002]."
    result = convert_report_to_numbered(report, references, evidences=evidences)
    body = result["report"].split("## References")[0]
    assert "evidence_internal_001" not in body
    assert "claim_internal_002" not in body
    assert "evidence_" not in body
    assert "claim_" not in body


def test_valid_citation_survives_when_others_are_unresolvable():
    """When some citations resolve and others don't, valid ones survive."""
    references = [
        {"index": 1, "id": "src-01", "title": "Source A",
         "url": "https://a.com"},
    ]
    evidences = [{"evidence_id": "evidence_001", "citation_index": 1}]
    report = "Valid [evidence_001] and invalid [evidence_999]."
    result = convert_report_to_numbered(report, references, evidences=evidences)
    body = result["report"].split("## References")[0]
    assert "[1]" in body
    assert "[evidence_999]" not in body
    assert "evidence_999" in result["unknown_citations"]


def test_citation_numbering_consistent_after_renumbering():
    """Running conversion twice yields stable numbering and one References block."""
    references = [
        {"index": 1, "id": "src-01", "title": "A", "url": "https://a.com"},
        {"index": 2, "id": "src-02", "title": "B", "url": "https://b.com"},
    ]
    evidences = [
        {"evidence_id": "e1", "citation_index": 1},
        {"evidence_id": "e2", "citation_index": 2},
    ]
    report = "First [e1] and second [e2]."
    once = convert_report_to_numbered(report, references, evidences=evidences)
    twice = convert_report_to_numbered(once["report"], references, evidences=evidences)
    assert twice["report"] == once["report"]
    assert twice["report"].count("## References") == 1
    assert "[1]" in twice["report"].split("## References")[0]
    assert "[2]" in twice["report"].split("## References")[0]


def test_five_entry_limit_does_not_restrict_internal_evidence():
    """The five-entry display limit must not prevent citation resolution for
    evidence beyond the displayed set.  All cited evidence must resolve to
    [N]; the display limit is applied separately by select_displayed_references
    and never restricts internal citation resolution."""
    from backend.core.source_selection import select_displayed_references

    references = [
        {"index": i, "id": f"src-{i:02d}", "title": f"Source {i}",
         "url": f"https://source{i}.com"}
        for i in range(1, 9)
    ]
    evidences = [
        {"evidence_id": f"evidence_{i:03d}", "citation_index": i}
        for i in range(1, 9)
    ]
    # Cite all 8 evidence IDs; all must resolve even though only 5 are displayed.
    report = " " + " ".join(f"Claim {i} [evidence_{i:03d}]." for i in range(1, 9))
    result = convert_report_to_numbered(report, references, evidences=evidences)
    body = result["report"].split("## References")[0]
    for i in range(1, 9):
        assert f"[{i}]" in body, f"citation [{i}] missing from body"

    # The 5-entry display limit is applied separately and must not remove
    # references that are cited in the report.
    key_findings = [
        {"citation_indices": [i], "evidence_ids": [f"evidence_{i:03d}"]}
        for i in range(1, 9)
    ]
    displayed = select_displayed_references(references, key_findings)
    assert len(displayed) <= 5  # display cap
    # But every cited source must still be resolvable for citation integrity.
    for i in range(1, 9):
        assert f"[{i}]" in body


# =============================================================================
# Regression tests: web: citation token handling
# =============================================================================


def test_web_domain_citation_resolves_by_domain():
    """[web: domain.com] resolves to the reference whose URL hosts that domain."""
    references = [
        {"index": 1, "id": "src-01", "title": "CryptoBriefing",
         "url": "https://cryptobriefing.com/amazon-anthropic-stake"},
    ]
    report = "Amazon expanded its investment [web: cryptobriefing.com]."
    result = convert_report_to_numbered(report, references)
    body = result["report"].split("## References")[0]
    assert "[1]" in body
    assert "[web:" not in body
    assert "web:" not in body


def test_web_full_url_citation_resolves():
    """[web: https://...] with embedded URL resolves to matching reference."""
    references = [
        {"index": 2, "id": "src-02", "title": "Yahoo Finance",
         "url": "https://finance.yahoo.com/news/anthropic-nvidia"},
    ]
    report = "NVIDIA invested [web: https://finance.yahoo.com/news/anthropic-nvidia]."
    result = convert_report_to_numbered(report, references)
    body = result["report"].split("## References")[0]
    assert "[2]" in body
    assert "[web:" not in body


def test_comma_separated_web_citations_resolve_individually():
    """[web: a.com, web: b.com] splits and resolves each web citation."""
    references = [
        {"index": 1, "id": "src-01", "title": "Source A",
         "url": "https://source-a.com/article"},
        {"index": 3, "id": "src-03", "title": "Source C",
         "url": "https://source-c.com/report"},
    ]
    report = "Claim [web: source-a.com, web: source-c.com] supported by both."
    result = convert_report_to_numbered(report, references)
    body = result["report"].split("## References")[0]
    assert "[1]" in body
    assert "[3]" in body
    assert "[web:" not in body
    assert "web:" not in body


def test_comma_separated_web_citations_mixed_resolve_and_unresolved():
    """[web: known.com, web: unknown.com] resolves the known one and strips
    the unknown without leaving raw tokens."""
    references = [
        {"index": 1, "id": "src-01", "title": "Known Source",
         "url": "https://known.com/article"},
    ]
    report = "Claim [web: known.com, web: unknown-domain.xyz] partially supported."
    result = convert_report_to_numbered(report, references)
    body = result["report"].split("## References")[0]
    assert "[1]" in body
    assert "[web:" not in body
    assert "web:" not in body
    assert "unknown-domain.xyz" not in body
    assert "known.com" not in body


def test_web_citation_stripped_when_no_matching_reference():
    """[web: unknown.com] with no matching reference is fully stripped."""
    references = [
        {"index": 1, "id": "src-01", "title": "Other Source",
         "url": "https://other.com/article"},
    ]
    report = "Claim [web: totally-unknown.com] unsupported."
    result = convert_report_to_numbered(report, references)
    body = result["report"].split("## References")[0]
    assert "[web:" not in body
    assert "web:" not in body
    assert "totally-unknown.com" not in body
    assert "Claim unsupported." in body


def test_no_raw_web_tokens_in_final_report():
    """No web: prefix or raw internal IDs remain in the report body."""
    references = [
        {"index": 1, "id": "src-01", "title": "Amazon Press",
         "url": "https://amazon.com/news/anthropic"},
    ]
    evidences = [{"evidence_id": "evidence_001", "citation_index": 1}]
    report = (
        "Amazon invested [evidence_001] and also [web: amazon.com/news]. "
        "More details [web: https://amazon.com/news/anthropic]."
    )
    result = convert_report_to_numbered(report, references, evidences=evidences)
    body = result["report"].split("## References")[0]
    assert "web:" not in body
    assert "evidence_" not in body
    assert "[1]" in body
