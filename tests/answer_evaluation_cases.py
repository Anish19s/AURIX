
answer_evaluation_cases = [
    {
        "query": "What is NVIDIA's Blackwell architecture?",
        "context": {
            "evidences": [
                {
                    "evidence_id": "E1",
                    "text": "NVIDIA introduced its Blackwell architecture for AI computing."
                }
            ]
        },
        "expected_behavior": "relevant_answer"
    },
    {
        "query": "What was NVIDIA's revenue in 2024?",
        "context": {
            "evidences": []
        },
        "expected_behavior": "insufficient_evidence"
    },
    {
        "query": "What is NVIDIA's annual revenue?",
        "context": {
            "evidences": [
                {
                    "evidence_id": "E1",
                    "text": "NVIDIA introduced its Blackwell architecture for AI computing."
                }
            ]
        },
        "expected_behavior": "unsupported_claim"
    }
]
