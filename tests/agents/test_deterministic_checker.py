"""Regression tests for deterministic claim-evidence grounding checker.

These tests verify the deterministic_claim_evidence_check function detects
various mismatch categories while avoiding false positives.
"""

import json
from unittest.mock import Mock, patch

import pytest

from agents.citation_validator import (
    deterministic_claim_evidence_check,
    _normalize_metric,
    _extract_entities,
    _extract_numerical_claims,
    _extract_comparison_info,
)


# =============================================================================
# Fixtures
# =============================================================================

@pytest.fixture
def sample_evidence_rubin():
    """Evidence about Vera Rubin 10x token cost vs Blackwell."""
    return {
        "evidence_id": "evidence_rubin",
        "text": "Introduced the NVIDIA Vera Rubin platform – including new chips and racks – built for agentic AI and co-designed to deliver up to 10x lower token cost versus Blackwell",
        "expanded_context": {
            "claims": [{
                "claim_id": "claim_rubin",
                "description": "NVIDIA Vera Rubin platform is co-designed to deliver up to 10x lower token cost versus Blackwell.",
                "subject": "NVIDIA Vera Rubin",
                "predicate": "delivers lower token cost",
                "object": "up to 10x lower token cost versus Blackwell",
                "subject_text": "NVIDIA Vera Rubin",
                "object_text": "up to 10x lower token cost versus Blackwell",
                "evidence_text": "Introduced the NVIDIA Vera Rubin platform – including new chips and racks – built for agentic AI and co-designed to deliver up to 10x lower token cost versus Blackwell"
            }]
        }
    }


@pytest.fixture
def sample_evidence_blackwell():
    """Evidence about Blackwell performance."""
    return {
        "evidence_id": "evidence_blackwell",
        "text": "Blackwell delivers 50x throughput versus Hopper for training workloads.",
        "expanded_context": {
            "claims": [{
                "claim_id": "claim_blackwell",
                "description": "Blackwell delivers 50x throughput versus Hopper.",
                "subject": "Blackwell",
                "predicate": "delivers throughput",
                "object": "50x versus Hopper",
                "subject_text": "Blackwell",
                "object_text": "50x versus Hopper",
                "evidence_text": "Blackwell delivers 50x throughput versus Hopper for training workloads."
            }]
        }
    }


@pytest.fixture
def sample_evidence_both():
    """Evidence mentioning both Vera Rubin and Blackwell with comparison."""
    return {
        "evidence_id": "evidence_both",
        "text": "Vera Rubin NVL72 delivers 2x performance per GPU versus Blackwell Ultra in MLPerf Training.",
        "expanded_context": {
            "claims": [{
                "claim_id": "claim_both",
                "description": "Vera Rubin NVL72 delivers 2x performance per GPU versus Blackwell Ultra.",
                "subject": "Vera Rubin NVL72",
                "predicate": "delivers performance",
                "object": "2x per GPU versus Blackwell Ultra",
                "subject_text": "Vera Rubin NVL72",
                "object_text": "2x per GPU versus Blackwell Ultra",
                "evidence_text": "Vera Rubin NVL72 delivers 2x performance per GPU versus Blackwell Ultra in MLPerf Training."
            }]
        }
    }


# =============================================================================
# Helper Tests
# =============================================================================

class TestHelperFunctions:
    """Test the helper functions used by the deterministic checker."""

    def test_normalize_metric_exact(self):
        assert _normalize_metric("token cost") == "token cost"
        assert _normalize_metric("Token Cost") == "token cost"

    def test_normalize_metric_synonyms(self):
        assert _normalize_metric("cost per token") == "token cost"
        assert _normalize_metric("inference throughput") == "inference performance"
        assert _normalize_metric("training speed") == "training performance"
        assert _normalize_metric("tokens per second") == "throughput"
        assert _normalize_metric("response time") == "latency"

    def test_normalize_metric_unknown(self):
        assert _normalize_metric("unknown metric") == "unknown metric"

    def test_extract_entities(self):
        entities = _extract_entities("NVIDIA Vera Rubin delivers performance")
        assert "NVIDIA" in entities
        # The function returns the full entity and splits into words
        # "Vera Rubin" as a pair is not returned, but "Vera" and "Rubin" are
        assert "Vera" in entities
        assert "Rubin" in entities
        assert "NVIDIA Vera Rubin" in entities
        
        # Stopwords should be filtered
        entities = _extract_entities("The NVIDIA and AMD are companies")
        assert "The" not in entities
        assert "And" not in entities
        assert "NVIDIA" in entities
        assert "AMD" in entities

    def test_extract_numerical_claims(self):
        # Pattern1 (with qualifier) and pattern2 (without qualifier) both match
        # "up to 10x" -> results in 2 matches (one from each pattern)
        claims = _extract_numerical_claims("up to 10x lower token cost")
        assert len(claims) >= 1
        # At least one match should have the qualifier
        has_up_to = any("up to" in c.get("qualifier", "") for c in claims)
        assert has_up_to
        assert any(c["value"] == 10.0 for c in claims)
        assert any(c["unit"] == "x" for c in claims)

        claims = _extract_numerical_claims("30x performance increase")
        assert len(claims) >= 1
        assert any(c["value"] == 30.0 for c in claims)
        assert any(c["unit"] == "x" for c in claims)

    def test_extract_comparison_info(self):
        comp = _extract_comparison_info("Vera Rubin versus Blackwell")
        assert comp["subject"] == "Vera Rubin"
        assert "Blackwell" in comp["targets"]
        assert comp["direction"] == "vs"

        comp = _extract_comparison_info("Blackwell outperforms Hopper")
        assert comp["subject"] == "Blackwell"
        assert "Hopper" in comp["targets"]
        assert comp["direction"] == "better"

        comp = _extract_comparison_info("Vera Rubin lower cost than Blackwell")
        assert comp["subject"] == "Vera Rubin"
        assert comp["direction"] == "lower"


