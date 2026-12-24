import json
import os

import pytest

from agents.research_orchestrator import (
    _build_evidence_lookup,
    _deterministic_contradiction_safeguard,
    _supported_key_findings,
)

FIXTURE_PATH = "/tmp/research_response.json"


def _load_vera_rubin_fixture():
    if not os.path.exists(FIXTURE_PATH):
        pytest.skip(f"Fixture {FIXTURE_PATH} not available")
    with open(FIXTURE_PATH) as f:
        return json.load(f)


def _make_evidence(eid, text, source_title=None, source_url=None):
    return {
        "evidence_id": eid,
        "text": text,
        "source_title": source_title,
        "source_url": source_url,
        "rerank_score": 10.0,
        "score": 0.9,
    }


def _make_finding(claim_id, detail, evidence_ids, source_title=None, source_url=None):
    return {
        "claim_id": claim_id,
        "id": claim_id,
        "detail": detail,
        "evidence_ids": evidence_ids,
        "citation_indices": [],
        "source_title": source_title,
        "source_url": source_url,
        "rerank_score": 10.0,
    }


# ---------------------------------------------------------------------------
# Test 1: Report claims no performance metrics, but supported key finding has 2x claim
# ---------------------------------------------------------------------------
def test_safeguard_appends_verified_findings_when_performance_absent_claimed():
    report = (
        "# Research Report\n\n"
        "## Dimension 1: Performance\n\n"
        "### Vera Rubin NVL72\n"
        "The supplied knowledge graph evidence contains no direct performance "
        "metrics or benchmark scores specific to the Vera Rubin NVL72. "
        "Evidence is insufficient to evaluate the performance profile."
    )
    evidence = {
        "evidence_217dcf2ce407eb82": _make_evidence(
            "evidence_217dcf2ce407eb82",
            "Vera Rubin NVL72 delivered up to 2x the performance per GPU of "
            "Blackwell Ultra in its MLPerf Training debut.",
            source_title="NVIDIA Investor Presentation",
            source_url="https://investor.nvidia.com/",
        )
    }
    findings = [
        _make_finding(
            "claim_8b800d53b575ad66",
            "Vera Rubin NVL72 delivered up to 2x the performance per GPU of "
            "Blackwell Ultra.",
            ["evidence_217dcf2ce407eb82"],
        )
    ]

    corrected = _deterministic_contradiction_safeguard(report, findings, evidence)

    assert "Verified Findings" in corrected
    assert "2x" in corrected
    assert "[evidence_217dcf2ce407eb82]" in corrected
    assert "NVIDIA Investor Presentation" in corrected
    # Original narrative preserved
    assert "no direct performance" in corrected


# ---------------------------------------------------------------------------
# Test 2: Report claims no revenue evidence, but supported key finding has $20B claim
# ---------------------------------------------------------------------------
def test_safeguard_appends_verified_findings_when_revenue_absent_claimed():
    report = (
        "# Research Report\n\n"
        "## Dimension 2: Revenue Momentum\n\n"
        "### Vera Rubin NVL72\n"
        "The provided knowledge graph evidence does not document financial "
        "metrics, sales forecasts, or revenue momentum data for the Vera "
        "Rubin NVL72."
    )
    evidence = {
        "evidence_1ba1c94341e93e2a": _make_evidence(
            "evidence_1ba1c94341e93e2a",
            "Vera Rubin added nearly $20B in revenue q/q.",
            source_title="NVIDIA Quarterly Presentation",
            source_url="https://investor.nvidia.com/financials",
        )
    }
    findings = [
        _make_finding(
            "claim_c789468e48b3343e",
            "Vera Rubin added nearly $20B in revenue q/q.",
            ["evidence_1ba1c94341e93e2a"],
        )
    ]

    corrected = _deterministic_contradiction_safeguard(report, findings, evidence)

    assert "Verified Findings" in corrected
    assert "$20B" in corrected
    assert "[evidence_1ba1c94341e93e2a]" in corrected


# ---------------------------------------------------------------------------
# Test 3: Key finding with nonexistent evidence ID must not be injected
# ---------------------------------------------------------------------------
def test_safeguard_skips_finding_with_unresolvable_evidence_id():
    report = (
        "# Research Report\n\n"
        "No performance metrics available for this entity."
    )
    evidence = {}  # empty — no evidence records
    findings = [
        _make_finding(
            "claim_nonexistent",
            "Some unsupported claim with made-up numbers.",
            ["evidence_does_not_exist"],
        )
    ]

    corrected = _deterministic_contradiction_safeguard(report, findings, evidence)

    # Finding must not be injected since evidence ID doesn't resolve
    assert "Verified Findings" not in corrected
    assert "claim_nonexistent" not in corrected
    assert "evidence_does_not_exist" not in corrected
    assert corrected == report


