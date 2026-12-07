from unittest.mock import patch
from agents.research_executor import execute_research_plan


@patch("agents.research_executor.search_company_knowledge")
def test_execute_research_plan(mock_search):

    mock_search.side_effect = [
        {"evidences": ["E1"], "claims": {}},
        {"evidences": ["E2"], "claims": {}}
    ]

    plan = {
        "research_tasks": [
            {
                "task_id": "T1",
                "question": "What AI products does NVIDIA offer?",
                "priority": 1
            },
            {
                "task_id": "T2",
                "question": "Who are NVIDIA's competitors?",
                "priority": 2
            }
        ]
    }

    result = execute_research_plan(
        "mock_driver",
        "mock_client",
        plan
    )

    assert len(result["completed_tasks"]) == 2

    assert result["completed_tasks"][0]["task_id"] == "T1"
    assert result["completed_tasks"][0]["result"]["evidences"] == ["E1"]

    assert result["completed_tasks"][1]["task_id"] == "T2"
    assert result["completed_tasks"][1]["result"]["evidences"] == ["E2"]

    assert mock_search.call_count == 2
