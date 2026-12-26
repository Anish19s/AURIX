import logging
from fastapi import APIRouter, HTTPException, Query, Request
from google.genai import errors as genai_errors
from neo4j import exceptions as neo4j_exceptions

from agents.research_orchestrator import run_research_workflow
from backend.core.neo4j_graph import build_investigation_graph
from backend.core.report_store import (
    is_valid_report_id,
    load_report,
    save_report,
)
from backend.core.research_adapter import (
    extract_workflow_artifacts,
    extract_web_only_artifacts,
)
from backend.schemas.research import (
    KnowledgeGraphSchema,
    ResearchRequest,
    ResearchResponse,
)
from ingestion.extraction.llm_client import (
    GeminiDailyQuotaExceeded,
    GroqRequestTooLargeError,
    LLMProvidersUnavailableError,
)
import time
import threading
from collections import deque
from math import ceil

router = APIRouter()
logger = logging.getLogger(__name__)

MAX_CACHED_GRAPHS = 50

# Basic per-IP protection for the public research endpoint.
RATE_LIMIT_REQUESTS = 5
RATE_LIMIT_WINDOW = 600  # 10 minutes
MAX_RATE_LIMIT_CLIENTS = 10000

_rate_limit_data = {}
_rate_limit_lock = threading.Lock()


def _check_research_rate_limit(request: Request) -> None:
    client_ip = request.client.host if request.client else "unknown"
    now = time.monotonic()

    with _rate_limit_lock:
        # Remove expired entries.
        expired_ips = [
            ip for ip, timestamps in _rate_limit_data.items()
            if not timestamps or now - timestamps[-1] >= RATE_LIMIT_WINDOW
        ]
        for ip in expired_ips:
            del _rate_limit_data[ip]

        timestamps = _rate_limit_data.get(client_ip)

        if timestamps is None:
            if len(_rate_limit_data) >= MAX_RATE_LIMIT_CLIENTS:
                _rate_limit_data.pop(next(iter(_rate_limit_data)))
            timestamps = deque()
            _rate_limit_data[client_ip] = timestamps

        while timestamps and now - timestamps[0] >= RATE_LIMIT_WINDOW:
            timestamps.popleft()

        if len(timestamps) >= RATE_LIMIT_REQUESTS:
            retry_after = ceil(RATE_LIMIT_WINDOW - (now - timestamps[0]))
            raise HTTPException(
                status_code=429,
                detail="Research request limit reached. Please try again later.",
                headers={"Retry-After": str(retry_after)},
            )

        timestamps.append(now)

def _cache_graph(request: Request, report_id: str, graph: dict) -> None:
    cache = getattr(request.app.state, "graph_cache", None)
    if cache is None:
        cache = {}
        request.app.state.graph_cache = cache
    if len(cache) >= MAX_CACHED_GRAPHS:
        oldest_key = next(iter(cache))
        cache.pop(oldest_key, None)
    cache[report_id] = graph

@router.get("/graph/{report_id}", response_model=KnowledgeGraphSchema)
def get_report_graph(request: Request, report_id: str):
    cache = getattr(request.app.state, "graph_cache", {}) or {}
    if report_id in cache:
        return cache[report_id]
    raise HTTPException(
        status_code=404,
        detail=f"Knowledge graph for report '{report_id}' was not found.",
    )


@router.get("/graph", response_model=KnowledgeGraphSchema)
def query_knowledge_graph(
    request: Request,
    query: str = Query(min_length=2, max_length=300),
):
    driver = request.app.state.driver
    try:
        return build_investigation_graph(
            driver=driver,
            query=query,
            report_id="direct-query",
            evidence_ids=[],
            claim_ids=[],
            claim_entity_names=[],
            source_index_by_key={},
        )
    except (neo4j_exceptions.Neo4jError,neo4j_exceptions.DriverError) as exc:
            logger.exception("Neo4j query error in /api/graph")
            raise HTTPException(
                status_code=503,
                detail="Neo4j knowledge graph database is currently unavailable.",
            ) from exc


