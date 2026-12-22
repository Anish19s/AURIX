import json
import logging

from agents.prompt_budget import build_planner_prompt
from ingestion.extraction.llm_client import generate_content_with_failover

logger = logging.getLogger(__name__)


def research_planner(client, query: str) -> dict:
    response = generate_content_with_failover(
        client,
        build_planner_prompt(query),
        config={"response_mime_type": "application/json"},
        prompt_builder=build_planner_prompt,
        prompt_kwargs={"query": query},
    )
    if not response.text:
        raise ValueError("Gemini returned an empty research plan.")

    return json.loads(response.text)