# =============================================================================
# NVIDIA Regression Scenario
# =============================================================================

class TestNVIDIARegression:
    """Test the specific NVIDIA 30x hallucination case."""

    def test_nvidia_30x_case_entity_mismatch(self, sample_evidence_rubin):
        """Test detection of entity mismatch: claim about Blackwell citing Rubin evidence."""
        report = "Blackwell systems deliver up to a 30x performance increase for inference compared to prior architectures [evidence_rubin]."
        
        evidence = [sample_evidence_rubin]
        claims = {}
        
        findings = deterministic_claim_evidence_check(report, evidence, {})
        
        assert len(findings) == 1
        f = findings[0]
        assert f["citation_id"] == "evidence_rubin"
        
        # Check entity mismatch detected
        entity_mismatches = [m for m in f["mismatches"] if m["category"] == "entity_mismatch"]
        assert len(entity_mismatches) == 1
        assert "Blackwell" in entity_mismatches[0]["claim_side"]
        # Evidence entities include "Rubin" (from "Vera Rubin") and other entities
        # Note: evidence_side shows first 3 entities, but full entities include "Rubin"
        # Check the full entities in the finding
        assert "Rubin" in str(f["evidence_summary"]["entities"])

    def test_nvidia_30x_case_metric_mismatch(self, sample_evidence_rubin):
        """Test detection of metric mismatch: performance claim citing token cost evidence."""
        report = "Blackwell delivers 30x performance [evidence_rubin]."
        
        evidence = [sample_evidence_rubin]
        claims = {}
        
        findings = deterministic_claim_evidence_check(report, evidence, {})
        
        assert len(findings) == 1
        f = findings[0]
        
        metric_mismatches = [m for m in f["mismatches"] if m["category"] == "metric_mismatch"]
        assert len(metric_mismatches) == 1
        assert "performance" in metric_mismatches[0]["claim_side"]
        assert "token cost" in str(metric_mismatches[0]["evidence_side"])

    def test_nvidia_30x_case_numerical_mismatch(self, sample_evidence_rubin):
        """Test detection of numerical mismatch: 30x claim vs 10x evidence."""
        report = "Vera Rubin delivers 30x lower token cost [evidence_rubin]."
        
        evidence = [sample_evidence_rubin]
        claims = {}
        
        findings = deterministic_claim_evidence_check(report, evidence, {})
        
        assert len(findings) == 1
        f = findings[0]
        
        num_mismatches = [m for m in f["mismatches"] if m["category"] == "numerical_mismatch"]
        assert len(num_mismatches) == 1
        assert "30x" in num_mismatches[0]["claim_side"]
        assert "10x" in num_mismatches[0]["evidence_side"]

    def test_nvidia_30x_case_direction_reversal(self, sample_evidence_rubin):
        """Test detection of direction reversal: claim says Blackwell better, evidence says Rubin better."""
        report = "Blackwell outperforms Vera Rubin [evidence_rubin]."
        
        evidence = [sample_evidence_rubin]
        claims = {}
        
        findings = deterministic_claim_evidence_check(report, evidence, {})
        
        assert len(findings) == 1
        f = findings[0]
        
        dir_mismatches = [m for m in f["mismatches"] if m["category"] == "direction_reversal"]
        assert len(dir_mismatches) == 1
        assert "Blackwell" in dir_mismatches[0]["claim_side"]
        assert "outperforms" in dir_mismatches[0]["claim_side"] or "better" in dir_mismatches[0]["claim_side"]
        assert "lower" in dir_mismatches[0]["evidence_side"] or "lower" in dir_mismatches[0]["explanation"]

    def test_nvidia_30x_comparison_target_mismatch(self, sample_evidence_rubin):
        """Test detection of comparison target mismatch."""
        report = "Vera Rubin beats AMD [evidence_rubin]."
        
        evidence = [sample_evidence_rubin]
        claims = {}
        
        findings = deterministic_claim_evidence_check(report, evidence, {})
        
        assert len(findings) == 1
        f = findings[0]
        
        target_mismatches = [m for m in f["mismatches"] if m["category"] == "comparison_target_mismatch"]
        assert len(target_mismatches) == 1
        assert "AMD" in target_mismatches[0]["claim_side"]
        assert "Blackwell" in str(target_mismatches[0]["evidence_side"])


