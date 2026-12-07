
import json
from unittest.mock import MagicMock
from agents.gap_analyzer import analyze_research_gaps


def test_analyze_research_gaps_returns_dict():
    client = MagicMock()

    expected = {
        "gaps": [
            {
                "gap_id": "G1",
                "missing_area": "Financial performance",
                "research_question": "What is NVIDIA's recent AI revenue?",
                "priority": 1
            }
        ]
    }

    client.models.generate_content.return_value.text = json.dumps(expected)

    result = analyze_research_gaps(
        client,
        "Analyse NVIDIA's AI business",
        {"completed_tasks": []}
    )

    assert result == expected
    assert isinstance(result, dict)


def test_analyze_research_gaps_can_return_empty_list():
    client = MagicMock()

    expected = {"gaps": []}
    client.models.generate_content.return_value.text = json.dumps(expected)

    result = analyze_research_gaps(
        client,
        "Analyse NVIDIA's AI business",
        {"completed_tasks": []}
    )

    assert result["gaps"] == []


def test_analyze_research_gaps_sends_correct_prompt():
    client = MagicMock()
    client.models.generate_content.return_value.text = '{"gaps": []}'

    query = "Analyse NVIDIA's AI business"
    research_results = {"completed_tasks": []}

    analyze_research_gaps(client, query, research_results)

    call_args = client.models.generate_content.call_args
    prompt = call_args.kwargs["contents"]

    assert query in prompt
    assert str(research_results) in prompt
    assert call_args.kwargs["model"] == "gemini-2.5-flash"
