
import logging
import re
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
    deterministic_claim_evidence_check,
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


def _count_evidence(retrieval_res: dict) -> int:
    """Total evidence records across all completed retrieval tasks."""
    total = 0
    for task in (retrieval_res or {}).get("completed_tasks", []) or []:
        result = task.get("result") or {}
        total += len(result.get("evidences") or [])
    return total


def _total_task_count(retrieval_res: dict) -> int:
    return len((retrieval_res or {}).get("completed_tasks", []) or [])


def run_research_workflow(
    driver,
    client,
    query: str,
    research_mode: str = "hybrid",
) -> dict:
    if research_mode not in ("hybrid", "web_only"):
        raise ValueError(f"Unsupported research mode: {research_mode}")

    research_plan = _stage(research_planner, "planning", client, query)

    # Extract entities and comparison dimensions from the planner output
    # for dimension-aware gap analysis and synthesis.
    plan_entities = research_plan.get("entities") or []
    plan_dimensions = research_plan.get("comparison_dimensions") or []
    plan_is_comparative = research_plan.get("is_comparative", False)
    plan_requirements = research_plan.get("requirements") or []

    # Deterministic task-to-requirement association (additive, non-destructive).
    # Each task gets a "req_ids" list of requirement IDs it addresses, based on
    # keyword/entity overlap. Never invents IDs — only uses known req_ids.
    def _task_req_ids(task: dict) -> list[str]:
        task_text = " ".join(
            str(task.get(k) or "")
            for k in ("question", "task_id")
        ) + " " + " ".join(str(e) for e in (task.get("entities") or [])) \
            + " " + " ".join(str(d) for d in (task.get("dimensions") or []))
        task_tokens = set(task_text.lower().split())
        result_ids = []
        for req in plan_requirements:
            rid = req.get("req_id")
            if not rid:
                continue
            req_text = " ".join(
                str(req.get(k) or "")
                for k in ("description", "category")
            ) + " " + " ".join(str(e) for e in (req.get("entities") or []))
            req_tokens = set(req_text.lower().split())
            if not req_tokens:
                continue
            overlap = len(task_tokens & req_tokens) / max(len(req_tokens), 1)
            if overlap >= 0.2:
                result_ids.append(rid)
        return result_ids

    for task in (research_plan.get("research_tasks") or []):
        if isinstance(task, dict) and "req_ids" not in task:
            task["req_ids"] = _task_req_ids(task)

    if research_mode == "web_only":
        retrieval_res = _stage(
            execute_web_research_plan, "web_retrieval", research_plan
        )
    else:
        try:
            retrieval_res = _stage(
                execute_research_plan, "hybrid_retrieval", driver, client, research_plan
            )
        except Exception as exc:
            # Neo4j unavailable or incomplete: fall back to web-only research
            # instead of failing the entire workflow.
            logger.warning(
                "Hybrid retrieval failed (%s); falling back to web-only mode.", exc,
            )
            retrieval_res = _stage(
                execute_web_research_plan, "web_retrieval", research_plan
            )
            research_mode = "web_only"

        # Deterministic fallback: if the graph returned NO evidence at all but
        # web research is available, do not rely on the (LLM) gap analysis to
        # notice the emptiness.  Switch to web-only retrieval so the user still
        # gets a grounded answer.  A non-empty graph result is left untouched
        # (partial successes are preserved by the per-task isolation in the
        # research executor).
        if (
            research_mode == "hybrid"
            and _count_evidence(retrieval_res) == 0
            and _total_task_count(retrieval_res) > 0
        ):
            logger.warning(
                "Hybrid retrieval returned no evidence across %d task(s); "
                "falling back deterministically to web-only research.",
                _total_task_count(retrieval_res),
            )
            retrieval_res = _stage(
                execute_web_research_plan, "web_retrieval", research_plan
            )
            research_mode = "web_only"

    analyse_gaps = _stage(
        analyze_research_gaps,
        "gap_analysis",
        client,
        query,
        retrieval_res,
        entities=plan_entities,
        comparison_dimensions=plan_dimensions,
        is_comparative=plan_is_comparative,
        requirements=plan_requirements,
    )

    if analyse_gaps.get("gaps"):
        research_again = _stage(
            conduct_followup_research, "followup_research", driver, client, analyse_gaps
        )
    else:
        research_again = {"final_results": []}

    # Build validated key findings from retrieval results for synthesis context.
    # Scoped to the plan entities so single-company reports do not absorb
    # cross-company findings that retrieval may return alongside the target.
    key_findings = _extract_key_findings(
        retrieval_res, research_again, entities=plan_entities
    )

    final_report = _stage(
        synthesize_research,
        "synthesis",
        client,
        query,
        retrieval_res,
        research_again,
        research_mode=research_mode,
        entities=plan_entities,
        comparison_dimensions=plan_dimensions,
        is_comparative=plan_is_comparative,
        key_findings=key_findings,
        requirements=research_plan.get("requirements") or [],
    )

    # Deterministic consistency check: if the narrative claims a dimension
    # lacks evidence while validated key findings exist, re-synthesize once
    # with an explicit correction instruction (bounded to a single extra LLM
    # call so latency stays predictable).
    correction = _synthesis_contradiction_hint(final_report, key_findings)
    if correction:
        final_report = _stage(
            synthesize_research,
            "synthesis_correction",
            client,
            query,
            retrieval_res,
            research_again,
            research_mode=research_mode,
            entities=plan_entities,
            comparison_dimensions=plan_dimensions,
            is_comparative=plan_is_comparative,
            key_findings=key_findings,
            synthesis_correction=correction,
            requirements=research_plan.get("requirements") or [],
        )

    # Deterministic contradiction safeguard: never return a final report that
    # claims a dimension lacks evidence while validated, evidence-backed key
    # findings address that dimension.  Runs after the (best-effort) LLM
    # correction so it also catches cases where the second synthesis call is
    # ignored or fails.  No additional LLM calls are made here.
    evidence_lookup = _build_evidence_lookup(retrieval_res, research_again)
    final_report = _deterministic_contradiction_safeguard(
        final_report, key_findings, evidence_lookup
    )

    valid_citations = collect_valid_citations(retrieval_res, research_again)
    citation_validation = _stage(
        validate_citations, "citation_validation", final_report, valid_citations
    )

    # Build evidence and claim records for deterministic checking
    all_evidences = []
    all_claims = {}
    
    for task in retrieval_res.get("completed_tasks", []):
        result = task.get("result", {})
        for ev in result.get("evidences", []):
            all_evidences.append(ev)
        claims = result.get("claims", {})
        if isinstance(claims, dict):
            all_claims.update(claims)
        elif isinstance(claims, list):
            for c in claims:
                if isinstance(c, dict) and c.get("claim_id"):
                    all_claims[c["claim_id"]] = c
    
    for item in research_again.get("final_results", []):
        result = item.get("result", {})
        for ev in result.get("evidences", []):
            all_evidences.append(ev)
        claims = result.get("claims", {})
        if isinstance(claims, dict):
            all_claims.update(claims)
        elif isinstance(claims, list):
            for c in claims:
                if isinstance(c, dict) and c.get("claim_id"):
                    all_claims[c["claim_id"]] = c

    # Run deterministic claim-evidence checks
    deterministic_findings = _stage(
        deterministic_claim_evidence_check,
        "deterministic_check",
        final_report,
        all_evidences,
        all_claims,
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
            deterministic_findings,
        )
        # The validator now returns its own status: "passed", "failed", or "unavailable" (on error)
        # If an exception was raised, we won't reach here.
        # Ensure status is present and valid.
        status = semantic_validation.get("status")
        if status not in ("passed", "failed"):
            # Unexpected status from validator (e.g., "passed" with unsupported claims)
            # Treat as failed if there are unsupported claims, else passed.
            if semantic_validation.get("unsupported"):
                semantic_validation["status"] = "failed"
            else:
                semantic_validation["status"] = "passed"
        # Log the validation outcome
        logger.info(
            "semantic validation status=%s unsupported_count=%d",
            semantic_validation.get("status"),
            len(semantic_validation.get("unsupported", [])),
        )

    except Exception as exc:
        semantic_validation = {
            "status": "unavailable",
            "error": str(exc),
            "results": [],
            "supported": [],
            "partially_supported": [],
            "unsupported": [],
            "uncertain": [],
        }
        logger.exception("semantic validation failed: %s", exc)

    # Report explicit limitations when web research was needed but unavailable,
    # while preserving any valid graph evidence already retrieved.  Graph
    # evidence remains in retrieval_res and is still fed to synthesis below.
    limitations = []
    followup_evidences = []
    for item in (research_again or {}).get("final_results", []):
        followup_evidences.extend(
            item.get("result", {}).get("evidences", []) or []
        )
    web_attempted = bool(analyse_gaps.get("gaps"))
    if web_attempted and not followup_evidences:
        limitations.append(
            "Web search was attempted to fill research gaps but returned no "
            "usable evidence; findings rely on graph evidence only."
        )
    if research_mode == "web_only":
        limitations.append(
            "Research ran in web-only mode (Neo4j graph unavailable); graph-"
            "sourced evidence is not included."
        )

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
        "deterministic_findings": deterministic_findings,
        "limitations": limitations,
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


