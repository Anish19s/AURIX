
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
    assert "EVIDENCE_IDS: (none)" in prompt
    assert call_args.kwargs["model"] == "gemini-3.5-flash-lite"



def test_gap_analyzer_prompt_checks_tasks_independently():
    client = MagicMock()
    client.models.generate_content.return_value.text = '{"gaps": []}'

    research_results = {
        "completed_tasks": [
            {
                "task_id": "T1",
                "question": "What AI products does NVIDIA offer?",
                "result": {"evidences": [{"text": "NVIDIA produces GPUs."}]}
            },
            {
                "task_id": "T2",
                "question": "What are NVIDIA's partnerships?",
                "result": {"evidences": []}
            }
        ]
    }

    analyze_research_gaps(
        client,
        "Analyse NVIDIA's AI business",
        research_results
    )

    prompt = client.models.generate_content.call_args.kwargs["contents"]

    assert "independently" in prompt
    assert "task_id" in prompt
    assert "T1" in prompt
    assert "T2" in prompt
