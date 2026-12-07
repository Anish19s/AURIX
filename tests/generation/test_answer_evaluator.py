
import json
import pytest
from unittest.mock import MagicMock

from generation.answer_evaluator import evaluate_answer


def test_evaluate_answer_returns_dict():
    client = MagicMock()

    expected = {
        "relevance": 5,
        "groundedness": 4,
        "completeness": 3,
        "explanation": "The answer is relevant and mostly supported."
    }

    client.models.generate_content.return_value.text = json.dumps(expected)

    context = {
        "evidences": [
            {
                "evidence_id": "E1",
                "text": "NVIDIA introduced its Blackwell architecture."
            }
        ]
    }

    result = evaluate_answer(
        client,
        "What is NVIDIA's Blackwell architecture?",
        context,
        "NVIDIA introduced Blackwell for AI computing [E1]."
    )

    assert result == expected
    assert isinstance(result, dict)


def test_evaluator_receives_correct_prompt():
    client = MagicMock()
    client.models.generate_content.return_value.text = json.dumps({
        "relevance": 5,
        "groundedness": 5,
        "completeness": 5,
        "explanation": "Good answer."
    })

    context = {
        "evidences": [{"evidence_id": "E1", "text": "Blackwell is an AI architecture."}]
    }

    evaluate_answer(client, "What is Blackwell?", context, "Blackwell is an AI architecture [E1].")

    call_args = client.models.generate_content.call_args
    assert call_args.kwargs["model"] == "gemini-2.5-flash"

    prompt = call_args.kwargs["contents"]
    assert "What is Blackwell?" in prompt
    assert "Blackwell is an AI architecture." in prompt
    assert "Blackwell is an AI architecture [E1]." in prompt


def test_invalid_json_raises_error():
    client = MagicMock()
    client.models.generate_content.return_value.text = "Not valid JSON"

    with pytest.raises(json.JSONDecodeError):
        evaluate_answer(
            client,
            "What is Blackwell?",
            {"evidences": []},
            "Some answer."
        )
