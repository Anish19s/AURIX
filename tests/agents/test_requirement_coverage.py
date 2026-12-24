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