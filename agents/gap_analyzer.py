import json
import logging

from agents.prompt_budget import build_gap_prompt
from ingestion.extraction.llm_client import generate_content_with_failover

logger = logging.getLogger(__name__)


def _resolve_gap_associations(
    gaps: list[dict],
    requirements: list[dict] | None,
    tasks: list[dict] | None,
) -> list[dict]:
    """Resolve missing or invalid req_id/task_id on gaps using deterministic matching.

    Uses keyword overlap between the gap's research_question and requirement/task
    descriptions. Only assigns an association when overlap exceeds a conservative
    threshold (0.3). Never invents IDs — leaves None when no reliable match.

    Valid existing associations are preserved.
    """
    requirements = requirements or []
    tasks = tasks or []

    # Build lookup maps.
    req_by_id = {r.get("req_id"): r for r in requirements if r.get("req_id")}
    task_by_id = {t.get("task_id"): t for t in tasks if t.get("task_id")}

    # Precompute token sets for matching.
    def _tokens(text: str) -> set[str]:
        return set((text or "").lower().split())

    req_tokens = {
        r.get("req_id"): _tokens(
            " ".join(
                str(r.get(k) or "")
                for k in ("description", "category", "missing_area")
            )
        )
        for r in requirements
        if r.get("req_id")
    }
    task_tokens = {
        t.get("task_id"): _tokens(
            " ".join(
                str(t.get(k) or "")
                for k in ("question", "task_id")
            )
            + " " + " ".join(str(e) for e in (t.get("entities") or []))
            + " " + " ".join(str(d) for d in (t.get("dimensions") or []))
        )
        for t in tasks
        if t.get("task_id")
    }

    THRESHOLD = 0.3

    resolved: list[dict] = []
    for gap in gaps:
        if not isinstance(gap, dict):
            continue
        gap_copy = dict(gap)

        # Validate req_id.
        rid = gap_copy.get("req_id")
        if rid is not None and rid not in req_by_id:
            rid = None  # invalid — clear
        if rid is None:
            # Try deterministic match.
            gap_text = _tokens(
                " ".join(
                    str(gap_copy.get(k) or "")
                    for k in ("research_question", "missing_area")
                )
            )
            best_rid = None
            best_score = 0.0
            for candidate_rid, candidate_tokens in req_tokens.items():
                if not candidate_tokens:
                    continue
                overlap = len(gap_text & candidate_tokens) / max(len(gap_text), 1)
                if overlap > best_score and overlap >= THRESHOLD:
                    best_score = overlap
                    best_rid = candidate_rid
            if best_rid is not None:
                gap_copy["req_id"] = best_rid

        # Validate task_id.
        tid = gap_copy.get("task_id")
        if tid is not None and tid not in task_by_id:
            tid = None  # invalid — clear
        if tid is None:
            gap_text = _tokens(
                " ".join(
                    str(gap_copy.get(k) or "")
                    for k in ("research_question", "missing_area")
                )
            )
            best_tid = None
            best_score = 0.0
            for candidate_tid, candidate_tokens in task_tokens.items():
                if not candidate_tokens:
                    continue
                overlap = len(gap_text & candidate_tokens) / max(len(gap_text), 1)
                if overlap > best_score and overlap >= THRESHOLD:
                    best_score = overlap
                    best_tid = candidate_tid
            if best_tid is not None:
                gap_copy["task_id"] = best_tid

        # Ensure gap_id exists.
        if not gap_copy.get("gap_id"):
            gap_copy["gap_id"] = f"G{len(resolved) + 1}"

        # Ensure research_question exists.
        if not gap_copy.get("research_question"):
            gap_copy["research_question"] = gap_copy.get("missing_area", "")

        resolved.append(gap_copy)

    return resolved


def analyze_research_gaps(
    client,
    original_query: str,
    research_results: dict,
    entities: list[str] | None = None,
    comparison_dimensions: list[str] | None = None,
    is_comparative: bool = False,
    requirements: list[dict] | None = None,
) -> dict:
    response = generate_content_with_failover(
        client,
        build_gap_prompt(
            original_query,
            research_results,
            entities=entities,
            comparison_dimensions=comparison_dimensions,
            is_comparative=is_comparative,
            requirements=requirements,
        ),
        config={"response_mime_type": "application/json", "temperature": 0},
        prompt_builder=build_gap_prompt,
        prompt_kwargs={
            "original_query": original_query,
            "research_results": research_results,
            "entities": entities,
            "comparison_dimensions": comparison_dimensions,
            "is_comparative": is_comparative,
            "requirements": requirements,
        },
    )

    try:
        result = json.loads(response.text)
    except (json.JSONDecodeError, TypeError):
        logger.warning("Gap analyzer returned invalid JSON; returning empty gaps.")
        return {"gaps": []}

    if not isinstance(result, dict):
        return {"gaps": []}

    gaps = result.get("gaps")
    if not isinstance(gaps, list):
        gaps = []

    # Extract tasks from research_results for deterministic matching.
    tasks = []
    if isinstance(research_results, dict):
        tasks = research_results.get("completed_tasks") or []

    resolved_gaps = _resolve_gap_associations(gaps, requirements, tasks)

    return {"gaps": resolved_gaps}