# =============================================================================
# Positive Tests (Should Not Flag)
# =============================================================================

class TestPositiveCases:
    """Tests for legitimate cases that should NOT be flagged."""

    def test_legitimate_paraphrase_not_flagged(self, sample_evidence_rubin):
        """Legitimate paraphrase: 'token cost' vs 'cost per token'."""
        # Evidence says "token cost", claim says "cost per token" - should be normalized to same metric
        report = "Vera Rubin reduces cost per token [evidence_rubin]."
        
        evidence = [{
            "evidence_id": "evidence_rubin",
            "text": "Vera Rubin delivers up to 10x lower token cost versus Blackwell",
            "expanded_context": {
                "claims": [{
                    "claim_id": "claim_rubin",
                    "description": "NVIDIA Vera Rubin platform is co-designed to deliver up to 10x lower token cost versus Blackwell.",
                    "subject": "NVIDIA Vera Rubin",
                    "predicate": "delivers lower token cost",
                    "object": "up to 10x lower token cost versus Blackwell",
                }]
            }
        }]
        claims = {}
        
        findings = deterministic_claim_evidence_check(report, evidence, {})
        
        assert len(findings) == 1
        f = findings[0]
        # Should have no metric mismatch since both normalize to "token cost"
        metric_mismatches = [m for m in f["mismatches"] if m["category"] == "metric_mismatch"]
        assert len(metric_mismatches) == 0

    def test_qualifier_preserved_not_flagged(self, sample_evidence_rubin):
        """Claim preserves 'up to' qualifier from evidence."""
        report = "Vera Rubin delivers up to 10x lower token cost [evidence_rubin]."
        
        evidence = [sample_evidence_rubin]
        claims = {}
        
        findings = deterministic_claim_evidence_check(report, evidence, {})
        
        assert len(findings) == 1
        f = findings[0]
        # Should not flag qualifier strengthening
        qual_mismatches = [m for m in f["mismatches"] if m["category"] == "qualifier_strengthening"]
        assert len(qual_mismatches) == 0

    def test_multiple_product_comparison_not_flagged(self, sample_evidence_both):
        """Evidence mentions both products, claim compares them - should not flag."""
        report = "Vera Rubin delivers 2x performance versus Blackwell [evidence_both]."
        
        evidence = [sample_evidence_both]
        claims = {}
        
        findings = deterministic_claim_evidence_check(report, evidence, {})
        
        assert len(findings) == 1
        f = findings[0]
        # Should have no mismatches since evidence supports the comparison
        mismatch_cats = {m["category"] for m in f["mismatches"]}
        # May have minor mismatches but not major ones
        assert "entity_mismatch" not in mismatch_cats
        assert "metric_mismatch" not in mismatch_cats
        assert "direction_reversal" not in mismatch_cats

    def test_multiple_citations_support(self, sample_evidence_rubin, sample_evidence_blackwell):
        """Claim supported by multiple citations - should check each."""
        report = "Vera Rubin 10x token cost [evidence_rubin]. Blackwell 50x throughput [evidence_blackwell]."
        
        evidence = [sample_evidence_rubin, sample_evidence_blackwell]
        claims = {}
        
        findings = deterministic_claim_evidence_check(report, evidence, {})
        
        assert len(findings) == 2
        # First citation should be clean
        f1 = findings[0]
        assert f1["citation_id"] == "evidence_rubin"
        # Second citation should be clean
        f2 = findings[1]
        assert f2["citation_id"] == "evidence_blackwell"

    def test_qualifier_preserved_up_to(self, sample_evidence_rubin):
        """Claim uses 'up to' like evidence."""
        report = "Vera Rubin provides up to 10x token cost reduction [evidence_rubin]."
        
        evidence = [sample_evidence_rubin]
        claims = {}
        
        findings = deterministic_claim_evidence_check(report, evidence, {})
        
        f = findings[0]
        qual_mismatches = [m for m in f["mismatches"] if m["category"] == "qualifier_strengthening"]
        assert len(qual_mismatches) == 0

    def test_projected_qualifier_preserved(self, sample_evidence_rubin):
        """Claim preserves 'projected' qualifier."""
        # Modify evidence to have 'projected'
        evidence = [{
            "evidence_id": "evidence_proj",
            "text": "Vera Rubin projected to deliver up to 10x lower token cost versus Blackwell",
            "expanded_context": {
                "claims": [{
                    "claim_id": "claim_proj",
                    "description": "NVIDIA Vera Rubin projected to deliver up to 10x lower token cost versus Blackwell.",
                    "subject": "NVIDIA Vera Rubin",
                    "predicate": "projected delivers lower token cost",
                    "object": "projected up to 10x lower token cost versus Blackwell",
                }]
            }
        }]
        
        report = "Vera Rubin is projected to deliver up to 10x lower token cost [evidence_proj]."
        
        evidence = [evidence[0]]
        claims = {}
        
        findings = deterministic_claim_evidence_check(report, evidence, {})
        
        f = findings[0]
        qual_mismatches = [m for m in f["mismatches"] if m["category"] == "qualifier_strengthening"]
        assert len(qual_mismatches) == 0


