
from generation.answer_validator import validate_answer


def test_all_citations_valid():
    answer = "NVIDIA expanded infrastructure [E1]. GPU demand increased [E2]."
    context = {
        "evidences": [
            {"evidence_id": "E1"},
            {"evidence_id": "E2"}
        ]
    }

    result = validate_answer(answer, context)

    assert result["is_valid"] is True
    assert result["invalid_citations"] == []


def test_invalid_citation():
    answer = "NVIDIA expanded infrastructure [E1]. Revenue increased [E99]."
    context = {
        "evidences": [
            {"evidence_id": "E1"},
            {"evidence_id": "E2"}
        ]
    }

    result = validate_answer(answer, context)

    assert result["is_valid"] is False
    assert result["invalid_citations"] == ["E99"]


def test_answer_without_citations():
    answer = "The available context does not contain enough information."
    context = {
        "evidences": [
            {"evidence_id": "E1"}
        ]
    }

    result = validate_answer(answer, context)

    assert result["is_valid"] is True
    assert result["invalid_citations"] == []