@router.post("/research", response_model=ResearchResponse)
def research(request: Request, research_request: ResearchRequest):
    _check_research_rate_limit(request)

    client = request.app.state.gemini_client
    client = request.app.state.gemini_client
    driver = request.app.state.driver
    query = research_request.query.strip()

    research_mode = "hybrid"

    # Check Neo4j before starting the research workflow.
    try:
        driver.verify_connectivity()
    except (
        neo4j_exceptions.Neo4jError,
        neo4j_exceptions.DriverError,
    ):
        logger.warning(
            "Neo4j unavailable. Switching to web-only research.",
            exc_info=True,
        )
        research_mode = "web_only"

    try:
        try:
            final = run_research_workflow(
                None if research_mode == "web_only" else driver,
                client,
                query,
                research_mode=research_mode,
            )
        except (
            neo4j_exceptions.Neo4jError,
            neo4j_exceptions.DriverError,
        ):
            if research_mode == "web_only":
                raise

            logger.warning(
                "Neo4j failed during research. Retrying in web-only mode.",
                exc_info=True,
            )

            research_mode = "web_only"
            final = run_research_workflow(
                None,
                client,
                query,
                research_mode="web_only",
            )

        if research_mode == "web_only":
            structured = extract_web_only_artifacts(query, final)
        else:
            try:
                structured = extract_workflow_artifacts(
                    driver, query, final
                )
            except (
                neo4j_exceptions.Neo4jError,
                neo4j_exceptions.DriverError,
            ):
                logger.warning(
                    "Neo4j failed during artifact extraction. "
                    "Retrying in web-only mode.",
                    exc_info=True,
                )
                research_mode = "web_only"
                web_final = run_research_workflow(
                    None,
                    client,
                    query,
                    research_mode="web_only",
                )
                structured = extract_web_only_artifacts(
                    query, web_final
                )

    except (
        genai_errors.APIError,
        genai_errors.ServerError,
        genai_errors.ClientError,
    ) as exc:
        logger.exception("AI API error during AURIX research workflow")
        raise HTTPException(
            status_code=503,
            detail=(
                "LLM provider unavailable (Gemini). "
                "Please try again later."
            ),
        ) from exc

    except GroqRequestTooLargeError as exc:
        logger.exception("Groq rejected the research request as too large")
        raise HTTPException(
            status_code=503,
            detail=(
                "LLM provider unavailable: Groq rejected the request as too "
                "large. Prompt budgets should prevent this; please try again "
                "later."
            ),
        ) from exc

    except LLMProvidersUnavailableError as exc:
        # Accurate diagnostics: include the actual provider reasons (e.g.
        # Groq access blocked vs Gemini transient 503) instead of a misleading
        # "quota exhausted" label.  No secrets are included.
        reasons = getattr(exc, "reasons", {}) or {}
        logger.exception(
            "LLM providers unavailable (reasons=%s)", reasons,
        )
        detail = "LLM provider unavailable. "
        if reasons.get("groq") == "access_blocked":
            detail += (
                "Groq is blocked by an access/credential restriction "
                "(HTTP 403/gateway) and Gemini is "
                + str(reasons.get("gemini", "unavailable"))
                + ". Please check provider credentials/access and try again later."
            )
        elif reasons.get("gemini") == "daily_quota_exhausted":
            detail += (
                "Gemini daily quota is exhausted and Groq is unavailable. "
                "Please try again later."
            )
        else:
            detail += "All configured LLM providers are temporarily unavailable. Please try again later."
        raise HTTPException(status_code=503, detail=detail) from exc

    except GeminiDailyQuotaExceeded as exc:
        logger.exception("LLM provider unavailable during research")
        raise HTTPException(
            status_code=503,
            detail=(
                "LLM provider unavailable: Gemini quota/fallback exhausted. "
                "Please try again later."
            ),
        ) from exc

    except (
        neo4j_exceptions.Neo4jError,
        neo4j_exceptions.DriverError,
    ) as exc:
        logger.exception("Neo4j research workflow failed")
        raise HTTPException(
            status_code=503,
            detail="Neo4j research and web-only fallback both failed.",
        ) from exc

    except Exception as exc:
        logger.exception("AURIX research workflow failed")
        raise HTTPException(
            status_code=500,
            detail="Research workflow failed. Please try again later.",
        ) from exc

    _cache_graph(
        request,
        structured["report_id"],
        structured["knowledge_graph"],
    )
    # Best-effort persistence of the auditable bundle. If this fails the
    # research response is still returned successfully; the failure is logged.
    _persist_report_bundle(structured)

    return structured


def _persist_report_bundle(structured: dict) -> None:
    """Persist the auditable report bundle keyed by its existing report_id.

    Never raises: persistence failure is logged and the caller still returns
    the successful research response. Excludes the knowledge graph to keep
    stored files small and avoid duplicating graph payloads.

    Persists all auditable artifacts where available, falling back to safe
    defaults for any field the extraction did not produce. Existing
    seven-field stored reports remain readable because load_report returns
    whatever keys are present in the file.
    """
    try:
        bundle = {
            "report_id": structured.get("report_id"),
            "query": structured.get("query"),
            "final_report": structured.get("final_report"),
            "evidences": structured.get("evidences", []),
            "citation_validation": structured.get("citation_validation", {}),
            "semantic_validation": structured.get("semantic_validation", {}),
            "deterministic_findings": structured.get("deterministic_findings", []),
            "requirements": structured.get("requirements", []),
            "research_gaps": structured.get("research_gaps", []),
            "research_process": structured.get("research_process", {}),
            "key_findings": structured.get("key_findings", []),
            "references": structured.get("references", []),
            "displayed_references": structured.get("displayed_references", []),
            "generated_at": structured.get("generated_at"),
            "status": structured.get("status"),
        }
        if not save_report(bundle):
            logger.warning(
                "Audit persistence failed for report_id=%s; "
                "research response returned without audit storage.",
                structured.get("report_id"),
            )
    except Exception:  # pragma: no cover - defensive; persistence must not break the response
        logger.exception("Unexpected error persisting audit bundle for report_id=%s", structured.get("report_id"))


@router.get("/report/{report_id}")
def get_report(request: Request, report_id: str):
    """Retrieve a stored, completed research report bundle (read-only).

    Returns HTTP 404 when the report_id is invalid or no stored bundle exists.
    This endpoint never triggers research, LLM calls, web searches, or graph
    rebuilding; it only reads a previously persisted JSON file.
    """
    if not is_valid_report_id(report_id):
        raise HTTPException(status_code=404, detail="Report not found.")

    bundle = load_report(report_id)
    if bundle is None:
        raise HTTPException(status_code=404, detail="Report not found.")

    return bundle