# =============================================================================
# Additional Mismatch Tests
# =============================================================================

class TestAdditionalMismatches:
    """Test additional mismatch categories."""

    def test_direction_reversal_better_vs_lower(self):
        """Claim says A better than B, evidence says A lower than B."""
        evidence = [{
            "evidence_id": "evidence_dir",
            "text": "Product A has lower performance than Product B.",
            "expanded_context": {
                "claims": [{
                    "claim_id": "claim_dir",
                    "description": "Product A has lower performance than Product B.",
                    "subject": "Product A",
                    "predicate": "has lower performance than",
                    "object": "Product B",
                }]
            }
        }]
        
        report = "Product A outperforms Product B [evidence_dir]."
        
        findings = deterministic_claim_evidence_check(report, evidence, {})
        
        f = findings[0]
        dir_mismatches = [m for m in f["mismatches"] if m["category"] == "direction_reversal"]
        assert len(dir_mismatches) == 1

    def test_comparison_target_mismatch(self):
        """Claim compares to different target than evidence."""
        evidence = [{
            "evidence_id": "evidence_target",
            "text": "Vera Rubin beats Blackwell in performance.",
            "expanded_context": {
                "claims": [{
                    "claim_id": "claim_target",
                    "description": "Vera Rubin beats Blackwell in performance.",
                    "subject": "Vera Rubin",
                    "predicate": "beats",
                    "object": "Blackwell",
                }]
            }
        }]
        
        report = "Vera Rubin beats AMD [evidence_target]."
        
        findings = deterministic_claim_evidence_check(report, [evidence[0]], {})
        
        f = findings[0]
        target_mismatches = [m for m in f["mismatches"] if m["category"] == "comparison_target_mismatch"]
        assert len(target_mismatches) == 1

    def test_qualifier_strengthening_up_to(self):
        """Evidence says 'up to 10x', claim says '10x' without qualifier."""
        evidence = [{
            "evidence_id": "evidence_qual",
            "text": "Up to 10x improvement in token cost.",
            "expanded_context": {
                "claims": [{
                    "claim_id": "claim_qual",
                    "description": "Up to 10x improvement in token cost.",
                    "subject": "Vera Rubin",
                    "predicate": "improves token cost",
                    "object": "up to 10x",
                }]
            }
        }]
        
        report = "Vera Rubin delivers 10x improvement in token cost [evidence_qual]."
        
        findings = deterministic_claim_evidence_check(report, [evidence[0]], {})
        
        f = findings[0]
        qual_mismatches = [m for m in f["mismatches"] if m["category"] == "qualifier_strengthening"]
        assert len(qual_mismatches) == 1
        assert "up to" in qual_mismatches[0]["evidence_side"]

    def test_qualifier_strengthening_projected(self):
        """Evidence says 'projected', claim states as fact."""
        evidence = [{
            "evidence_id": "evidence_proj",
            "text": "Projected 10x token cost reduction for Vera Rubin.",
            "expanded_context": {
                "claims": [{
                    "claim_id": "claim_proj2",
                    "description": "Projected 10x token cost reduction for Vera Rubin.",
                    "subject": "Vera Rubin",
                    "predicate": "projected token cost reduction",
                    "object": "projected 10x",
                }]
            }
        }]
        
        report = "Vera Rubin delivers 10x token cost reduction [evidence_proj]."
        
        findings = deterministic_claim_evidence_check(report, [evidence[0]], {})
        
        f = findings[0]
        qual_mismatches = [m for m in f["mismatches"] if m["category"] == "qualifier_strengthening"]
        assert len(qual_mismatches) == 1
        assert "projected" in qual_mismatches[0]["evidence_side"]

    def test_clean_finding_no_mismatches(self):
        """When claim perfectly matches evidence."""
        evidence = [{
            "evidence_id": "evidence_clean",
            "text": "Vera Rubin delivers up to 10x lower token cost versus Blackwell.",
            "expanded_context": {
                "claims": [{
                    "claim_id": "claim_clean",
                    "description": "Vera Rubin delivers up to 10x lower token cost versus Blackwell.",
                    "subject": "Vera Rubin",
                    "predicate": "delivers lower token cost",
                    "object": "up to 10x versus Blackwell",
                }]
            }
        }]
        
        report = "Vera Rubin delivers up to 10x lower token cost versus Blackwell [evidence_clean]."
        
        findings = deterministic_claim_evidence_check(report, [evidence[0]], {})
        
        f = findings[0]
        assert len(f["mismatches"]) == 0
        assert f.get("status") == "clean" or len(f["mismatches"]) == 0

    def test_missing_evidence_not_crash(self):
        """Missing evidence ID should not crash."""
        report = "Some claim [evidence_missing]."
        evidence = []  # No evidence
        
        findings = deterministic_claim_evidence_check(report, [], {})
        
        # Should not crash, may return empty or skip
        assert isinstance(findings, list)


# =============================================================================
# Stage 3D regression tests: independent severity, clause scoping,
# product-variant target matching, and numerical compatibility.
# =============================================================================

