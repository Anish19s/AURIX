
import json
from unittest.mock import MagicMock

from generation.context_builder import build_context
from generation.answer_generator import generate_answer
from generation.answer_validator import validate_answer
from generation.citation_generator import generate_citations
from generation.response_formatter import format_response
from generation.answer_evaluator import evaluate_answer


def test_generation_pipeline():

    evidence_id = "E1"

    retrieval_result = {
        "query": "What is NVIDIA's Blackwell architecture?",
        "evidences": [
            {
                "evidence_id": evidence_id,
                "text": "NVIDIA introduced its Blackwell architecture for AI computing.",
                "expanded_context": {
                    "sources": [
                        {
                            "source_title": "NVIDIA Official Report",
                            "source_url": "https://example.com/nvidia"
                        }
                    ]
                }
            }
        ],
        "claims": {}
    }

    client = MagicMock()

    answer = (
        "NVIDIA introduced its Blackwell architecture "
        "for AI computing [E1]."
    )

    evaluation = {
        "relevance": 5,
        "groundedness": 5,
        "completeness": 5,
        "explanation": "The answer is relevant and supported by the evidence."
    }

    client.models.generate_content.side_effect = [
        MagicMock(text=answer),
        MagicMock(text=json.dumps(evaluation))
    ]

    # 1. Build context
    context = build_context(retrieval_result)

    # 2. Generate answer
    generated_answer = generate_answer(client, context)

    # 3. Validate citations
    validation = validate_answer(generated_answer, context)

    assert validation["is_valid"] is True

    # 4. Generate source citations
    citations = generate_citations(generated_answer, context)

    assert len(citations) == 1
    assert citations[0]["evidence_id"] == evidence_id

    # 5. Format response
    final_response = format_response(generated_answer, citations)

    assert final_response["answer"] == answer
    assert final_response["citations"] == citations

    # 6. Evaluate answer
    result = evaluate_answer(
        client,
        context["query"],
        context,
        generated_answer
    )

    assert result == evaluation
    assert result["groundedness"] == 5
