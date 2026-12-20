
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


def run_research_workflow(
    driver,
    client,
    query: str,
    research_mode: str = "hybrid",
) -> dict:
    if research_mode not in ("hybrid", "web_only"):
        raise ValueError(f"Unsupported research mode: {research_mode}")

    research_plan = research_planner(client, query)

    if research_mode == "web_only":
        retrieval_res = execute_web_research_plan(research_plan)
    else:
        retrieval_res = execute_research_plan(
            driver, client, research_plan
        )

    analyse_gaps = analyze_research_gaps(
        client, query, retrieval_res
    )

    if analyse_gaps.get("gaps"):
        research_again = conduct_followup_research(
            driver, client, analyse_gaps
        )
    else:
        research_again = {"final_results": []}

    final_report = synthesize_research(
        client,
        query,
        retrieval_res,
        research_again,
        research_mode=research_mode,
    )

    valid_citations = collect_valid_citations(
        retrieval_res, research_again
    )
    citation_validation = validate_citations(
        final_report, valid_citations
    )

    try:
        semantic_validation = verify_citation_support(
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