_ABSENCE_PHRASES = (
    "no evidence",
    "insufficient evidence",
    "evidence is absent",
    "entirely absent",
    "cannot be evaluated",
    "cannot be assessed",
    "no direct",
    "lack of evidence",
    "does not document",
)


def _entity_from_source(source_title: str | None) -> str:
    """Extract an entity name from an evidence source title.

    Handles titles like ``"Alphabet Inc. Form 10-K (fiscal year ended...)"``
    by returning ``"Alphabet Inc"``, and falls back to the leading
    capitalised words when no legal suffix is present.
    """
    if not source_title:
        return "unknown"
    title = str(source_title).strip()
    match = re.match(
        r"^([A-Z][a-zA-Z]+(?:\s+[A-Z][a-zA-Z]+)*?)\s+"
        r"(?:Inc\.?|Corporation|Corp\.?|Ltd\.?|LLC|plc|SA|NV|AG)\b",
        title,
    )
    if match:
        return match.group(1)
    match = re.match(r"^([A-Z][a-zA-Z]+(?:\s+[A-Z][a-zA-Z]+)?)", title)
    if match:
        return match.group(1)
    return "unknown"


def _score_key(ev: dict) -> float:
    """Return the best available ranking score for an evidence record."""
    rerank = ev.get("rerank_score")
    if rerank is not None:
        return rerank
    score = ev.get("score")
    return score if score is not None else -1.0


