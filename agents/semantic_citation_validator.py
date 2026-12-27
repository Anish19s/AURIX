import re
import json
import logging

from agents.prompt_budget import build_semantic_prompt
from ingestion.extraction.llm_client import generate_content_with_failover

logger = logging.getLogger(__name__)


def verify_citation_support(
    client,
    report: str,
    initial_results: dict,
    followup_results: dict,
    deterministic_findings: list[dict] | None = None,
) -> dict:

    evidence_lookup = {}
    claim_lookup = {}
    url_lookup = {}

    # Collect evidence passages and claims from the knowledge graph.
    for task in initial_results.get("completed_tasks", []):
        result = task.get("result", {})

        for evidence in result.get("evidences", []):
            evidence_id = evidence.get("evidence_id")

            expanded = evidence.get("expanded_context") or {}

            evidence_text = (
                evidence.get("text")
                or evidence.get("evidence_text")
                or expanded.get("evidence_text")
            )

            if evidence_id and evidence_text:
                evidence_lookup[evidence_id] = evidence_text

        for claim_id, claim in result.get("claims", {}).items():
            claim_lookup[claim_id] = claim

        for evidence in result.get("evidences", []):
            expanded = evidence.get("expanded_context") or {}

            for claim in expanded.get("claims", []):
                claim_id = claim.get("claim_id")

                if claim_id:
                    claim_lookup[claim_id] = claim

            for related in expanded.get("related_evidence", []):
                evidence_id = related.get("evidence_id")
                evidence_text = related.get("evidence_text")

                if evidence_id and evidence_text:
                    evidence_lookup[evidence_id] = evidence_text

                   # Collect initial web-search sources for semantic verification.
        for source in result.get("results", []):
            url = source.get("url")

            if url:
                url_lookup[url] = {
                    "title": source.get("title"),
                    "content": source.get("content")
                }
    # Collect external web source content.
    for item in followup_results.get("final_results", []):
        result = item.get("result", {})

        for source in result.get("results", []):
            url = source.get("url")

            if url:
                url_lookup[url] = {
                    "title": source.get("title"),
                    "content": source.get("content")
                }

    # Extract citations used in the report.
    cited_evidence = set(
        re.findall(r"\[(evidence_[A-Za-z0-9_-]+)\]", report)
    )

    cited_claims = set(
        re.findall(r"\[(claim_[A-Za-z0-9_-]+)\]", report)
    )

    cited_urls = set(
        re.findall(r"https?://[^\s\])>]+", report)
    )

    total_citations = len(cited_evidence) + len(cited_claims) + len(cited_urls)

    sources = {
        "evidence": {
            key: evidence_lookup[key]
            for key in cited_evidence
            if key in evidence_lookup
        },
        "claims": {
            key: claim_lookup[key]
            for key in cited_claims
            if key in claim_lookup
        },
        "web_sources": {
            key: url_lookup[key]
            for key in cited_urls
            if key in url_lookup
        }
    }

    prompt = build_semantic_prompt(report, sources, deterministic_findings=deterministic_findings)

    response = generate_content_with_failover(
        client,
        prompt,
        config={"response_mime_type": "application/json", "temperature": 0},
        prompt_builder=build_semantic_prompt,
        prompt_kwargs={"report": report, "sources": sources},
    )

    if not response.text:
        raise ValueError("Semantic citation verification returned an empty response")

    result = json.loads(response.text)

    # Check for missing or malformed 'results' key
    if "results" not in result:
        logger.warning("Semantic validator response missing 'results' key")
        return {
            "status": "unavailable",
            "error": "Missing 'results' key in validator response",
            "results": [],
            "supported": [],
            "partially_supported": [],
            "unsupported": [],
            "uncertain": [],
        }

    raw_results = result.get("results")
    if not isinstance(raw_results, list):
        logger.warning("Semantic validator 'results' is not a list: %s", type(raw_results))
        return {
            "status": "unavailable",
            "error": "Invalid 'results' format in validator response",
            "results": [],
            "supported": [],
            "partially_supported": [],
            "unsupported": [],
            "uncertain": [],
        }

    supported = [
        item for item in raw_results
        if item.get("status") == "supported"
    ]
    partially_supported = [
        item for item in raw_results
        if item.get("status") == "partially_supported"
    ]
    unsupported = [
        item for item in raw_results
        if item.get("status") == "unsupported"
    ]
    uncertain = [
        item for item in raw_results
        if item.get("status") == "uncertain"
    ]

    # Determine overall validation status
    if total_citations == 0:
        # No citations in report to validate
        logger.info("No citations found in report for semantic validation")
        return {
            "status": "unavailable",
            "error": "No citations available for semantic validation",
            "results": [],
            "supported": [],
            "partially_supported": [],
            "unsupported": [],
            "uncertain": [],
        }

    if len(raw_results) == 0:
        # Validator returned empty results but there are citations to validate
        logger.warning("Semantic validator returned empty results for %d citations", total_citations)
        return {
            "status": "unavailable",
            "error": "Validator returned no evaluation results",
            "results": [],
            "supported": [],
            "partially_supported": [],
            "unsupported": [],
            "uncertain": [],
        }

    if unsupported:
        status = "failed"
    else:
        status = "passed"

    return {
        "status": status,
        "results": raw_results,
        "supported": supported,
        "partially_supported": partially_supported,
        "unsupported": unsupported,
        "uncertain": uncertain,
        "deterministic_findings": deterministic_findings or [],
    }