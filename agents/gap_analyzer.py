import json
import logging

from agents.prompt_budget import build_gap_prompt
from ingestion.extraction.llm_client import generate_content_with_failover

logger = logging.getLogger(__name__)


def analyze_research_gaps(client, original_query: str, research_results: dict) -> dict:
    response = generate_content_with_failover(
        client,
        build_gap_prompt(original_query, research_results),
        config={"response_mime_type": "application/json"},
        prompt_builder=build_gap_prompt,
        prompt_kwargs={
            "original_query": original_query,
            "research_results": research_results,
        },
    )
    return json.loads(response.text)