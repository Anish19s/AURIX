
import json
from unittest.mock import MagicMock

from agents.research_planner import research_planner


def test_research_planner_returns_dict():
    client = MagicMock()

    expected = {
        "research_tasks": [
            {
                "task_id": "T1",
                "question": "What are NVIDIA's AI infrastructure products?",
                "priority": 1
            },
            {
                "task_id": "T2",
                "question": "Who are NVIDIA's major competitors?",
                "priority": 2
            }
        ]
    }

    client.models.generate_content.return_value.text = json.dumps(expected)

    result = research_planner(client, "Analyse NVIDIA's AI business")

    assert isinstance(result, dict)
    assert result == expected


def test_research_planner_task_structure():
    client = MagicMock()

    expected = {
        "research_tasks": [
            {
                "task_id": "T1",
                "question": "What are NVIDIA's AI products?",
                "priority": 1
            }
        ]
    }

    client.models.generate_content.return_value.text = json.dumps(expected)

    result = research_planner(client, "Analyse NVIDIA's AI business")

    assert "research_tasks" in result

    for task in result["research_tasks"]:
        assert "task_id" in task
        assert "question" in task
        assert "priority" in task


def test_research_planner_sends_correct_query():
    client = MagicMock()
    client.models.generate_content.return_value.text = json.dumps({
        "research_tasks": []
    })

    query = "Analyse NVIDIA's AI business"

    research_planner(client, query)

    call_args = client.models.generate_content.call_args
    prompt = call_args.kwargs["contents"]

    assert query in prompt
    assert call_args.kwargs["model"] == "gemini-3.5-flash-lite"
