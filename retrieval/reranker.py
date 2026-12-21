
import json
import logging

from agents.prompt_budget import build_rerank_prompt
from ingestion.extraction.llm_client import generate_content_with_failover

logger = logging.getLogger(__name__)


def rerank_evidence(client, query: str, evidences: list, limit: int = 5) -> list:
    if not evidences:
        return []

    prompt = build_rerank_prompt(query, evidences)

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