# ---------------------------------------------------------------------------
# Test 4: Report with no contradictions remains unchanged
# ---------------------------------------------------------------------------
def test_safeguard_unchanged_when_no_absence_phrases():
    report = (
        "# Research Report\n\n"
        "## Performance\n\n"
        "Vera Rubin NVL72 delivered up to 2x performance [evidence_abc]. "
        "Revenue momentum is strong with $20B q/q growth [evidence_def]."
    )
    evidence = {
        "evidence_abc": _make_evidence("evidence_abc", "2x performance text"),
        "evidence_def": _make_evidence("evidence_def", "$20B revenue text"),
    }
    findings = [
        _make_finding("claim_1", "2x performance", ["evidence_abc"]),
        _make_finding("claim_2", "$20B revenue", ["evidence_def"]),
    ]

    corrected = _deterministic_contradiction_safeguard(report, findings, evidence)

    assert corrected == report
    assert "Verified Findings" not in corrected


# ---------------------------------------------------------------------------
# Test 5: Existing citations and evidence IDs remain resolvable
# ---------------------------------------------------------------------------
def test_safeguard_preserves_citation_resolvability():
    report = (
        "# Research Report\n\n"
        "No direct performance metrics available [evidence_72484846143b2da2]."
    )
    evidence = {
        "evidence_72484846143b2da2": _make_evidence(
            "evidence_72484846143b2da2",
            "Blackwell systems deliver up to 30x performance.",
            source_title="Blackwell Technical Doc",
            source_url="https://example.com/blackwell",
        ),
        "evidence_217dcf2ce407eb82": _make_evidence(
            "evidence_217dcf2ce407eb82",
            "Vera Rubin NVL72 delivered up to 2x performance.",
            source_title="Rubin NVL72 Doc",
            source_url="https://example.com/rubin",
        ),
    }
    findings = [
        _make_finding(
            "claim_rubin_2x",
            "Vera Rubin NVL72 delivered up to 2x the performance per GPU.",
            ["evidence_217dcf2ce407eb82"],
        )
    ]

    corrected = _deterministic_contradiction_safeguard(report, findings, evidence)

    # Original citation still present and resolvable
    assert "[evidence_72484846143b2da2]" in corrected
    # New citation present and resolvable
    assert "[evidence_217dcf2ce407eb82]" in corrected
    # Evidence lookup contains both IDs
    lookup = _build_evidence_lookup(
        {"completed_tasks": [{"result": {"evidences": list(evidence.values())}}]},
        {"final_results": []},
    )
    assert "evidence_72484846143b2da2" in lookup
    assert "evidence_217dcf2ce407eb82" in lookup


# ---------------------------------------------------------------------------
# Test 6: Safeguard works even when second LLM correction would fail
# (simulated by passing a report that still has absence phrases after
#  the LLM correction attempt — the safeguard runs after correction)
# ---------------------------------------------------------------------------
def test_safeguard_catches_remaining_contradiction_after_llm_correction():
    # Simulates: LLM correction ran but LLM ignored the instruction,
    # report still claims absence.  Safeguard must still append Verified
    # Findings without another LLM call.
    report = (
        "# Research Report\n\n"
        "The evidence base does not document any performance metrics for "
        "Vera Rubin NVL72. Evidence is absent for revenue data as well."
    )
    evidence = {
        "evidence_217dcf2ce407eb82": _make_evidence(
            "evidence_217dcf2ce407eb82",
            "Vera Rubin NVL72 delivered up to 2x performance per GPU.",
        ),
        "evidence_1ba1c94341e93e2a": _make_evidence(
            "evidence_1ba1c94341e93e2a",
            "Vera Rubin added nearly $20B in revenue q/q.",
        ),
    }
    findings = [
        _make_finding("claim_1", "Vera Rubin NVL72 delivered up to 2x performance per GPU.", ["evidence_217dcf2ce407eb82"]),
        _make_finding("claim_2", "Vera Rubin added nearly $20B in revenue q/q.", ["evidence_1ba1c94341e93e2a"]),
    ]

    corrected = _deterministic_contradiction_safeguard(report, findings, evidence)

    assert "Verified Findings" in corrected
    assert "2x" in corrected
    assert "$20B" in corrected
    # No additional LLM call was made — this function is pure


