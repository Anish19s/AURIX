
import json

from ingestion.extraction.llm_client import generate_content_with_failover


def rerank_evidence(client, query: str, evidences: list, limit: int = 5) -> list:
    if not evidences:
        return []

    prompt = f"""
    You are a relevance ranking system.

    User query:
    {query}

    Evidence passages:
    {evidences}

    For each evidence passage:
    - Evaluate its relevance to the query.
    - Assign an integer score from 0 to 10.
    - 0 means completely irrelevant.
    - 10 means directly and strongly relevant.
    - Return a score for every evidence_id provided.
    - Do not invent or modify evidence IDs.
    - Return valid JSON only, without Markdown code fences.

    Return JSON in this format:
    {{
        "results": [
            {{"evidence_id": "E1", "score": 9}},
            {{"evidence_id": "E2", "score": 4}}
        ]
    }}
    """

    response = generate_content_with_failover(
        client,
        prompt,
        config={"response_mime_type": "application/json"},
    )

    ranked_results = json.loads(response.text)

    scores = {
        item["evidence_id"]: item["score"]
        for item in ranked_results["results"]
    }

    for evidence in evidences:
        evidence["rerank_score"] = scores.get(evidence["evidence_id"], 0)

    evidences.sort(
        key=lambda item: item["rerank_score"],
        reverse=True,
    )

    return evidences[:limit]
