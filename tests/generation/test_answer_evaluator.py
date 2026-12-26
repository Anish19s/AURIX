
import json
import pytest
from unittest.mock import MagicMock

from generation.answer_evaluator import evaluate_answer


def test_evaluate_answer_returns_dict():
    client = MagicMock()

    expected = {
        "relevance": 5,
        "groundedness": 4,
        "coverage": 3,
        "depth": 3,
        "completeness": 3,
        "weaknesses": ["Missing evidence for requirement R2", "Limited analytical comparison"],
        "explanation": "The answer is relevant and mostly supported.",
    }

    client.models.generate_content.return_value.text = json.dumps(expected)

    context = {
        "evidences": [
            {
                "evidence_id": "E1",
                "text": "NVIDIA introduced its Blackwell architecture."
            }
        ],
        "requirements": [
            {
                "req_id": "R1",
                "description": "NVIDIA Blackwell architecture details",
                "category": "technical",
            },
            {
                "req_id": "R2",
                "description": "CUDA ecosystem lock-in analysis",
                "category": "strategic",
            },
        ],
    }

    result = evaluate_answer(
        client,
        "What is NVIDIA's Blackwell architecture?",
        context,
        "NVIDIA introduced Blackwell for AI computing [E1].",
    )

    assert result == expected
    assert isinstance(result, dict)
    assert set(result.keys()) == {
        "relevance", "groundedness", "coverage", "depth", "completeness",
        "weaknesses", "explanation",
    }


def test_evaluator_receives_correct_prompt():
    client = MagicMock()
    client.models.generate_content.return_value.text = json.dumps({
        "relevance": 5,
        "groundedness": 5,
        "coverage": 5,
        "depth": 5,
        "completeness": 5,
        "weaknesses": [],
        "explanation": "Good answer.",
    })

    context = {
        "evidences": [{"evidence_id": "E1", "text": "Blackwell is an AI architecture."}],
        "requirements": [
            {"req_id": "R1", "description": "Blackwell hardware specs", "category": "technical"},
        ],
    }

    evaluate_answer(client, "What is Blackwell?", context, "Blackwell is an AI architecture [E1].")

    call_args = client.models.generate_content.call_args
    assert call_args.kwargs["model"] == "gemini-2.5-flash"

    prompt = call_args.kwargs["contents"]
    assert "What is Blackwell?" in prompt
    assert "Blackwell is an AI architecture." in prompt
    assert "Blackwell is an AI architecture [E1]." in prompt
    assert "RESEARCH REQUIREMENTS:" in prompt
    assert "Blackwell hardware specs" in prompt
    assert "RELEVANCE (1-5)" in prompt
    assert "GROUNDEDNESS (1-5)" in prompt
    assert "COVERAGE (1-5)" in prompt
    assert "DEPTH (1-5)" in prompt
    assert "COMPLETENESS (1-5)" in prompt
    assert "weaknesses" in prompt


def test_invalid_json_raises_error():
    client = MagicMock()
    client.models.generate_content.return_value.text = "Not valid JSON"

    with pytest.raises(json.JSONDecodeError):
        evaluate_answer(
            client,
            "What is Blackwell?",
            {"evidences": []},
            "Some answer.",
        )


# ---------------------------------------------------------------------------
# Stage 3 Fix 3: Expanded evaluator regression tests
# ---------------------------------------------------------------------------

def test_evaluator_returns_all_five_dimensions():
    """Evaluator must return all five dimension scores plus weaknesses and explanation."""
    client = MagicMock()
    client.models.generate_content.return_value.text = json.dumps({
        "relevance": 4,
        "groundedness": 3,
        "coverage": 2,
        "depth": 3,
        "completeness": 4,
        "weaknesses": ["Requirement R2 not addressed", "Limited depth on financial metrics"],
        "explanation": "Good coverage of R1 but misses R2.",
    })

    context = {
        "evidences": [
            {"evidence_id": "E1", "text": "NVIDIA Blackwell launched in 2024.", "source_title": "NVIDIA Blog"},
        ],
        "requirements": [
            {"req_id": "R1", "description": "Blackwell launch date", "category": "technical"},
            {"req_id": "R2", "description": "CUDA ecosystem analysis", "category": "strategic"},
        ],
    }

    result = evaluate_answer(
        client,
        "NVIDIA Blackwell and CUDA analysis",
        context,
        "NVIDIA Blackwell launched in 2024 [E1].",
    )

    assert result["relevance"] == 4
    assert result["groundedness"] == 3
    assert result["coverage"] == 2
    assert result["depth"] == 3
    assert result["completeness"] == 4
    assert isinstance(result["weaknesses"], list)
    assert len(result["weaknesses"]) >= 1
    assert isinstance(result["explanation"], str)