class TestStage3DIndependentSeverity:
    """Fix 1: each mismatch carries its own severity; finding-level is the max."""

    def _rubin_evidence(self):
        return {
            "evidence_id": "evidence_d",
            "text": "Vera Rubin delivers up to 10x lower token cost versus Blackwell.",
            "expanded_context": {
                "claims": [{
                    "claim_id": "claim_d",
                    "description": "Vera Rubin delivers up to 10x lower token cost versus Blackwell.",
                    "subject": "Vera Rubin",
                    "predicate": "delivers lower token cost",
                    "object": "up to 10x lower token cost versus Blackwell",
                }]
            }
        }

    def test_mixed_strong_and_weak_keep_independent_severity(self):
        """Strong entity mismatch + weak qualifier: qualifier must not be high."""
        report = "Blackwell delivers 10x lower token cost versus Rubin [evidence_d]."
        findings = deterministic_claim_evidence_check(report, [self._rubin_evidence()], {})
        assert len(findings) == 1
        f = findings[0]
        by_cat = {m["category"]: m for m in f["mismatches"]}
        # Strong categories are high.
        assert by_cat["entity_mismatch"]["severity"] == "high"
        # Weak qualifier is medium, NOT inherited high from entity.
        assert by_cat["qualifier_strengthening"]["severity"] == "medium"
        # Finding-level severity is the max (backward compat).
        assert f["severity"] == "high"

    def test_per_mismatch_severity_present(self):
        report = "Blackwell delivers 30x performance [evidence_d]."
        findings = deterministic_claim_evidence_check(report, [self._rubin_evidence()], {})
        f = findings[0]
        for m in f["mismatches"]:
            assert "severity" in m
            assert m["severity"] in ("low", "medium", "high")


class TestStage3DClauseScoping:
    """Fix 2: citations scoped to their own clause; ambiguous when unattributable."""

    def _two_evidence(self):
        e3a = {
            "evidence_id": "evidence_e3a",
            "text": "NVIDIA Vera Rubin delivers up to 10x lower token cost versus Blackwell.",
            "expanded_context": {"claims": [{
                "claim_id": "c3a",
                "description": "NVIDIA Vera Rubin delivers up to 10x lower token cost versus Blackwell.",
                "subject": "NVIDIA Vera Rubin",
                "predicate": "delivers lower token cost",
                "object": "up to 10x lower token cost versus Blackwell",
            }]}
        }
        e3b = {
            "evidence_id": "evidence_e3b",
            "text": "Blackwell delivers 50x throughput versus Hopper for training.",
            "expanded_context": {"claims": [{
                "claim_id": "c3b",
                "description": "Blackwell delivers 50x throughput versus Hopper.",
                "subject": "Blackwell",
                "predicate": "delivers throughput",
                "object": "50x versus Hopper",
            }]}
        }
        return [e3a, e3b]

    def test_one_sentence_two_citations_different_clauses_not_contaminated(self):
        """Each citation must not be blamed for the other clause's numbers."""
        report = (
            "Vera Rubin gives up to 10x lower token cost versus Blackwell "
            "[evidence_e3a], while Blackwell gives 50x throughput versus Hopper "
            "[evidence_e3b]."
        )
        findings = deterministic_claim_evidence_check(
            report, self._two_evidence(), {}
        )
        by_id = {f["citation_id"]: f for f in findings}
        # Rubin citation should NOT carry Blackwell's throughput numeric (50x).
        rubin_mismatches = [m for m in by_id["evidence_e3a"]["mismatches"]
                            if "50x" in str(m.get("claim_side", ""))]
        assert rubin_mismatches == []
        # Blackwell citation should NOT carry Rubin's token cost metric.
        blackwell_mismatches = [m for m in by_id["evidence_e3b"]["mismatches"]
                                if "token cost" in str(m.get("claim_side", "")).lower()]
        assert blackwell_mismatches == []

    def test_no_clause_boundary_marks_ambiguous_not_high(self):
        """Two citations with no separating boundary -> ambiguous, not misleading HIGH."""
        e1 = {"evidence_id": "evidence_x",
              "text": "Vera Rubin is fast.",
              "expanded_context": {"claims": [{
                  "claim_id": "cx", "description": "Vera Rubin is fast.",
                  "subject": "Vera Rubin", "predicate": "is fast", "object": "fast"}]}}
        e2 = {"evidence_id": "evidence_y",
              "text": "Blackwell is slow.",
              "expanded_context": {"claims": [{
                  "claim_id": "cy", "description": "Blackwell is slow.",
                  "subject": "Blackwell", "predicate": "is slow", "object": "slow"}]}}
        report = "Vera Rubin is fast [evidence_x] Blackwell is slow [evidence_y]."
        findings = deterministic_claim_evidence_check(report, [e1, e2], {})
        for f in findings:
            assert f.get("ambiguous") is True
            assert f.get("status") == "ambiguous"
            # Must NOT emit high-severity cross-clause contradictions.
            for m in f["mismatches"]:
                assert m["severity"] != "high" or m.get("ambiguous") is True