_GENERIC_SOURCE_TOKENS = {
    "unknown", "key", "powerpoint", "form", "presentation", "document",
    "report", "file", "slide", "the", "a", "an", "note", "excerpt",
}


def _is_generic_source_token(token: str) -> bool:
    """True when a source-derived token is not a recognizable company name.

    Used to avoid dropping findings whose source title is generic/ambiguous
    (e.g. "Key Takeaways", "PowerPoint Presentation") where we cannot prove
    the finding belongs to a different entity.
    """
    if not token:
        return True
    token = str(token).strip().lower()
    if token in _GENERIC_SOURCE_TOKENS:
        return True
    # Treat a leading generic word (e.g. "Key Takeaways", "PowerPoint
    # Presentation") as ambiguous rather than a company name.
    return token.split()[0] in _GENERIC_SOURCE_TOKENS


def _mentions_any_entity(text: str, entity_set: list[str]) -> bool:
    lowered = (text or "").lower()
    return any(e and e.lower() in lowered for e in entity_set)


def _evidence_relevant_to_entities(ev: dict, entity_set: list[str]) -> bool:
    """Return True when an evidence record is about one of the query entities.

    Conservative by design: a finding is dropped only when it can be positively
    attributed to a *different* company (via structured ``entity_names`` or a
    recognizable source-title company) AND does not mention any query entity.
    Ambiguous/generic sources and anything mentioning a query entity are kept,
    so comparative/multi-entity queries are not broken and no finding is
    dropped merely for lacking a company name.
    """
    if not entity_set:
        return True
    ents_lower = {e.lower() for e in entity_set if e}

    # Structured entity attribution (from graph/entity retrieval).
    ev_entities = ev.get("entity_names") or []
    if ev_entities:
        if any(str(x).lower() in ents_lower for x in ev_entities):
            return True
        # Has attribution but none match: only drop if the source also clearly
        # identifies a different company; otherwise keep (ambiguous).
        src_ent = _entity_from_source(ev.get("source_title"))
        if src_ent and not _is_generic_source_token(src_ent) \
                and src_ent.lower() not in ents_lower:
            return False
        return True

    # No structured attribution: use the source title company and text.
    src_ent = _entity_from_source(ev.get("source_title"))
    text = " ".join(
        str(ev.get(k) or "") for k in ("text", "evidence_text", "source_title")
    )
    if _mentions_any_entity(text, entity_set):
        return True
    if src_ent and not _is_generic_source_token(src_ent) \
            and src_ent.lower() not in ents_lower:
        return False
    return True