def test_evaluator_context_without_requirements_backward_compatible():
    """Evaluator must work when context has no requirements (backward compatible)."""
    client = MagicMock()
    client.models.generate_content.return_value.text = json.dumps({
        "relevance": 4,
        "groundedness": 4,
        "coverage": 3,
        "depth": 3,
        "completeness": 4,
        "weaknesses": [],
        "explanation": "Good answer.",
    })

    # Context without requirements key (old-style)
    context = {
        "evidences": [
            {"evidence_id": "E1", "text": "NVIDIA Blackwell is a GPU architecture."}
        ],
    }

    result = evaluate_answer(
        client,
        "What is Blackwell?",
        context,
        "NVIDIA Blackwell is a GPU architecture [E1].",
    )

    assert result["relevance"] == 4
    assert result["groundedness"] == 4
    assert isinstance(result["weaknesses"], list)


def test_evaluator_weaknesses_are_actionable():
    """Weaknesses field must contain specific, actionable strings."""
    client = MagicMock()
    client.models.generate_content.return_value.text = json.dumps({
        "relevance": 3,
        "groundedness": 2,
        "coverage": 1,
        "depth": 2,
        "completeness": 2,
        "weaknesses": [
            "Missing evidence for requirement R2: CUDA ecosystem analysis",
            "Unsupported claim: revenue figure not backed by evidence",
            "No analytical comparison between NVIDIA and AMD",
        ],
        "explanation": "Multiple gaps in coverage and groundedness.",
    })

    context = {
        "evidences": [],
        "requirements": [
            {"req_id": "R1", "description": "NVIDIA hardware", "category": "technical"},
            {"req_id": "R2", "description": "CUDA ecosystem analysis", "category": "strategic"},
        ],
    }

    result = evaluate_answer(
        client,
        "NVIDIA analysis",
        context,
        "NVIDIA has good hardware.",
    )

    weaknesses = result["weaknesses"]
    assert isinstance(weaknesses, list)
    assert len(weaknesses) == 3
    assert all(isinstance(w, str) and len(w) > 0 for w in weaknesses)
    # Weaknesses should mention specific gaps
    assert any("R2" in w or "CUDA" in w for w in weaknesses)


def test_evaluator_bounded_evidence_count():
    """Evaluator must bound evidence count to keep prompt small."""
    client = MagicMock()
    client.models.generate_content.return_value.text = json.dumps({
        "relevance": 3,
        "groundedness": 3,
        "coverage": 3,
        "depth": 3,
        "completeness": 3,
        "weaknesses": [],
        "explanation": "Adequate.",
    })

    # 25 evidence items - only 20 should be included in prompt
    context = {
        "evidences": [
            {"evidence_id": f"E{i:03d}", "text": f"Evidence text {i}."}
            for i in range(25)
        ],
    }

    evaluate_answer(
        client,
        "Test query",
        context,
        "Test answer.",
    )

    prompt = client.models.generate_content.call_args.kwargs["contents"]
    # First evidence should be present
    assert "[E000]" in prompt
    # Last evidence (index 24) should NOT be present (bounded to 20)
    assert "[E024]" not in prompt
    # Evidence index 19 should be present
    assert "[E019]" in prompt


def test_evaluator_coverage_dimension_present():
    """COVERAGE dimension must be evaluated when requirements are provided."""
    client = MagicMock()
    client.models.generate_content.return_value.text = json.dumps({
        "relevance": 4,
        "groundedness": 4,
        "coverage": 2,
        "depth": 3,
        "completeness": 3,
        "weaknesses": ["Requirement R3 not addressed in answer"],
        "explanation": "Coverage gap on R3.",
    })

    context = {
        "evidences": [
            {"evidence_id": "E1", "text": "Evidence for R1.", "source_title": "Source A"},
        ],
        "requirements": [
            {"req_id": "R1", "description": "First requirement", "category": "technical"},
            {"req_id": "R2", "description": "Second requirement", "category": "financial"},
            {"req_id": "R3", "description": "Third requirement", "category": "strategic"},
        ],
    }

    result = evaluate_answer(
        client,
        "Multi-requirement query",
        context,
        "Answer for R1 only.",
    )

    assert result["coverage"] == 2
    assert "R3" in result["weaknesses"][0] or "not addressed" in result["weaknesses"][0]
