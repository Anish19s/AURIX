from ingestion.extraction.llm_client import create_gemini_client
from agents.research_planner import research_planner
from agents.research_planner import research_planner


def test_real_research_planner():
    client = create_gemini_client()

    result = research_planner(
        client,
        "Analyse NVIDIA's AI business"
    )

    print("\nGenerated Research Plan:")
    for task in result["research_tasks"]:
        print(task)

    assert len(result["research_tasks"]) >= 3

    for task in result["research_tasks"]:
        assert task["task_id"]
        assert task["question"]
        assert 1 <= task["priority"] <= 5