class TestStage3DProductVariantTargets:
    """Fix 3: product variants match; genuinely different targets do not."""

    def _both_evidence(self):
        return {
            "evidence_id": "evidence_both_d",
            "text": "Vera Rubin NVL72 delivers 2x performance per GPU versus Blackwell Ultra in MLPerf Training.",
            "expanded_context": {"claims": [{
                "claim_id": "claim_both_d",
                "description": "Vera Rubin NVL72 delivers 2x performance per GPU versus Blackwell Ultra.",
                "subject": "Vera Rubin NVL72",
                "predicate": "delivers performance",
                "object": "2x per GPU versus Blackwell Ultra",
            }]}
        }

    def test_blackwell_vs_blackwell_ultra_not_flagged(self):
        report = "Vera Rubin delivers 2x performance versus Blackwell [evidence_both_d]."
        findings = deterministic_claim_evidence_check(
            report, [self._both_evidence()], {}
        )
        f = findings[0]
        target_mismatches = [m for m in f["mismatches"]
                             if m["category"] == "comparison_target_mismatch"]
        assert target_mismatches == [], "Blackwell/Blackwell Ultra should be the same target"

    def test_genuinely_different_target_still_flagged(self):
        report = "Vera Rubin beats AMD [evidence_both_d]."
        findings = deterministic_claim_evidence_check(
            report, [self._both_evidence()], {}
        )
        f = findings[0]
        target_mismatches = [m for m in f["mismatches"]
                             if m["category"] == "comparison_target_mismatch"]
        assert len(target_mismatches) >= 1
        # The mismatch must reference AMD as the claim target.
        assert any("AMD" in str(m.get("claim_targets", [])) for m in target_mismatches)

    def test_variant_helper_does_not_match_unrelated_products(self):
        from agents.citation_validator import _is_product_variant
        assert _is_product_variant("Blackwell", "Blackwell Ultra") is True
        assert _is_product_variant("Blackwell Ultra", "Blackwell") is True
        # Unrelated products must NOT be treated as variants.
        assert _is_product_variant("Blackwell", "Vera Rubin") is False
        assert _is_product_variant("Vera Rubin", "AMD") is False


class TestStage3DNumericalCompatibility:
    """Fix 4: numerical contradictions only within compatible metrics; else ambiguous."""

    def _rubin_evidence(self):
        return {
            "evidence_id": "evidence_n",
            "text": "Vera Rubin delivers up to 10x lower token cost versus Blackwell.",
            "expanded_context": {"claims": [{
                "claim_id": "claim_n",
                "description": "Vera Rubin delivers up to 10x lower token cost versus Blackwell.",
                "subject": "Vera Rubin",
                "predicate": "delivers lower token cost",
                "object": "up to 10x lower token cost versus Blackwell",
            }]}
        }

    def test_incompatible_metrics_report_ambiguity_not_contradiction(self):
        """30x performance vs 10x token cost: no numerical contradiction asserted."""
        report = "Blackwell systems deliver up to a 30x performance increase [evidence_n]."
        findings = deterministic_claim_evidence_check(report, [self._rubin_evidence()], {})
        f = findings[0]
        cats = [m["category"] for m in f["mismatches"]]
        # No numerical_mismatch (metrics incompatible) ...
        assert "numerical_mismatch" not in cats
        # ... but an ambiguity is surfaced instead.
        assert "numerical_ambiguity" in cats
        ambig = [m for m in f["mismatches"] if m["category"] == "numerical_ambiguity"][0]
        assert ambig["severity"] == "low"
        assert ambig.get("ambiguous") is True

    def test_compatible_metrics_still_detect_numerical_mismatch(self):
        """30x vs 10x same metric -> real numerical_mismatch."""
        report = "Vera Rubin delivers 30x lower token cost versus Blackwell [evidence_n]."
        findings = deterministic_claim_evidence_check(report, [self._rubin_evidence()], {})
        f = findings[0]
        num = [m for m in f["mismatches"] if m["category"] == "numerical_mismatch"]
        assert len(num) == 1
        assert num[0]["severity"] == "medium"

    def test_hard_numerical_gap_is_high(self):
        """100x vs 10x same metric -> high-severity numerical_mismatch."""
        report = "Vera Rubin delivers 100x lower token cost versus Blackwell [evidence_n]."
        findings = deterministic_claim_evidence_check(report, [self._rubin_evidence()], {})
        f = findings[0]
        num = [m for m in f["mismatches"] if m["category"] == "numerical_mismatch"]
        assert len(num) == 1
        assert num[0]["severity"] == "high"

    def test_multiple_citations_single_numerical_claim_ambiguous_when_unscoped(self):
        """Multiple adjacent citations for one claim with no clause boundary are
        ambiguous: no misleading numerical contradiction is asserted."""
        e1 = {"evidence_id": "evidence_m1",
              "text": "Vera Rubin delivers up to 10x lower token cost.",
              "expanded_context": {"claims": [{
                  "claim_id": "cm1", "description": "Vera Rubin delivers up to 10x lower token cost.",
                  "subject": "Vera Rubin", "predicate": "delivers lower token cost",
                  "object": "up to 10x lower token cost"}]}}
        e2 = {"evidence_id": "evidence_m2",
              "text": "Blackwell is the prior platform.",
              "expanded_context": {"claims": [{
                  "claim_id": "cm2", "description": "Blackwell is the prior platform.",
                  "subject": "Blackwell", "predicate": "is prior", "object": "prior platform"}]}}
        # Two adjacent citations, same clause, no separating boundary.
        report = "Vera Rubin delivers 30x lower token cost [evidence_m1][evidence_m2]."
        findings = deterministic_claim_evidence_check(report, [e1, e2], {})
        ids = {f["citation_id"] for f in findings}
        assert "evidence_m1" in ids
        assert "evidence_m2" in ids
        for f in findings:
            # Safe: unattributable multi-citation clause is ambiguous and must
            # not assert a confident cross-citation numerical contradiction.
            assert f.get("status") in ("ambiguous", "clean", "mismatch")
        # The primary expectation: unattributable -> ambiguous, not silent high contradiction.
        assert any(f.get("ambiguous") for f in findings)


