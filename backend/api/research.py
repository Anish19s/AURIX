import logging
from fastapi import APIRouter, HTTPException, Query, Request
from google.genai import errors as genai_errors
from neo4j import exceptions as neo4j_exceptions

from agents.research_orchestrator import run_research_workflow
from backend.core.neo4j_graph import build_investigation_graph
from backend.core.research_adapter import extract_workflow_artifacts
from backend.schemas.research import (
    KnowledgeGraphSchema,
    ResearchRequest,
    ResearchResponse,
)

router = APIRouter()
logger = logging.getLogger(__name__)

MAX_CACHED_GRAPHS = 50


def _cache_graph(request: Request, report_id: str, graph: dict) -> None:
    cache = getattr(request.app.state, "graph_cache", None)
    if cache is None:
        cache = {}
        request.app.state.graph_cache = cache
    if len(cache) >= MAX_CACHED_GRAPHS:
        oldest_key = next(iter(cache))
        cache.pop(oldest_key, None)
    cache[report_id] = graph


@router.post("/research", response_model=ResearchResponse)
def research(request: Request, research_request: ResearchRequest):
    client = request.app.state.gemini_client
    driver = request.app.state.driver
    query = research_request.query.strip()

    try:
        final = run_research_workflow(driver, client, query)
    except (genai_errors.APIError, genai_errors.ServerError, genai_errors.ClientError) as exc:
        logger.exception("Gemini API error during AURIX research workflow")
        raise HTTPException(
            status_code=503,
            detail=f"External AI synthesis service (Gemini) is temporarily unavailable: {getattr(exc, 'message', str(exc))}",
        ) from exc
    except (
        neo4j_exceptions.Neo4jError,
        neo4j_exceptions.DriverError,
    ) as exc:
        logger.exception("Neo4j error during AURIX research workflow")
        raise HTTPException(
            status_code=503,
            detail="Neo4j knowledge graph database is currently unavailable. Please verify database connectivity.",
        ) from exc
    except Exception as exc:
        logger.exception("AURIX research workflow failed")
        raise HTTPException(
            status_code=500,
            detail="Research workflow failed. Please try again later.",
        ) from exc

    try:
        structured = extract_workflow_artifacts(driver, query, final)
    except (neo4j_exceptions.Neo4jError,neo4j_exceptions.DriverError) as exc:
        logger.exception("Neo4j enrichment error after research workflow")
        raise HTTPException(
            status_code=503,
            detail="Neo4j knowledge graph enrichment failed. Please verify database connectivity.",
        ) from exc

    _cache_graph(request, structured["report_id"], structured["knowledge_graph"])
    return structured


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
