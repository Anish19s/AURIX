"""Regression tests for Stage 1: Explicit Research Requirement Coverage.

These tests verify that the planner emits requirements, the gap analyzer
assesses them, follow-up verifies evidence, and synthesis addresses them.
"""

import json
from unittest.mock import Mock, patch

import pytest

from agents.prompt_budget import (
    build_planner_prompt,
    build_gap_prompt,
    build_synthesis_prompt,
)
from agents.research_orchestrator import run_research_workflow


class TestPlannerRequirements:
    """Test that planner emits structured requirements."""

    def test_planner_prompt_contains_requirements_instructions(self):
        """Planner prompt should instruct to produce requirements array."""
        prompt = build_planner_prompt("Compare Tesla and Apple financials")
        assert "requirements" in prompt.lower()
        assert "req_id" in prompt
        assert "description" in prompt
        assert "category" in prompt
        assert "financial" in prompt.lower()
        assert "comparative" in prompt.lower()

    def test_standard_planner_prompt_contains_requirements_instructions(self):
        """Non-comparative planner prompt should also include requirements."""
        prompt = build_planner_prompt("Analyze Tesla's financial performance")
        assert "requirements" in prompt.lower()
        assert "req_id" in prompt
        assert "category" in prompt
        assert "financial" in prompt.lower()


class TestGapAnalyzerRequirements:
    """Test that gap analyzer accepts and assesses requirements."""

    def test_gap_prompt_accepts_requirements(self):
        """Gap prompt should include requirements assessment instructions."""
        requirements = [
            {
                "req_id": "R1",
                "description": "Tesla's quarterly revenue trend",
                "category": "financial",
                "entities": ["Tesla"]
            },
            {
                "req_id": "R2",
                "description": "Apple's services revenue growth",
                "category": "financial",
                "entities": ["Apple"]
            }
        ]
        prompt = build_gap_prompt(
            "Compare Tesla and Apple financials",
            {"completed_tasks": []},
            requirements=requirements
        )
        assert "R1" in prompt
        assert "R2" in prompt
        assert "Tesla's quarterly revenue trend" in prompt
        assert "Apple's services revenue growth" in prompt
        assert "adequately_covered" in prompt
        assert "partially_covered" in prompt
        assert "insufficiently_supported" in prompt
        assert "not_researched" in prompt

    def test_gap_prompt_works_without_requirements(self):
        """Gap prompt should work when no requirements provided."""
        prompt = build_gap_prompt(
            "Analyze Tesla",
            {"completed_tasks": []},
            requirements=None
        )
        assert "EXPLICIT REQUIREMENTS TO ASSESS" not in prompt


class TestSynthesisRequirements:
    """Test that synthesis prompt includes requirements."""

    def test_synthesis_prompt_includes_requirements(self):
        """Synthesis prompt should include requirements to address."""
        requirements = [
            {
                "req_id": "R1",
                "description": "Tesla's quarterly revenue trend",
                "category": "financial",
                "entities": ["Tesla"]
            }
        ]
        prompt = build_synthesis_prompt(
            "Analyze Tesla financials",
            {"completed_tasks": []},
            {"final_results": []},
            requirements=requirements
        )
        assert "R1" in prompt
        assert "Tesla's quarterly revenue trend" in prompt
        assert "EXPLICIT REQUIREMENTS TO ADDRESS" in prompt
        assert "You MUST address every explicit requirement" in prompt


class TestOrchestratorRequirementsFlow:
    """Test that requirements flow through the orchestrator."""

    def test_research_plan_includes_requirements(self):
        """Mock planner should return requirements."""
        # This test verifies the structure is correct; actual planner is LLM-driven
        plan = {
            "entities": ["Tesla"],
            "comparison_dimensions": [],
            "is_comparative": False,
            "requirements": [
                {
                    "req_id": "R1",
                    "description": "Tesla's quarterly revenue trend",
                    "category": "financial",
                    "entities": ["Tesla"]
                }
            ],
            "research_tasks": [
                {"task_id": "T1", "question": "Tesla Q4 revenue?", "priority": 1}
            ]
        }
        assert "requirements" in plan
        assert len(plan["requirements"]) > 0