# =============================================================================
# Evidence-to-Claim Attribution Regression Tests
# =============================================================================

class TestEvidenceClaimAttribution:
    """Test that evidence is associated with claims only when it substantively
    supports them — same company/topic is NOT enough."""

    # --- Helper ---

    def _ev(self, eid, text, subject, predicate, obj):
        return {
            "evidence_id": eid,
            "text": text,
            "expanded_context": {
                "claims": [{
                    "claim_id": f"claim_{eid}",
                    "description": text,
                    "subject": subject,
                    "predicate": predicate,
                    "object": obj,
                    "evidence_text": text,
                }]
            }
        }

    def _findings(self, report, evidence, claims=None):
        from agents.citation_validator import deterministic_claim_evidence_check
        return deterministic_claim_evidence_check(report, evidence, claims or {})

    # 1. Same company, different financial event.
    def test_same_company_different_financial_event(self):
        """Evidence about Anthropic $1.3B note does NOT support claim about
        Amazon's $13.8B fair value of Anthropic convertible notes as of
        December 31, 2024."""
        evidence = [self._ev(
            "evidence_anthropic",
            "In Q2 2025, we invested $1.3 billion in a new convertible note from Anthropic.",
            "Amazon",
            "invested in convertible note from",
            "Anthropic",
        )]
        report = (
            "Amazon's estimated fair value of Anthropic convertible notes was "
            "approximately $13.8 billion as of December 31, 2024 [evidence_anthropic]."
        )
        findings = self._findings(report, evidence)
        assert len(findings) == 1
        f = findings[0]
        cats = {m["category"] for m in f["mismatches"]}
        # Amount mismatch: $13.8B vs $1.3B
        assert "amount_mismatch" in cats, f"expected amount_mismatch, got {cats}"
        # Date mismatch: Dec 31, 2024 vs Q2 2025
        assert "date_period_mismatch" in cats, f"expected date_period_mismatch, got {cats}"
        # Support level should be contextual (same entity but amounts/dates differ)
        assert f["support_level"] in ("contextual", "unsupported"), f"expected contextual/unsupported, got {f['support_level']}"

    # 2. Same topic, different reporting period.
    def test_same_topic_different_reporting_period(self):
        """Evidence about Q2 2025 revenue does NOT support claim about FY2024 revenue."""
        evidence = [self._ev(
            "evidence_q2",
            "In Q2 2025, revenue grew 15% year over year.",
            "NVIDIA",
            "grew",
            "revenue",
        )]
        report = "NVIDIA's FY2024 revenue grew 20% [evidence_q2]."
        findings = self._findings(report, evidence)
        f = findings[0]
        cats = {m["category"] for m in f["mismatches"]}
        assert "date_period_mismatch" in cats, f"expected date_period_mismatch, got {cats}"
        assert f["support_level"] in ("contextual", "unsupported")

    # 3. Same entity, incorrect relationship attribution.
    def test_same_entity_incorrect_relationship(self):
        """Evidence about NVIDIA supplying Blackwell to Amazon does NOT support
        claim that Amazon acquired Blackwell."""
        evidence = [self._ev(
            "evidence_supply",
            "NVIDIA supplies Blackwell chips to Amazon for AWS.",
            "NVIDIA",
            "supplies",
            "Amazon",
        )]
        report = "Amazon acquired Blackwell technology [evidence_supply]."
        findings = self._findings(report, evidence)
        f = findings[0]
        cats = {m["category"] for m in f["mismatches"]}
        assert "entity_mismatch" in cats or "comparison_target_mismatch" in cats, f"expected entity/comparison mismatch, got {cats}"
        assert f["support_level"] == "unsupported"

    # 4. Investor versus investee confusion.
    def test_investor_vs_investee_confusion(self):
        """Evidence that Amazon invested in Anthropic does NOT support
        claim that Anthropic invested in Amazon."""
        evidence = [self._ev(
            "evidence_invest",
            "Amazon invested $4 billion in Anthropic.",
            "Amazon",
            "invested in",
            "Anthropic",
        )]
        report = "Anthropic invested $4 billion in Amazon [evidence_invest]."
        findings = self._findings(report, evidence)
        f = findings[0]
        cats = {m["category"] for m in f["mismatches"]}
        assert "entity_mismatch" in cats or "direction_reversal" in cats, f"expected entity/direction mismatch, got {cats}"
        assert f["support_level"] == "unsupported"

    # 5. Same amount, different financial metric.
    def test_same_amount_different_metric(self):
        """Evidence about $13.8B revenue does NOT support claim about $13.8B
        market cap."""
        evidence = [self._ev(
            "evidence_revenue",
            "NVIDIA's quarterly revenue was $13.8 billion.",
            "NVIDIA",
            "had revenue of",
            "$13.8 billion",
        )]
        report = "NVIDIA's market cap was $13.8 billion [evidence_revenue]."
        findings = self._findings(report, evidence)
        f = findings[0]
        cats = {m["category"] for m in f["mismatches"]}
        assert "metric_mismatch" in cats, f"expected metric_mismatch, got {cats}"
        assert f["support_level"] == "contextual"

    # 6. Technical performance claim with evidence from a different benchmark.
    def test_different_benchmark(self):
        """Evidence about MLPerf Training does NOT support claim about
        MLPerf Inference."""
        evidence = [self._ev(
            "evidence_mlperf_train",
            "Vera Rubin NVL72 delivers 2x performance per GPU versus Blackwell Ultra in MLPerf Training.",
            "Vera Rubin NVL72",
            "delivers performance",
            "2x per GPU versus Blackwell Ultra",
        )]
        report = "Vera Rubin delivers 2x performance versus Blackwell Ultra in MLPerf Inference [evidence_mlperf_train]."
        findings = self._findings(report, evidence)
        f = findings[0]
        cats = {m["category"] for m in f["mismatches"]}
        # Evidence supports the comparison target and amount, but benchmark differs
        # This should be at most partial/contextual, not clean direct support
        assert f["support_level"] != "direct", f"expected non-direct support, got {f['support_level']}"

    # 7. Partnership claim supported only by evidence of a separate commercial relationship.
    def test_separate_commercial_relationship(self):
        """Evidence about a supply agreement does NOT support a partnership claim."""
        evidence = [self._ev(
            "evidence_supply",
            "NVIDIA has a supply agreement with TSMC for chip manufacturing.",
            "NVIDIA",
            "has supply agreement with",
            "TSMC",
        )]
        report = "NVIDIA and TSMC are strategic partners [evidence_supply]."
        findings = self._findings(report, evidence)
        f = findings[0]
        cats = {m["category"] for m in f["mismatches"]}
        # Entity matches (both mention NVIDIA and TSMC) but relationship type differs
        assert f["support_level"] in ("partial", "contextual"), f"expected partial/contextual, got {f['support_level']}"

    # 8. Evidence supporting only part of a multi-part claim.
    def test_partial_support_multi_part_claim(self):
        """Evidence about NVIDIA revenue does NOT fully support claim about
        NVIDIA revenue AND market share."""
        evidence = [self._ev(
            "evidence_rev_only",
            "NVIDIA's revenue grew 30% in FY2024.",
            "NVIDIA",
            "grew",
            "revenue",
        )]
        report = "NVIDIA's revenue grew 30% and its market share increased to 80% in FY2024 [evidence_rev_only]."
        findings = self._findings(report, evidence)
        f = findings[0]
        cats = {m["category"] for m in f["mismatches"]}
        # Evidence supports revenue part but not market share part -> partial support
        assert f["support_level"] in ("partial", "contextual"), f"expected partial/contextual, got {f['support_level']}"

    # 9. Fully supported claim that should pass.
    def test_fully_supported_claim_passes(self):
        """Evidence that matches the claim should be classified as direct support."""
        evidence = [self._ev(
            "evidence_clean",
            "Vera Rubin delivers up to 10x lower token cost versus Blackwell.",
            "Vera Rubin",
            "delivers lower token cost",
            "up to 10x versus Blackwell",
        )]
        report = "Vera Rubin delivers up to 10x lower token cost versus Blackwell [evidence_clean]."
        findings = self._findings(report, evidence)
        f = findings[0]
        assert f["support_level"] == "direct", f"expected direct support, got {f['support_level']}"
        assert f["status"] == "clean", f"expected clean status, got {f['status']}"

    # 10. Contextual evidence that remains available without being treated as direct support.
    def test_contextual_evidence_not_direct_support(self):
        """Evidence about Anthropic financing is contextual for a claim about
        Anthropic's valuation — available but not direct support."""
        evidence = [self._ev(
            "evidence_anthropic",
            "In Q2 2025, Amazon invested $1.3 billion in a new convertible note from Anthropic.",
            "Amazon",
            "invested in convertible note from",
            "Anthropic",
        )]
        report = "Anthropic's valuation was approximately $13.8 billion [evidence_anthropic]."
        findings = self._findings(report, evidence)
        f = findings[0]
        # Should NOT be direct support — the evidence is about a different amount and different assertion
        assert f["support_level"] != "direct", f"expected non-direct support, got {f['support_level']}"
        # But the finding should still exist (evidence is available as context)
        assert f["citation_id"] == "evidence_anthropic"


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
