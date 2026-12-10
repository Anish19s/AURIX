from agents.research_orchestrator import run_research_workflow
from ingestion.extraction.llm_client import create_gemini_client
from ingestion.neo4j_client import create_neo4j_driver

def test_real_research_workflow():
    client = create_gemini_client()
    driver = create_neo4j_driver()

    try:
        result = run_research_workflow(
            driver,
            client,
            "Analyse NVIDIA's AI business, including products, partnerships, competition and financial performance."
        )

        assert result["query"]
        assert result["research_plan"]["research_tasks"]
        assert "completed_tasks" in result["initial_results"]
        assert "gaps" in result["gap_analysis"]
        assert "final_results" in result["followup_results"]
        for item in result["followup_results"]["final_results"]:
            assert item["gap_id"]
            assert item["task_id"]
            assert item["research_question"]

            if item["error"] is None:
                for source in item["result"]["results"]:
                    assert source["title"]
                    assert source["url"]
                    assert source["content"]
        assert isinstance(result["final_report"], str)
        assert len(result["final_report"]) > 100

        print("\nFINAL REPORT:\n")
        print(result["final_report"])
        print("\nFOLLOW-UP WEB RESULTS:\n")
        print(result["followup_results"])

    finally:
        driver.close()

