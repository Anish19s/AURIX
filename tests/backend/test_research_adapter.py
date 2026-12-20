
from backend.core.research_adapter import extract_web_only_artifacts
from backend.schemas.research import ResearchResponse


def test_extract_web_only_artifacts():
    workflow_result = {
        "research_plan": {
            "research_tasks": [
                {
                    "task_id": "T1",
                    "question": "What are NVIDIA's AI products?",
                    "priority": 1,
                }
            ]
        },
        "initial_results": {
            "completed_tasks": [
                {
                    "task_id": "T1",
                    "result": {
                        "results": [
                            {
                                "url": "https://example.com/nvidia",
                                "title": "NVIDIA AI",
                                "content": "NVIDIA develops AI infrastructure.",
                            },
                            {
                                "url": "https://example.com/nvidia",
                                "title": "NVIDIA AI duplicate",
                                "content": "Duplicate source.",
                            },
                        ]
                    },
                }
            ]
        },
        "gap_analysis": {"gaps": []},
        "followup_results": {"final_results": []},
        "final_report": (
            "NVIDIA develops AI infrastructure "
            "https://example.com/nvidia"
        ),
    }

    result = extract_web_only_artifacts(
        "Analyse NVIDIA",
        workflow_result,
    )

    # Validate the complete response against the API schema.
    response = ResearchResponse(**result)

    assert response.status == "completed"
    assert response.query == "Analyse NVIDIA"

    # Duplicate URLs must produce only one reference.
    assert len(response.references) == 1
    assert response.references[0].url == "https://example.com/nvidia"

    # Findings must reference the corresponding source.
    assert len(response.key_findings) == 1
    assert response.key_findings[0].citation_indices == [1]

    # Web-only mode must not fabricate Neo4j evidence or graph data.
    assert response.evidences == []
    assert response.knowledge_graph.nodes == []
    assert response.knowledge_graph.edges == []