def _extract_key_findings(
    retrieval_res: dict,
    research_again: dict,
    entities: list[str] | None = None,
) -> list[dict]:
    """Build a lightweight, provenance-preserving key-findings list from
    retrieval results for synthesis context.

    Mirrors the authoritative artifact extraction in research_adapter but is
    scoped to synthesis: top evidence per task, with claim/detail, evidence id,
    source title and source url preserved.

    Selection is entity-diversity aware: instead of taking the top N evidence
    records purely by score (which can systematically crowd out lower-scoring
    but relevant entities such as Amazon when Alphabet scores marginally
    higher), the best evidence per entity is chosen first, then the top N
    across entities are returned. This preserves the same evidence count and
    token budget while ensuring multiple companies/dimensions are represented.

    When ``entities`` (the plan's target entities) is provided, candidates are
    first filtered to those entities so a single-company report cannot absorb
    cross-company findings (e.g. Microsoft/NVIDIA evidence) that keyword/vector
    retrieval may return alongside the target entity. Comparative queries pass
    all compared entities, so their findings are preserved.
    """
    findings: list[dict] = []
    seen: set[str] = set()
    entity_set = [str(e) for e in (entities or []) if e]

    def _ingest(results: dict) -> None:
        if not isinstance(results, dict):
            return
        # research_again stores results under "final_results".
        tasks = results.get("completed_tasks") or results.get("final_results") or []
        if not isinstance(tasks, list):
            tasks = []
        for task in tasks:
            if not isinstance(task, dict):
                continue
            result = task.get("result", {}) or {}
            evidences = result.get("evidences") or []
            if isinstance(evidences, dict):
                evidences = list(evidences.values())
            evidences = [e for e in evidences if isinstance(e, dict)]
            # Scope to the query entities so cross-company evidence that keyword/
            # vector retrieval may return alongside the target entity cannot
            # become key findings in a single-company report. Comparative plans
            # pass all compared entities, so their evidence is retained.
            if entity_set:
                evidences = [e for e in evidences
                             if _evidence_relevant_to_entities(e, entity_set)]
            evidences.sort(key=_score_key, reverse=True)

            # Entity-diversity aware selection: pick the best evidence per
            # entity, then take the top N across entities. This ensures
            # lower-scoring entities (e.g. Amazon) are not crowded out by
            # marginally higher-scoring ones (e.g. Alphabet).
            entity_best: dict[str, dict] = {}
            for ev in evidences:
                eid = ev.get("evidence_id")
                if not eid or str(eid) in seen:
                    continue
                entity = _entity_from_source(ev.get("source_title"))
                current = entity_best.get(entity)
                if current is None:
                    entity_best[entity] = ev
                else:
                    if _score_key(ev) > _score_key(current):
                        entity_best[entity] = ev

            candidates = sorted(
                entity_best.values(),
                key=_score_key,
                reverse=True,
            )[:4]

            for ev in candidates:
                eid = ev.get("evidence_id")
                if not eid or str(eid) in seen:
                    continue
                seen.add(str(eid))
                expanded = ev.get("expanded_context") or {}
                claims = expanded.get("claims") or []
                if isinstance(claims, dict):
                    claims = list(claims.values())
                if claims and isinstance(claims[0], dict):
                    cl = claims[0]
                    detail = (
                        cl.get("description")
                        or cl.get("claim_description")
                        or ev.get("text")
                        or ""
                    )
                    claim_id = cl.get("claim_id") or str(eid)
                    sources = expanded.get("sources") or []
                    src = (
                        sources[0]
                        if isinstance(sources, list) and sources
                        else {}
                    )
                    source_title = src.get("source_title") or src.get("title")
                    source_url = src.get("source_url") or src.get("url")
                else:
                    detail = ev.get("text") or ev.get("evidence_text") or ""
                    claim_id = str(eid)
                    source_title = None
                    source_url = None
                # Fall back to top-level source fields when expanded_context
                # does not carry them (e.g. normalized web evidence).
                if not source_title:
                    source_title = ev.get("source_title")
                if not source_url:
                    source_url = ev.get("source_url")
                if not detail:
                    continue
                findings.append(
                    {
                        "claim_id": claim_id,
                        "detail": detail,
                        "evidence_ids": [str(eid)],
                        "citation_indices": [],
                        "source_title": source_title,
                        "source_url": source_url,
                    }
                )

    _ingest(retrieval_res)
    _ingest(research_again)
    return findings[:8]


def _synthesis_claims_absence(report: str) -> bool:
    text = (report or "").lower()
    return any(phrase in text for phrase in _ABSENCE_PHRASES)


