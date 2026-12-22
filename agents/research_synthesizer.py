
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
    response = generate_content_with_failover(
        client,
        build_synthesis_prompt(
            original_query,
            initial_results,
            followup_results,
            research_mode=research_mode,
        ),
        prompt_builder=build_synthesis_prompt,
        prompt_kwargs={
            "original_query": original_query,
            "initial_results": initial_results,
            "followup_results": followup_results,
            "research_mode": research_mode,
        },
    )
    return response.text
