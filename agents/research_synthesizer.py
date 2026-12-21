
import logging

from agents.prompt_budget import build_synthesis_prompt
from ingestion.extraction.llm_client import generate_content_with_failover

logger = logging.getLogger(__name__)


def synthesize_research(
    client,
    original_query: str,
    initial_results: dict,
    followup_results: dict,
    research_mode: str = "hybrid",
) -> str:
    prompt = build_synthesis_prompt(
        original_query,
        initial_results,
        followup_results,
        research_mode=research_mode,
    )

    response = generate_content_with_failover(client, prompt)
    return response.text
