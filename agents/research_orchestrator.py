
import logging
import time

from agents.followup_research import conduct_followup_research
from agents.gap_analyzer import analyze_research_gaps
from agents.research_executor import execute_research_plan
from agents.web_research_executor import execute_web_research_plan
from agents.research_planner import research_planner
from agents.research_synthesizer import synthesize_research
from agents.citation_validator import (
    collect_valid_citations,
    validate_citations,
)
from agents.semantic_citation_validator import verify_citation_support

logger = logging.getLogger(__name__)


def _stage(fn, label: str, *args, **kwargs):
    start = time.monotonic()
    try:
        result = fn(*args, **kwargs)
        elapsed = time.monotonic() - start
        logger.info("research stage=%s elapsed=%.3fs status=completed", label, elapsed)
        return result
    except Exception as exc:
        elapsed = time.monotonic() - start
        logger.exception("research stage=%s elapsed=%.3fs status=failed", label, elapsed)
        raise


def run_research_workflow(
    driver,
    client,
    query: str,
    research_mode: str = "hybrid",
) -> dict:
    if research_mode not in ("hybrid", "web_only"):
        raise ValueError(f"Unsupported research mode: {research_mode}")

    research_plan = _stage(research_planner, "planning", client, query)

    if research_mode == "web_only":
        retrieval_res = _stage(
            execute_web_research_plan, "web_retrieval", research_plan
        )
    else:
        retrieval_res = _stage(
            execute_research_plan, "hybrid_retrieval", driver, client, research_plan
        )

    analyse_gaps = _stage(
        analyze_research_gaps, "gap_analysis", client, query, retrieval_res
    )

    if analyse_gaps.get("gaps"):
        research_again = _stage(
            conduct_followup_research, "followup_research", driver, client, analyse_gaps
        )
    else:
        research_again = {"final_results": []}

    final_report = _stage(
        synthesize_research,
        "synthesis",
        client,
        query,
        retrieval_res,
        research_again,
        research_mode=research_mode,
    )

    valid_citations = collect_valid_citations(retrieval_res, research_again)
    citation_validation = _stage(
        validate_citations, "citation_validation", final_report, valid_citations
    )

    # Citation-to-source integrity: every inline evidence citation must resolve
    # to retrieved evidence that carries a source URL/title.  Report citations
    # that cannot be traced to a source so they are not treated as verified.
    citation_validation["uncited_source_map"] = _trace_citations(
        final_report, retrieval_res, research_again
    )

    try:
        semantic_validation = _stage(
            verify_citation_support,
            "semantic_validation",
            client,
            final_report,
            retrieval_res,
            research_again,
        )
        semantic_validation["status"] = "completed"

    except Exception as exc:
        semantic_validation = {
            "status": "unavailable",
            "error": str(exc),
            "results": [],
            "supported": [],
            "unsupported": [],
            "uncertain": [],
        }

    return {
        "query": query,
        "research_mode": research_mode,
        "research_plan": research_plan,
        "initial_results": retrieval_res,
        "gap_analysis": analyse_gaps,
        "followup_results": research_again,
        "final_report": final_report,
        "citation_validation": citation_validation,
        "semantic_validation": semantic_validation,
    }


def _trace_citations(final_report: str, retrieval_res: dict, research_again: dict) -> dict:
    """Map inline [evidence_ID] / [claim_ID] citations to their source metadata.

    Returns a dict of citation_id -> {source_title, source_url, resolved}
    for every citation found in the report.  Citations that cannot be traced to
    retrieved evidence, a claim, or a web source are marked unresolved so they
    are not treated as verified sources.
    """
    import re

    source_by_id: dict[str, dict] = {}

    def _ingest(results: dict) -> None:
        for task in results.get("completed_tasks", []) if isinstance(results, dict) else []:
            result = task.get("result", {}) or {}

            # Index evidence records by evidence_id.
            for evidence in result.get("evidences", []) or []:
                eid = evidence.get("evidence_id")
                if not eid:
                    continue
                expanded = evidence.get("expanded_context") or {}
                sources = expanded.get("sources") or []
                source_title = None
                source_url = None
                if isinstance(sources, list) and sources:
                    first = sources[0]
                    if isinstance(first, dict):
                        source_title = first.get("source_title") or first.get("title")
                        source_url = first.get("source_url") or first.get("url")
                source_by_id[str(eid)] = {
                    "source_title": source_title,
                    "source_url": source_url,
                    "text": evidence.get("text") or evidence.get("evidence_text") or "",
                }

            # Index claims by claim_id so [claim_XXX] citations resolve.
            claims = result.get("claims", {}) or {}
            if isinstance(claims, dict):
                claim_iter = claims.values()
            elif isinstance(claims, list):
                claim_iter = claims
            else:
                claim_iter = []
            for claim in claim_iter:
                if not isinstance(claim, dict):
                    continue
                cid = claim.get("claim_id")
                if not cid:
                    continue
                source_by_id[str(cid)] = {
                    "source_title": claim.get("source_title"),
                    "source_url": claim.get("source_url"),
                    "text": claim.get("description") or claim.get("evidence_text") or "",
                }

            # Index web-search sources by URL.
            for source in result.get("results", []) or []:
                if isinstance(source, dict) and source.get("url"):
                    source_by_id[source["url"]] = {
                        "source_title": source.get("title"),
                        "source_url": source.get("url"),
                        "text": source.get("content") or "",
                    }

    _ingest(retrieval_res)
    _ingest(research_again)

    traced: dict[str, dict] = {}
    for match in re.finditer(r"\[(evidence_[A-Za-z0-9_-]+|claim_[A-Za-z0-9_-]+)\]", final_report or ""):
        cid = match.group(1)
        entry = source_by_id.get(cid)
        traced[cid] = {
            "source_title": entry["source_title"] if entry else None,
            "source_url": entry["source_url"] if entry else None,
            "resolved": entry is not None,
        }
    return traced
