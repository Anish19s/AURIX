import json
import logging
import re

from agents.prompt_budget import build_planner_prompt
from ingestion.extraction.llm_client import generate_content_with_failover

logger = logging.getLogger(__name__)

_EMPTY_PLAN = {
    "entities": [],
    "comparison_dimensions": [],
    "is_comparative": False,
    "requirements": [],
    "research_tasks": [],
}


def _parse_planner_json(text: str) -> dict:
    """Best-effort parse of the planner's JSON response.

    The LLM may wrap JSON in markdown fences or append explanatory text, so a
    direct ``json.loads`` can fail even when a valid object is present. Falls
    back to an empty plan rather than crashing the whole workflow.
    """
    if not text:
        return _EMPTY_PLAN
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass
    # Strip common markdown fences.
    cleaned = text.strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```[a-zA-Z]*\n?", "", cleaned)
        cleaned = re.sub(r"\n?```$", "", cleaned)
    # Extract the first balanced JSON object.
    start = cleaned.find("{")
    end = cleaned.rfind("}")
    if start != -1 and end != -1 and end > start:
        try:
            return json.loads(cleaned[start : end + 1])
        except json.JSONDecodeError:
            pass
    logger.warning("Planner returned unparseable JSON; using empty plan.")
    return _EMPTY_PLAN


def research_planner(client, query: str) -> dict:
    response = generate_content_with_failover(
        client,
        build_planner_prompt(query),
        config={"response_mime_type": "application/json", "temperature": 0},
        prompt_builder=build_planner_prompt,
        prompt_kwargs={"query": query},
    )
    if not response.text:
        logger.warning("Gemini returned an empty research plan.")
        return _EMPTY_PLAN

    return _parse_planner_json(response.text)