from ingestion.extraction.llm_client import create_gemini_client
from agents.gap_analyzer import analyze_research_gaps


def test_real_gap_analyzer():
    client = create_gemini_client()

    research_results = {
        "completed_tasks": [
            {
                "task_id": "T1",
                "question": "What AI infrastructure products does NVIDIA offer?",
                "result": {
                    "evidences": [{"text": "NVIDIA produces GPUs and AI infrastructure."}],
                    "claims": {}
                }
            },
            {
                "task_id": "T2",
                "question": "Who are NVIDIA's competitors?",
                "result": {
                    "evidences": [{"text": "NVIDIA competes in the AI chip market."}],
                    "claims": {}
                }
            }
        ]
    }

    result = analyze_research_gaps(
        client,
        "Analyse NVIDIA's AI business, including products, competitors, partnerships and financial performance.",
        research_results
    )

    print("\nIdentified Research Gaps:")
    for gap in result["gaps"]:
        print(gap)

    assert isinstance(result, dict)
    assert "gaps" in result
    assert isinstance(result["gaps"], list)