def _synthesis_contradiction_hint(
    final_report: str, key_findings: list[dict]
) -> str | None:
    """Return a correction instruction if the narrative claims a dimension
    lacks evidence while validated key findings exist, else None."""
    if not key_findings:
        return None
    if not _synthesis_claims_absence(final_report):
        return None
    return (
        "The previous draft claimed some dimensions lacked evidence, but "
        "validated key findings were supplied in the context. Rewrite the "
        "report to incorporate those findings (with their evidence IDs and "
        "sources), classify each as a directly supported fact, source-reported "
        "claim, derived comparison, or missing/incomparable metric, and do not "
        "declare any dimension unsupported when a validated finding addresses it."
    )


def _build_evidence_lookup(
    retrieval_res: dict, research_again: dict
) -> dict[str, dict]:
    """Index evidence records by evidence_id from retrieval and follow-up results.

    Returns a dict mapping evidence_id -> evidence record so key findings can
    be validated against actual evidence before being injected into a report.
    """
    lookup: dict[str, dict] = {}

    def _ingest(results: dict) -> None:
        if not isinstance(results, dict):
            return
        tasks = results.get("completed_tasks") or results.get("final_results") or []
        if not isinstance(tasks, list):
            tasks = []
        for task in tasks:
            if not isinstance(task, dict):
                continue
            result = task.get("result", {}) or {}
            evidences = result.get("evidences") or []
            if isinstance(evidences, dict):
                evidences = list(evidences.values())
            for ev in evidences:
                if not isinstance(ev, dict):
                    continue
                eid = str(ev.get("evidence_id") or "")
                if eid and eid not in lookup:
                    lookup[eid] = ev

    _ingest(retrieval_res)
    _ingest(research_again)
    return lookup


def _supported_key_findings(
    key_findings: list[dict], evidence_lookup: dict[str, dict]
) -> list[dict]:
    """Return only key findings whose evidence IDs resolve to actual evidence records.

    A finding is included only when at least one of its evidence IDs is present
    in the evidence collection.  Rerank scores are not used as a filter
    criterion — they are relevance scores, not factual verification.
    """
    supported: list[dict] = []
    for f in key_findings or []:
        if not isinstance(f, dict):
            continue
        evidence_ids = f.get("evidence_ids") or []
        if not evidence_ids:
            continue
        if any(str(eid) in evidence_lookup for eid in evidence_ids):
            supported.append(f)
    return supported


def _deterministic_contradiction_safeguard(
    final_report: str,
    key_findings: list[dict],
    evidence_lookup: dict[str, dict],
) -> str:
    """Deterministically correct contradictions without additional LLM calls.

    If the narrative claims a dimension lacks evidence while validated,
    evidence-backed key findings exist, append a clearly labelled "Verified
    Findings" section with finding details and evidence citations.  Does not
    perform fragile string replacement and does not fabricate numbers, sources,
    comparisons, or conclusions.

    Only findings whose evidence IDs resolve to actual evidence records are
    injected.  Findings with unresolvable evidence IDs are silently skipped.
    """
    if not final_report:
        return final_report

    supported = _supported_key_findings(key_findings, evidence_lookup)
    if not supported:
        return final_report

    text_lower = final_report.lower()
    has_absence = any(phrase in text_lower for phrase in _ABSENCE_PHRASES)
    if not has_absence:
        return final_report

    lines: list[str] = ["\n## Verified Findings", ""]
    lines.append(
        "The following evidence-backed findings address dimensions the report "
        "characterizes as unsupported. Each finding cites its underlying "
        "evidence record directly."
    )
    lines.append("")

    count = 0
    for f in supported:
        if count >= 8:
            break
        count += 1

        detail = f.get("detail") or ""
        if not detail:
            continue

        evidence_ids = f.get("evidence_ids") or []
        claim_id = f.get("claim_id") or f.get("id") or ""

        # Resolve source title/URL from the underlying evidence record.
        source_title = f.get("source_title") or ""
        source_url = f.get("source_url") or ""
        for eid in evidence_ids:
            rec = evidence_lookup.get(str(eid))
            if rec:
                if not source_title:
                    source_title = rec.get("source_title") or ""
                if not source_url:
                    source_url = rec.get("source_url") or ""
                break

        lines.append(f"- {detail}")
        if evidence_ids:
            citation = ", ".join(f"[{eid}]" for eid in evidence_ids)
            lines.append(f"  Evidence: {citation}")
        if claim_id:
            lines.append(f"  Finding ID: {claim_id}")
        if source_title or source_url:
            src_parts = [p for p in (source_title, source_url) if p]
            lines.append(f"  Source: {' | '.join(src_parts)}")
        lines.append("")

    return final_report.rstrip() + "\n" + "\n".join(lines)
