from unittest.mock import patch

from agents.web_research_executor import execute_web_research_plan


@patch("agents.web_research_executor.search_web")
def test_execute_web_research_plan_success(mock_search):
    mock_search.side_effect = [
        {"results": [{"url": "https://example.com/1"}]},
        {"results": [{"url": "https://example.com/2"}]},
    ]

    plan = {
        "research_tasks": [
            {"task_id": "T1", "question": "NVIDIA AI products"},
            {"task_id": "T2", "question": "NVIDIA competitors"},
        ]
    }

    result = execute_web_research_plan(plan)

    assert len(result["completed_tasks"]) == 2
    assert result["completed_tasks"][0]["task_id"] == "T1"
    assert result["completed_tasks"][0]["result"]["results"][0]["url"] == (
        "https://example.com/1"
    )
    assert result["completed_tasks"][0]["error"] is None
    assert result["completed_tasks"][1]["task_id"] == "T2"
    assert mock_search.call_count == 2


@patch("agents.web_research_executor.search_web")
def test_execute_web_research_plan_continues_after_search_failure(mock_search):
    mock_search.side_effect = [
        RuntimeError("Tavily unavailable"),
        {"results": [{"url": "https://example.com/2"}]},
    ]

    plan = {
        "research_tasks": [
            {"task_id": "T1", "question": "NVIDIA AI products"},
            {"task_id": "T2", "question": "NVIDIA competitors"},
        ]
    }

    result = execute_web_research_plan(plan)

    assert len(result["completed_tasks"]) == 2

    failed_task = result["completed_tasks"][0]
    assert failed_task["result"] == {"results": []}
    assert failed_task["error"] == "Tavily unavailable"

    successful_task = result["completed_tasks"][1]
    assert successful_task["result"]["results"][0]["url"] == (
        "https://example.com/2"
    )
    assert successful_task["error"] is None


def test_execute_web_research_plan_handles_empty_plan():
    result = execute_web_research_plan({"research_tasks": []})

    assert result == {"completed_tasks": []}