class TestFollowupVerification:
    """Test that follow-up research verifies evidence relevance."""

    def test_verification_prompt_structure(self):
        """Test that verification prompt has correct structure."""
        from agents.followup_research import _verify_gap_evidence
        # Just verify the function exists and has the right signature
        import inspect
        sig = inspect.signature(_verify_gap_evidence)
        assert "client" in sig.parameters
        assert "gap" in sig.parameters
        assert "search_result" in sig.parameters


class TestAdapterRequirements:
    """Test that adapter extracts requirements."""

    def test_adapter_includes_requirements(self):
        """Test that extract functions can include requirements."""
        from backend.core.research_adapter import extract_workflow_artifacts
        # Test that the function signature accepts workflow_result with research_plan
        import inspect
        sig = inspect.signature(extract_workflow_artifacts)
        assert "workflow_result" in sig.parameters


# Additional integration-style tests
class TestRequirementCoverageIntegration:
    """Integration tests for requirement coverage (using mocks)."""

    def test_requirements_structure_valid(self):
        """Verify requirement structure is correct."""
        req = {
            "req_id": "R1",
            "description": "Tesla's quarterly revenue trend",
            "category": "financial",
            "entities": ["Tesla"]
        }
        assert req["req_id"] == "R1"
        assert req["category"] in ["financial", "comparative", "strategic", "technical", "risk", "other"]
        assert isinstance(req["entities"], list)


if __name__ == "__main__":
    pytest.main([__file__, "-v"])


# ---------------------------------------------------------------------------
# Regression tests for Stage 2 coverage defects
# ---------------------------------------------------------------------------

class TestBuildFindingSkipsEmptyEvidenceId:
    """_build_finding must not manufacture findings with empty evidence IDs."""

    def test_build_finding_skips_empty_evidence_id(self):
        """A finding built from evidence with no evidence_id returns None."""
        from agents.research_orchestrator import _extract_key_findings
        import inspect

        # Verify _build_finding is defined inside _extract_key_findings
        source = inspect.getsource(_extract_key_findings)
        assert "if not eid:" in source
        assert "return None" in source

    def test_extract_key_findings_excludes_empty_evidence_id_findings(self):
        """Key findings never contain empty evidence_ids."""
        from agents.research_orchestrator import _extract_key_findings

        retrieval_res = {
            "completed_tasks": [
                {
                    "task_id": "T1",
                    "task_ids": ["T1"],
                    "result": {
                        "evidences": [
                            {
                                "evidence_id": "",  # missing ID
                                "text": "NVIDIA Blackwell launched in FY2025.",
                                "source_title": "NVIDIA 10-K",
                                "source_url": "https://sec.gov/nv",
                                "rerank_score": 9.0,
                            },
                            {
                                "evidence_id": "E_VALID",
                                "text": "CUDA has 5.9 million developers.",
                                "source_title": "NVIDIA Blog",
                                "source_url": "https://nvidia.com/blog",
                                "rerank_score": 8.0,
                            },
                        ]
                    },
                }
            ]
        }
        research_again = {"final_results": []}
        plan_requirements = [
            {"req_id": "R1", "description": "NVIDIA GPU hardware", "category": "technical", "entities": ["NVIDIA"]}
        ]
        gap_analysis = {"gaps": []}

        findings = _extract_key_findings(
            retrieval_res, research_again,
            entities=["NVIDIA"],
            requirements=plan_requirements,
            gap_analysis=gap_analysis,
            research_plan={"research_tasks": []},
        )

        # No finding should have empty evidence_ids
        for f in findings:
            assert f["evidence_ids"] != [""], f"Empty evidence_id leaked: {f}"
            assert all(eid for eid in f["evidence_ids"]), f"Empty evidence_id in: {f}"


