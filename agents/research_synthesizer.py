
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
    entities: list[str] | None = None,
    comparison_dimensions: list[str] | None = None,
    is_comparative: bool = False,
    key_findings: list[dict] | None = None,
    synthesis_correction: str | None = None,
    requirements: list[dict] | None = None,
) -> str:
    response = generate_content_with_failover(
        client,
        build_synthesis_prompt(
            original_query,
            initial_results,
            followup_results,
            research_mode=research_mode,
            entities=entities,
            comparison_dimensions=comparison_dimensions,
            is_comparative=is_comparative,
            key_findings=key_findings,
            synthesis_correction=synthesis_correction,
            requirements=requirements,
        ),
        prompt_builder=build_synthesis_prompt,
        config={"temperature": 0},
        prompt_kwargs={
            "original_query": original_query,
            "initial_results": initial_results,
            "followup_results": followup_results,
            "research_mode": research_mode,
            "entities": entities,
            "comparison_dimensions": comparison_dimensions,
            "is_comparative": is_comparative,
            "key_findings": key_findings,
            "synthesis_correction": synthesis_correction,
            "requirements": requirements,
        },
    )
    return response.text