# ---------------------------------------------------------------------------
# Test 7: Safeguard does not invent unsupported comparisons
# ---------------------------------------------------------------------------
def test_safeguard_does_not_invent_comparisons():
    report = (
        "# Research Report\n\n"
        "No direct performance metrics available for Vera Rubin NVL72."
    )
    evidence = {
        "evidence_217dcf2ce407eb82": _make_evidence(
            "evidence_217dcf2ce407eb82",
            "Vera Rubin NVL72 delivered up to 2x performance per GPU.",
        ),
        "evidence_e93c67783acd6b62": _make_evidence(
            "evidence_e93c67783acd6b62",
            "Blackwell Ultra delivers 50x throughput versus Hopper.",
        ),
    }
    findings = [
        _make_finding("claim_1", "Vera Rubin NVL72 delivered up to 2x performance per GPU.", ["evidence_217dcf2ce407eb82"]),
        _make_finding("claim_2", "Blackwell Ultra delivers 50x throughput versus Hopper.", ["evidence_e93c67783acd6b62"]),
    ]

    corrected = _deterministic_contradiction_safeguard(report, findings, evidence)

    assert "Verified Findings" in corrected
    # Findings listed individually — no fabricated side-by-side comparison
    assert "Rubin beats Blackwell" not in corrected
    assert "Blackwell outperforms Rubin" not in corrected
    assert "versus" not in corrected.lower() or "50x throughput versus Hopper" in corrected
    # Each finding cites only its own evidence
    assert "[evidence_217dcf2ce407eb82]" in corrected
    assert "[evidence_e93c67783acd6b62]" in corrected


# ---------------------------------------------------------------------------
# Test 8: Real Vera Rubin fixture (end-to-end)
# ---------------------------------------------------------------------------
def test_safeguard_applied_to_vera_rubin_fixture():
    fixture = _load_vera_rubin_fixture()
    report = fixture.get("final_report", "")
    key_findings = fixture.get("key_findings", [])

    # Build evidence lookup from top-level evidences in the fixture
    evidence = {}
    for ev in fixture.get("evidences", []):
        eid = str(ev.get("evidence_id"))
        if eid:
            evidence[eid] = ev

    assert len(key_findings) == 6
    assert len(evidence) == 4410

    # All key-finding evidence IDs resolve
    kf_eids = set()
    for f in key_findings:
        for eid in f.get("evidence_ids", []):
            kf_eids.add(str(eid))
    assert kf_eids.issubset(set(evidence.keys()))

    corrected = _deterministic_contradiction_safeguard(report, key_findings, evidence)

    assert "Verified Findings" in corrected
    assert "2x" in corrected
    assert "$20B" in corrected
    # All evidence citations in the Verified Findings section resolve
    for f in key_findings:
        for eid in f.get("evidence_ids", []):
            assert f"[{eid}]" in corrected


# ---------------------------------------------------------------------------
# Test: _supported_key_findings filters correctly
# ---------------------------------------------------------------------------
def test_supported_key_findings_filters_unresolvable():
    evidence = {
        "evidence_real": _make_evidence("evidence_real", "real text"),
    }
    findings = [
        _make_finding("claim_real", "real detail", ["evidence_real"]),
        _make_finding("claim_missing", "missing detail", ["evidence_missing"]),
        _make_finding("claim_empty", "empty detail", []),
    ]

    supported = _supported_key_findings(findings, evidence)

    assert len(supported) == 1
    assert supported[0]["claim_id"] == "claim_real"


# ---------------------------------------------------------------------------
# Test: _build_evidence_lookup indexes from both retrieval and follow-up
# ---------------------------------------------------------------------------
def test_build_evidence_lookup_indexes_both_sources():
    retrieval = {
        "completed_tasks": [
            {
                "result": {
                    "evidences": [_make_evidence("evidence_a", "text a")]
                }
            }
        ]
    }
    followup = {
        "final_results": [
            {
                "result": {
                    "evidences": [_make_evidence("evidence_b", "text b")]
                }
            }
        ]
    }

    lookup = _build_evidence_lookup(retrieval, followup)

    assert "evidence_a" in lookup
    assert "evidence_b" in lookup
    assert lookup["evidence_a"]["text"] == "text a"
    assert lookup["evidence_b"]["text"] == "text b"