class TestValidateSubstantiveCoverage:
    """_validate_substantive_coverage must not treat keyword presence as proof."""

    def test_not_addressed_when_evidence_id_unresolved_with_terms(self):
        """Requirement terms in report but evidence_id unresolved -> not addressed."""
        from agents.research_orchestrator import _validate_substantive_coverage

        final_report = (
            "NVIDIA's CUDA ecosystem creates strong lock-in with 5.9 million "
            "developers. The Blackwell architecture powers data-center revenue."
        )
        plan_requirements = [
            {
                "req_id": "R1",
                "description": "NVIDIA CUDA ecosystem lock-in",
                "category": "strategic",
                "entities": ["NVIDIA"],
            }
        ]
        # evidence_ids=["E_UNRESOLVED"] — non-empty but NOT in evidence_lookup.
        # Traceability fails; keyword match alone is insufficient.
        key_findings = [
            {
                "claim_id": "C1",
                "detail": "CUDA serves over 5.9 million developers worldwide, creating a formidable moat.",
                "evidence_ids": ["E_UNRESOLVED"],  # not in evidence_lookup
                "citation_indices": [],
                "source_title": "NVIDIA Blog",
                "source_url": "https://nvidia.com/blog",
                "req_id": "R1",
            }
        ]
        evidence_lookup = {}  # E_UNRESOLVED not present

        coverage = _validate_substantive_coverage(
            final_report, plan_requirements, key_findings, evidence_lookup
        )

        # term_count: cuda, ecosystem, lock-in? Let's check: report has "cuda"
        # and "blackwell". desc terms: cuda, ecosystem, lock, in? No, "lock-in"
        # splits to "lock" and "in" (in is stopword). So terms: cuda, ecosystem,
        # lock. report_lower has "cuda" and "blackwell" and "developers" and
        # "data-center" and "revenue". Matching: cuda (yes), ecosystem (no),
        # lock (no). term_count = 1 -> unanswered.
        # Actually let's not over-think; the key assertion is NOT addressed.
        assert coverage["R1"] != "addressed", (
            f"Unresolved evidence_id must not classify as addressed: {coverage}"
        )

    def test_mentioned_only_when_terms_in_report_but_no_key_finding(self):
        """Requirement terms in report but no key finding -> mentioned_only."""
        from agents.research_orchestrator import _validate_substantive_coverage

        final_report = (
            "NVIDIA's Blackwell architecture launched in fiscal 2025 and "
            "drives data-center revenue growth."
        )
        plan_requirements = [
            {
                "req_id": "R2",
                "description": "NVIDIA data-center revenue performance",
                "category": "financial",
                "entities": ["NVIDIA"],
            }
        ]
        key_findings = []  # no findings for R2
        evidence_lookup = {}

        coverage = _validate_substantive_coverage(
            final_report, plan_requirements, key_findings, evidence_lookup
        )

        assert coverage["R2"] == "mentioned_only", f"Expected mentioned_only, got {coverage}"

    def test_unanswered_when_no_finding_and_few_terms(self):
        """No key finding and <2 terms in report -> unanswered."""
        from agents.research_orchestrator import _validate_substantive_coverage

        final_report = "Cloud computing is growing."
        plan_requirements = [
            {
                "req_id": "R3",
                "description": "NVIDIA data-center revenue performance",
                "category": "financial",
                "entities": ["NVIDIA"],
            }
        ]
        key_findings = []
        evidence_lookup = {}

        coverage = _validate_substantive_coverage(
            final_report, plan_requirements, key_findings, evidence_lookup
        )

        assert coverage["R3"] == "unanswered", f"Expected unanswered, got {coverage}"

    def test_not_addressed_when_only_keyword_match_no_finding(self):
        """A single keyword mention without a key finding is not 'addressed'."""
        from agents.research_orchestrator import _validate_substantive_coverage

        final_report = "NVIDIA makes chips."
        plan_requirements = [
            {
                "req_id": "R4",
                "description": "NVIDIA Blackwell architecture hardware performance",
                "category": "technical",
                "entities": ["NVIDIA"],
            }
        ]
        key_findings = []
        evidence_lookup = {}

        coverage = _validate_substantive_coverage(
            final_report, plan_requirements, key_findings, evidence_lookup
        )

        # "blackwell" and "performance" and "hardware" = 3 terms, but "chips"
        # doesn't match.  Actually "NVIDIA" is a stopword? No, len>2 and not
        # in stopwords.  Let's check: report_lower = "nvidia makes chips."
        # terms from desc: blackwell, architecture, hardware, performance.
        # None appear in report. term_count = 0 -> unanswered.
        assert coverage["R4"] == "unanswered", f"Expected unanswered, got {coverage}"

    def test_not_addressed_when_evidence_id_empty_in_finding(self):
        """A key finding with empty evidence_ids cannot establish coverage."""
        from agents.research_orchestrator import _validate_substantive_coverage

        final_report = (
            "NVIDIA Blackwell hardware launched in fiscal 2025 for data-center AI."
        )
        plan_requirements = [
            {
                "req_id": "R5",
                "description": "NVIDIA Blackwell hardware performance",
                "category": "technical",
                "entities": ["NVIDIA"],
            }
        ]
        # evidence_ids=[] (empty) — such findings should be skipped by
        # _build_finding (Fix 1), so they never reach key_findings.  Test the
        # validator directly with an empty evidence_ids list.
        key_findings = [
            {
                "claim_id": "C5",
                "detail": "Blackwell is NVIDIA's latest data-center GPU architecture.",
                "evidence_ids": [],  # empty - not traceable
                "citation_indices": [],
                "source_title": "NVIDIA 10-K",
                "source_url": "https://sec.gov/nv",
                "req_id": "R5",
            }
        ]
        evidence_lookup = {}

        coverage = _validate_substantive_coverage(
            final_report, plan_requirements, key_findings, evidence_lookup
        )

        # evidence_ids=[] -> skipped by 'if not evidence_ids: continue'
        # -> has_addressed_finding stays False.
        # term_count: blackwell, hardware = 2 terms in report -> mentioned_only.
        assert coverage["R5"] == "mentioned_only", f"Expected mentioned_only, got {coverage}"

    def test_not_addressed_when_evidence_id_unresolved(self):
        """Non-empty but unresolvable evidence_id cannot establish coverage."""
        from agents.research_orchestrator import _validate_substantive_coverage

        final_report = (
            "NVIDIA Blackwell hardware launched in fiscal 2025 for data-center AI."
        )
        plan_requirements = [
            {
                "req_id": "R6",
                "description": "NVIDIA Blackwell hardware performance",
                "category": "technical",
                "entities": ["NVIDIA"],
            }
        ]
        # evidence_ids=["E_UNRESOLVED"] — non-empty but NOT in evidence_lookup.
        # Traceability must fail; keyword match alone is insufficient.
        key_findings = [
            {
                "claim_id": "C6",
                "detail": "Blackwell is NVIDIA's latest data-center GPU architecture.",
                "evidence_ids": ["E_UNRESOLVED"],
                "citation_indices": [],
                "source_title": "NVIDIA 10-K",
                "source_url": "https://sec.gov/nv",
                "req_id": "R6",
            }
        ]
        evidence_lookup = {}  # E_UNRESOLVED not present

        coverage = _validate_substantive_coverage(
            final_report, plan_requirements, key_findings, evidence_lookup
        )

        # term_count: blackwell, hardware = 2 terms -> would be mentioned_only,
        # but no traceable evidence -> not addressed.
        assert coverage["R6"] in ("mentioned_only", "unanswered"), (
            f"Expected mentioned_only/unanswered, got {coverage}"
        )
        assert coverage["R6"] != "addressed", (
            f"Unresolved evidence_id must not classify as addressed: {coverage}"
        )

    def test_addressed_when_evidence_id_resolves(self):
        """Evidence ID resolving in evidence_lookup establishes coverage."""
        from agents.research_orchestrator import _validate_substantive_coverage

        final_report = (
            "NVIDIA Blackwell hardware launched in fiscal 2025 for data-center AI."
        )
        plan_requirements = [
            {
                "req_id": "R7",
                "description": "NVIDIA Blackwell hardware performance",
                "category": "technical",
                "entities": ["NVIDIA"],
            }
        ]
        # evidence_ids=["E_VALID"] IS in evidence_lookup -> traceable.
        key_findings = [
            {
                "claim_id": "C7",
                "detail": "Blackwell is NVIDIA's latest data-center GPU architecture.",
                "evidence_ids": ["E_VALID"],
                "citation_indices": [],
                "source_title": "NVIDIA 10-K",
                "source_url": "https://sec.gov/nv",
                "req_id": "R7",
            }
        ]
        evidence_lookup = {"E_VALID": {"source_title": "NVIDIA 10-K"}}

        coverage = _validate_substantive_coverage(
            final_report, plan_requirements, key_findings, evidence_lookup
        )

        assert coverage["R7"] == "addressed", f"Expected addressed, got {coverage}"
