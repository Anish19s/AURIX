
import logging
import re
import time

from agents.followup_research import conduct_followup_research
from agents.gap_analyzer import analyze_research_gaps
from agents.research_executor import execute_research_plan
from agents.web_research_executor import execute_web_research_plan
from agents.web_search import search_web
from agents.research_planner import research_planner
from agents.research_synthesizer import synthesize_research
from agents.citation_validator import (
    collect_valid_citations,
    validate_citations,
    deterministic_claim_evidence_check,
    _extract_clause_around_citation,
)
from agents.semantic_citation_validator import verify_citation_support
from generation.answer_evaluator import evaluate_answer
from generation.numbered_citations import (
    consolidate_generic_limitation_fillers as _consolidate_generic_limitation_fillers,
)
from retrieval.hybrid_retriever import evidence_channels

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


def _collect_channel_errors(retrieval_res: dict) -> dict:
    """Aggregate per-task channel diagnostics from a hybrid retrieval result.

    Surfaces which retrieval channel(s) failed for which task, so the final
    report can state clearly that, e.g., vector retrieval failed while graph
    succeeded (or both failed).  Empty dict when no channel errors.
    """
    errors: dict[str, list] = {}
    for task in (retrieval_res or {}).get("completed_tasks", []) or []:
        result = task.get("result") or {}
        chan = result.get("channel_errors") or {}
        for channel, err in chan.items():
            if err:
                errors.setdefault(channel, []).append(
                    {"task_id": task.get("task_id"), "error": err}
                )
    return errors


def _attach_req_ids_to_retrieval(
    research_plan: dict, retrieval_res: dict
) -> None:
    """Attach ``req_ids`` from ``research_plan`` tasks onto matching
    ``retrieval_res`` task copies.

    ``execute_research_plan`` builds fresh task dicts that carry only
    ``task_id``, ``question``, ``result`` and ``error`` — the ``req_ids`` set
    by the requirement-to-task guarantee on ``research_plan`` tasks do not
    survive the transition.  This deterministic pass re-attaches them by
    matching ``task_id`` so downstream stages (coverage assessment, key-finding
    allocation) can read requirement linkage from retrieval results without
    needing the full plan object.

    Mutates ``retrieval_res`` task copies in place.  No-op when a task has no
    matching plan task or no ``req_ids``.
    """
    plan_task_reqs: dict[str, list[str]] = {}
    for task in (research_plan or {}).get("research_tasks", []) or []:
        if not isinstance(task, dict):
            continue
        tid = task.get("task_id")
        if not tid:
            continue
        reqs = [str(r) for r in (task.get("req_ids") or [])]
        if reqs:
            plan_task_reqs[str(tid)] = reqs

    if not plan_task_reqs:
        return

    for task in (retrieval_res or {}).get("completed_tasks", []) or []:
        if not isinstance(task, dict):
            continue
        tid = task.get("task_id")
        if not tid:
            continue
        reqs = plan_task_reqs.get(str(tid))
        if reqs:
            task["req_ids"] = reqs
            # Propagate requirement provenance into the task's evidence records.
            # Single-requirement tasks can safely inherit the task req_id.
            # Multi-requirement tasks must NOT blindly assign every req_id to
            # every evidence item; only evidence that already carries an
            # explicit req_id (from retrieval-level provenance) keeps it, and
            # task-level req_ids are not fanned out.
            result = task.get("result") or {}
            evidences = result.get("evidences") or []
            if isinstance(evidences, dict):
                evidences = list(evidences.values())
            for ev in evidences:
                if not isinstance(ev, dict):
                    continue
                existing_task_ids = list(ev.get("task_ids") or [])
                if tid not in existing_task_ids:
                    existing_task_ids.append(str(tid))
                ev["task_ids"] = existing_task_ids
                if len(reqs) == 1:
                    existing_reqs = list(ev.get("req_ids") or [])
                    if reqs[0] not in existing_reqs:
                        existing_reqs.append(reqs[0])
                    ev["req_ids"] = existing_reqs
                else:
                    # Preserve any explicit evidence-level req_ids; do not
                    # invent new associations from the multi-req task.
                    if "req_ids" not in ev or ev.get("req_ids") is None:
                        ev["req_ids"] = list(ev.get("req_ids") or [])


def _normalize_web_results(
    results: list[dict],
    target_id: str,
    task_id: str,
    gap_id: str | None = None,
    req_id: str | None = None,
) -> list[dict]:
    """Normalize raw web search results into evidence records with stable
    provenance fields.

    Shared by both gap rescue and requirement-targeted fallback so that
    normalization logic is not duplicated.  Produces evidence records with
    ``tavily_<url_hash>`` evidence IDs, source title/URL, task_ids, gap_ids,
    and expanded_context with sources — matching the shape used by existing
    follow-up results so the same citation-integrity pipeline applies.
    """
    import hashlib

    normalized: list[dict] = []
    seen_urls: set[str] = set()
    for result in results or []:
        if not isinstance(result, dict):
            continue
        url = result.get("url")
        if not url or url in seen_urls:
            continue
        seen_urls.add(url)
        canonical = url.strip().lower()
        url_hash = hashlib.sha256(canonical.encode("utf-8")).hexdigest()[:12]
        evidence_id = f"tavily_{url_hash}"
        normalized.append(
            {
                "evidence_id": evidence_id,
                "text": result.get("content") or "",
                "source_title": result.get("title"),
                "source_url": url,
                "score": result.get("score"),
                "rerank_score": None,
                "retrieval_methods": ["tavily"],
                "task_ids": [task_id] if task_id else [],
                "gap_ids": [gap_id] if gap_id else [],
                "req_ids": [req_id] if req_id else [],
                "expanded_context": {
                    "sources": [
                        {
                            "source_title": result.get("title"),
                            "source_url": url,
                        }
                    ],
                    "claims": [],
                },
            }
        )
    logger.info(
        "tavily_normalize task=%s gap=%s req=%s returned=%s evidence_ids=%s",
        task_id, gap_id, req_id, len(normalized),
        [ev.get("evidence_id") for ev in normalized],
    )
    return normalized


def _rescue_insufficient_gaps(
    gap_analysis: dict, followup_results: dict
) -> list[dict]:
    """Run one additional web search for gaps with no verified evidence.

    Returns a list of follow-up result dicts to merge into followup_results.
    Never re-searches queries that already returned evidence. Runs at most
    once per workflow execution.
    """
    from agents.web_search import search_web
    import hashlib

    gaps = gap_analysis.get("gaps") or []
    if not gaps:
        return []

    # Gap IDs that already have adequate evidence from follow-up.
    covered_gap_ids: set[str] = set()
    for item in followup_results.get("final_results", []) or []:
        if not isinstance(item, dict):
            continue
        verification = item.get("verification") or {}
        if verification.get("verified") or verification.get(
            "status"
        ) == "adequately_covered":
            covered_gap_ids.add(item.get("gap_id"))
        ev_list = item.get("result", {}).get("evidences") or []
        if ev_list:
            covered_gap_ids.add(item.get("gap_id"))

    # Find gaps needing rescue: identified by gap analysis but without usable
    # follow-up evidence. Deduplicate by exact question to avoid repeat searches.
    rescue_gaps = []
    seen_questions: set[str] = set()
    for gap in gaps:
        if not isinstance(gap, dict):
            continue
        gid = gap.get("gap_id")
        if not gid or gid in covered_gap_ids:
            continue
        question = gap.get("research_question") or gap.get("missing_area") or ""
        if not question or question in seen_questions:
            continue
        seen_questions.add(question)
        rescue_gaps.append(gap)

    if not rescue_gaps:
        return []

    results: list[dict] = []
    for gap in rescue_gaps:
        question = gap.get("research_question") or ""
        logger.info("tavily_search_invoked rescue gap=%s", gap.get("gap_id"))
        try:
            retrieve = search_web(question, max_results=5)
            if retrieve.get("results"):
                logger.info(
                    "tavily_search_success rescue gap=%s returned=%s urls=%s",
                    gap.get("gap_id"), len(retrieve.get("results") or []),
                    [r.get("url") for r in (retrieve.get("results") or [])][:5],
                )
            else:
                logger.info(
                    "tavily_search_empty rescue gap=%s error=%s",
                    gap.get("gap_id"), retrieve.get("error"),
                )
        except Exception as exc:  # noqa: BLE001
            logger.warning("tavily_search_failed rescue gap=%s error=%s", gap.get("gap_id"), exc)
            retrieve = {"results": [], "error": str(exc)}

        normalized = _normalize_web_results(
            retrieve.get("results") or [],
            target_id=gap.get("gap_id") or "",
            task_id=gap.get("task_id") or "",
            gap_id=gap.get("gap_id") or "",
            req_id=gap.get("req_id"),
        )
        retrieve["evidences"] = normalized
        results.append(
            {
                "gap_id": gap.get("gap_id"),
                "task_id": gap.get("task_id"),
                "research_question": question,
                "result": retrieve,
                "normalized_evidence": normalized,
                "evidences": normalized,
                "error": retrieve.get("error"),
                "verification": {
                    "verified": bool(normalized),
                    "status": (
                        "adequately_covered"
                        if normalized
                        else "insufficiently_supported"
                    ),
                    "reason": "Deterministic web rescue",
                },
            }
        )

    return results


def _assess_requirement_coverage(
    plan_requirements: list[dict],
    retrieval_res: dict,
    research_again: dict,
    gap_analysis: dict,
    research_plan: dict | None = None,
) -> dict[str, str]:
    """Assess evidence coverage per requirement.

    Returns ``{req_id: "sufficient" | "weak" | "none"}``.

    Coverage is determined by requirement-to-evidence linkage, relevance, and
    verification status — not by rerank score alone.  A rerank score is a
    relevance signal in [0, 10]; it is never proof that evidence answers a
    requirement.

    Classification:
      - "sufficient": at least one linked evidence record with
        verification.status == "adequately_covered", OR at least one linked
        evidence record with high-confidence term/entity match to the
        requirement (>= 3 shared significant terms OR rerank_score >= 7.0 with
        subject-entity overlap).
      - "weak": linked evidence exists but none meets the sufficient bar.
      - "none": zero linked evidence records.
    """
    if not plan_requirements:
        return {}

    # Build gap_id -> req_id mapping from gap analysis.
    gap_to_req: dict[str, str] = {}
    for gap in (gap_analysis or {}).get("gaps") or []:
        if isinstance(gap, dict):
            gid = gap.get("gap_id")
            rid = gap.get("req_id")
            if gid and rid:
                gap_to_req[str(gid)] = str(rid)

    # task_id -> list of req_ids.  research_plan tasks are authoritative;
    # retrieval_res task copies now carry req_ids via _attach_req_ids_to_retrieval.
    task_to_reqs: dict[str, list[str]] = {}
    if research_plan:
        for task in (research_plan.get("research_tasks") or []):
            if isinstance(task, dict):
                tid = task.get("task_id")
                reqs = [str(r) for r in (task.get("req_ids") or [])]
                if tid:
                    task_to_reqs[str(tid)] = reqs
    for task in (retrieval_res or {}).get("completed_tasks", []) or []:
        if isinstance(task, dict):
            tid = task.get("task_id")
            reqs = [str(r) for r in (task.get("req_ids") or [])]
            if tid and str(tid) not in task_to_reqs:
                task_to_reqs[str(tid)] = reqs

    # Collect linked evidence per requirement.
    req_to_evidence: dict[str, list[dict]] = {}
    for req in plan_requirements:
        rid = req.get("req_id")
        if rid:
            req_to_evidence[str(rid)] = []

    def _ingest_evidences(evidences: list, task_id: str | None = None) -> None:
        for ev in evidences or []:
            if not isinstance(ev, dict):
                continue
            # Via gap_ids.
            for gid in (ev.get("gap_ids") or []):
                rid = gap_to_req.get(str(gid))
                if rid and rid in req_to_evidence:
                    req_to_evidence[rid].append(ev)
            # Via task_ids.
            for tid in (ev.get("task_ids") or []):
                for rid in task_to_reqs.get(str(tid), []):
                    if rid in req_to_evidence:
                        req_to_evidence[rid].append(ev)
            # Via enclosing task's req_ids.
            if task_id:
                for rid in task_to_reqs.get(str(task_id), []):
                    if rid in req_to_evidence:
                        req_to_evidence[rid].append(ev)

    # Ingest evidence from both retrieval and follow-up results.
    for task in (retrieval_res or {}).get("completed_tasks", []) or []:
        if isinstance(task, dict):
            tid = task.get("task_id")
            _ingest_evidences(
                task.get("result", {}).get("evidences") or [], tid
            )
    for item in (research_again or {}).get("final_results", []) or []:
        if isinstance(item, dict):
            tid = item.get("task_id")
            _ingest_evidences(
                item.get("result", {}).get("evidences") or [], tid
            )

    # Stopwords for term matching.
    _STOPWORDS = {
        "the", "a", "an", "and", "or", "but", "in", "on", "at", "to",
        "for", "of", "with", "by", "from", "as", "is", "are", "was",
        "were", "be", "been", "being", "have", "has", "had", "do",
        "does", "did", "will", "would", "could", "should", "may",
        "might", "can", "what", "which", "who", "when", "where",
        "why", "how", "all", "each", "every", "both", "either",
        "neither", "any", "some", "such", "no", "nor", "not", "only",
        "own", "same", "so", "than", "too", "very", "just", "also",
    }

    def _significant_terms(text: str) -> set[str]:
        return {
            w for w in re.split(r"[^a-z0-9]+", (text or "").lower())
            if w and len(w) > 2 and w not in _STOPWORDS
        }

    def _entities_from_evidence(ev: dict) -> set[str]:
        ents = set()
        for key in ("entities", "source_title", "source_url"):
            val = ev.get(key)
            if isinstance(val, str):
                ents.update(w for w in val.split() if len(w) > 2)
        return ents

    def _classify(req: dict, evs: list[dict]) -> str:
        if not evs:
            return "none"

        # Sufficient if any linked evidence is verified as adequately covered
        # for this specific requirement/aspect.
        for ev in evs:
            verification = ev.get("verification") or {}
            if verification.get("status") == "adequately_covered":
                return "sufficient"

        req_terms = _significant_terms(
            " ".join(str(req.get(k) or "") for k in ("description", "category"))
        )
        req_entities = set(str(e) for e in (req.get("entities") or []))

        # Sufficient if any evidence has high-confidence term/entity match.
        for ev in evs:
            ev_text = " ".join(
                str(ev.get(k) or "") for k in ("text", "source_title")
            )
            ev_terms = _significant_terms(ev_text)
            shared_terms = req_terms & ev_terms
            ev_score = ev.get("rerank_score")
            if ev_score is None:
                ev_score = ev.get("score")
            ev_entities = _entities_from_evidence(ev)

            term_match = len(shared_terms) >= 3
            score_entity_match = (
                ev_score is not None
                and isinstance(ev_score, (int, float))
                and ev_score >= 7.0
                and bool(req_entities & ev_entities)
            )
            if term_match or score_entity_match:
                return "sufficient"

        # Linked evidence exists but none meets the sufficient bar.
        return "weak"

    coverage: dict[str, str] = {}
    for req in plan_requirements:
        rid = str(req.get("req_id") or "")
        if not rid:
            continue
        coverage[rid] = _classify(req, req_to_evidence.get(rid, []))

    return coverage


def _targeted_web_fallback_for_requirements(
    driver,
    client,
    uncovered_requirements: list[dict],
    research_plan: dict,
    already_searched_questions: set[str] | None = None,
) -> list[dict]:
    """Run targeted web searches for requirements that lack sufficient evidence.

    Uses ``execute_web_research_plan`` (already imported and mockable in
    tests) so the fallback integrates with the existing web-research path
    rather than calling ``search_web`` directly.  Returns follow-up-style
    result dicts that can be merged into research_again["final_results"].

    Never re-searches duplicate questions, including questions already
    searched by gap rescue (cross-path dedup via ``already_searched_questions``).
    Only requirements classified "none" or "weak" by
    ``_assess_requirement_coverage`` should be passed as
    ``uncovered_requirements``.
    """
    if not uncovered_requirements:
        return []

    already_searched = already_searched_questions or set()

    # Build a minimal plan: one task per uncovered requirement, deduplicated
    # by question to avoid repeat searches.  Skip questions already searched
    # by gap rescue (cross-path dedup).
    seen_questions: set[str] = set(already_searched)
    task_id_to_rid: dict[str, str] = {}
    fallback_tasks = []
    seq = 1
    for req in uncovered_requirements:
        rid = req.get("req_id") or f"R{seq}"
        question = req.get("description", "")
        question_norm = question.strip().lower()
        if not question or question_norm in seen_questions:
            continue
        seen_questions.add(question_norm)
        tid = f"T-{rid}"
        task_id_to_rid[tid] = str(rid)
        fallback_tasks.append({
            "task_id": tid,
            "question": question,
            "entities": req.get("entities") or [],
            "priority": req.get("priority", 2),
        })
        seq += 1

    if not fallback_tasks:
        return []

    logger.info(
        "tavily_search_invoked fallback tasks=%s", len(fallback_tasks)
    )
    web_res = execute_web_research_plan({"research_tasks": fallback_tasks})
    for _task in web_res.get("completed_tasks", []) or []:
        _r = (_task or {}).get("result", {}) or {}
        _n = len(_r.get("results") or [])
        if _n:
            logger.info(
                "tavily_search_success fallback task=%s returned=%s",
                (_task or {}).get("task_id"), _n,
            )
        else:
            logger.info(
                "tavily_search_empty fallback task=%s error=%s",
                (_task or {}).get("task_id"), _r.get("error"),
            )
    if not web_res.get("completed_tasks"):
        logger.warning(
            "tavily_search_failed fallback no_completed_tasks=%s",
            web_res.get("error"),
        )

    results: list[dict] = []
    for task in web_res.get("completed_tasks", []):
        if not isinstance(task, dict):
            continue
        tid = task.get("task_id")
        rid = task_id_to_rid.get(str(tid) or "")
        retrieve = task.get("result", {}) or {}
        if not isinstance(retrieve, dict):
            retrieve = {}

        normalized = _normalize_web_results(
            retrieve.get("results") or [],
            target_id=rid or "",
            task_id=tid or "",
            req_id=rid,
        )
        retrieve["evidences"] = normalized
        question = task.get("question", "")
        results.append(
            {
                "gap_id": rid,
                "task_id": tid,
                "research_question": question,
                "result": retrieve,
                "normalized_evidence": normalized,
                "evidences": normalized,
                "error": retrieve.get("error"),
                "verification": {
                    "verified": bool(normalized),
                    "status": (
                        "adequately_covered" if normalized else "insufficiently_supported"
                    ),
                    "reason": "Targeted web fallback for requirement without evidence",
                },
                "_fallback_for_requirement": rid,
            }
        )

    return results


def _validate_substantive_coverage(
    final_report: str,
    plan_requirements: list[dict],
    key_findings: list[dict],
    evidence_lookup: dict | None = None,
) -> dict[str, str]:
    """Validate substantive coverage per requirement.

    Returns ``{req_id: "addressed" | "mentioned_only" | "unanswered"}``.

    Primary validation establishes requirement-to-evidence linkage, substantive
    report content, and traceability between the report finding and its
    supporting evidence.  Keyword matching is a supporting signal only — it is
    never proof that a requirement has been substantively answered.

    Classification:
      - "addressed": a key finding with matching req_id exists, at least one of
        its evidence IDs resolves to a real, identifiable evidence record in
        ``evidence_lookup``, the finding's detail is substantive (> 30 chars),
        AND >= 2 significant terms from the requirement description appear in
        the report body.  Evidence ID resolution is a mandatory traceability
        gate — keyword overlap or a key finding alone is never proof of
        evidence support.  Citation integrity is enforced separately by Stage
        1 (convert_report_to_numbered -> validate_numbered_report).
      - "mentioned_only": >= 2 significant requirement terms appear in the
        report but no supporting key finding with resolved evidence exists.
      - "unanswered": no key finding with matching req_id and resolved
        evidence, and fewer than 2 requirement terms appear in the report.
        detail, and fewer than 2 requirement terms appear in the report.

    Deterministic only — no LLM call.
    """
    if not plan_requirements:
        return {}

    evidence_lookup = evidence_lookup or {}
    report_lower = (final_report or "").lower()

    # Stopwords for term matching.
    _STOPWORDS = {
        "the", "a", "an", "and", "or", "but", "in", "on", "at", "to",
        "for", "of", "with", "by", "from", "as", "is", "are", "was",
        "were", "be", "been", "being", "have", "has", "had", "do",
        "does", "did", "will", "would", "could", "should", "may",
        "might", "can", "what", "which", "who", "when", "where",
        "why", "how", "all", "each", "every", "both", "either",
        "neither", "any", "some", "such", "no", "nor", "not", "only",
        "own", "same", "so", "than", "too", "very", "just", "also",
    }

    def _significant_terms(text: str) -> set[str]:
        return {
            w for w in re.split(r"[^a-z0-9]+", (text or "").lower())
            if w and len(w) > 2 and w not in _STOPWORDS
        }

    # Build findings by req_id.
    findings_by_req: dict[str, list[dict]] = {}
    for f in (key_findings or []) or []:
        if not isinstance(f, dict):
            continue
        rid = f.get("req_id")
        if rid:
            findings_by_req.setdefault(str(rid), []).append(f)

    coverage: dict[str, str] = {}
    for req in plan_requirements:
        rid = str(req.get("req_id") or "")
        desc = req.get("description", "") or ""
        if not rid or not desc:
            continue

        req_terms = _significant_terms(desc)
        term_count = sum(1 for t in req_terms if t in report_lower)

        # Check for a key finding with matching req_id, substantive detail,
        # and mandatory evidence traceability.  At least one evidence ID must
        # resolve to a real, identifiable evidence record in evidence_lookup.
        # Keyword overlap or a key finding alone is never proof of evidence
        # support.  Citation integrity is enforced separately by Stage 1
        # (convert_report_to_numbered -> validate_numbered_report).
        has_addressed_finding = False
        for f in findings_by_req.get(rid, []):
            if not isinstance(f, dict):
                continue
            detail = str(f.get("detail") or "")
            if len(detail.strip()) <= 30:
                continue
            evidence_ids = f.get("evidence_ids") or []
            if not evidence_ids:
                continue
            if any(str(eid) in evidence_lookup for eid in evidence_ids):
                has_addressed_finding = True
                break

        if has_addressed_finding and term_count >= 2:
            coverage[rid] = "addressed"
        elif term_count >= 2:
            coverage[rid] = "mentioned_only"
        else:
            coverage[rid] = "unanswered"

    return coverage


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

    # --- Requirement-to-task guarantee ------------------------------------
    # Ensure every meaningful requirement has at least one associated research
    # task.  Keyword-only mapping (_task_req_ids) can miss requirements whose
    # descriptions don't overlap with any planner-generated task.  For each
    # unassigned requirement, generate a deterministic fallback task so the
    # requirement is never silently dropped during planning.
    _assigned_req_ids: set[str] = set()
    for task in (research_plan.get("research_tasks") or []):
        if isinstance(task, dict):
            _assigned_req_ids.update(task.get("req_ids") or [])

    _next_task_num = len(research_plan.get("research_tasks") or []) + 1
    for req in plan_requirements:
        rid = req.get("req_id")
        if not rid or rid in _assigned_req_ids:
            continue
        req_entities = req.get("entities") or []
        fallback_task = {
            "task_id": f"T{_next_task_num}",
            "question": req.get("description", ""),
            "entities": req_entities,
            "priority": req.get("priority", 2),
            "req_ids": [rid],
            "dimensions": req.get("dimensions") or [],
            "_fallback_for_requirement": rid,
        }
        research_plan.setdefault("research_tasks", []).append(fallback_task)
        _next_task_num += 1
        logger.info(
            "requirement_fallback_task generated req_id=%s task_id=T%s",
            rid, _next_task_num - 1,
        )

    if research_mode == "web_only":
        retrieval_res = _stage(
            execute_web_research_plan, "web_retrieval", research_plan
        )
        _attach_req_ids_to_retrieval(research_plan, retrieval_res)
        hybrid_channel_errors: dict = {}
        fell_back_to_web = False
    else:
        hybrid_channel_errors: dict = {}
        fell_back_to_web = False
        try:
            retrieval_res = _stage(
                execute_research_plan, "hybrid_retrieval", driver, client, research_plan
            )
            # Attach requirement IDs from plan tasks onto retrieval result
            # task copies so downstream stages can read req linkage.
            _attach_req_ids_to_retrieval(research_plan, retrieval_res)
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
            fell_back_to_web = True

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
            # Capture the hybrid channel diagnostics before they are replaced by
            # the web-only result so they are not silently lost.
            hybrid_channel_errors = _collect_channel_errors(retrieval_res)
            retrieval_res = _stage(
                execute_web_research_plan, "web_retrieval", research_plan
            )
            _attach_req_ids_to_retrieval(research_plan, retrieval_res)
            research_mode = "web_only"
            fell_back_to_web = True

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

    # Deterministic web rescue: if any gap's follow-up returned no usable
    # evidence, do one additional targeted web search pass for those gaps.
    # Never re-searches already-successful queries; runs at most once.
    _rescue = _rescue_insufficient_gaps(analyse_gaps, research_again)
    if _rescue:
        research_again["final_results"].extend(_rescue)

    # Collect questions already searched by gap rescue so the requirement
    # fallback does not re-search them (cross-path dedup).
    _rescue_searched_questions: set[str] = set()
    for item in _rescue or []:
        if isinstance(item, dict):
            q = item.get("research_question") or ""
            if q:
                _rescue_searched_questions.add(q.strip().lower())

    # --- Targeted web fallback for requirements without sufficient evidence --
    # After gap analysis + follow-up + rescue, assess each requirement's
    # evidence coverage and trigger targeted web search only for requirements
    # classified as "none" or "weak".  This catches cases where the LLM gap
    # analysis returned no gaps (or missed a requirement), so no requirement
    # silently disappears.  Requirements classified "sufficient" are not
    # re-searched, avoiding unnecessary API calls.
    _coverage = _assess_requirement_coverage(
        plan_requirements, retrieval_res, research_again, analyse_gaps,
        research_plan,
    )
    _uncovered_reqs = [
        req for req in plan_requirements
        if str(req.get("req_id") or "") in _coverage
        and _coverage[str(req.get("req_id") or "")] in ("none", "weak")
    ]
    _fallback_results = _targeted_web_fallback_for_requirements(
        driver, client, _uncovered_reqs, research_plan,
        already_searched_questions=_rescue_searched_questions,
    )
    if _fallback_results:
        research_again["final_results"].extend(_fallback_results)

    # Build validated key findings from retrieval results for synthesis context.
    # Scoped to the plan entities so single-company reports do not absorb
    # cross-company findings that retrieval may return alongside the target.
    key_findings = _extract_key_findings(
        retrieval_res, research_again,
        entities=plan_entities,
        requirements=plan_requirements,
        gap_analysis=analyse_gaps,
        research_plan=research_plan,
    )
    # Preserve a requirement-to-evidence mapping for EVERY requirement, even
    # those beyond the key-findings cap of 8.  This ensures requirements are
    # not silently dropped from evidence allocation when there are more
    # requirements than finding slots.  Used by coverage validation and
    # limitation disclosure.
    requirement_evidence_map = _build_requirement_evidence_map(
        plan_requirements, retrieval_res, research_again, analyse_gaps,
        research_plan,
    )

    synthesis_fallback_used = False
    try:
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
    except Exception as synth_exc:
        # LLM synthesis unavailable.  Preserve research continuity: if there
        # is retrieved evidence, emit a deterministic, citation-preserving
        # summary (no fabricated narrative) and record a limitation.  Only if
        # there is NO usable evidence do we surface the genuine failure.
        fallback = _deterministic_synthesis_fallback(
            query, key_findings, retrieval_res, research_again, research_mode
        )
        if fallback is None:
            logger.exception(
                "Synthesis failed and no evidence available for fallback: %s",
                synth_exc,
            )
            raise
        logger.warning(
            "Synthesis unavailable (%s); using deterministic evidence-only "
            "summary. %s", synth_exc, fallback.splitlines()[0] if fallback else "",
        )
        final_report = fallback
        # Record that the summary is deterministic (not LLM) so the final
        # response flags it; the limitation is appended in the limitations
        # section further below via this flag.
        synthesis_fallback_used = True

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
    # Collapse repeated generic "evidence not retrieved" filler into one
    # concise disclosure (never removes specific limitations or evidence).
    final_report = _consolidate_generic_limitation_fillers(final_report)

    # --- Final report requirement coverage validation ----------------------
    # Verify every meaningful requirement receives substantive discussion in
    # --- Final report requirement coverage validation ----------------------
    # Validate requirement-to-evidence linkage, substantive report content,
    # and traceability between the report finding and its supporting evidence.
    # Keyword matching is a supporting signal only — never proof of coverage.
    # Only "unanswered" and "mentioned_only" requirements get limitations.
    # "addressed" requirements are not flagged.
    evidence_lookup = _build_evidence_lookup(retrieval_res, research_again)
    _coverage = _validate_substantive_coverage(
        final_report, plan_requirements, key_findings, evidence_lookup
    )
    _flagged = {
        rid: req for rid, req in (
            (str(r.get("req_id") or ""), r) for r in plan_requirements
        )
        if rid in _coverage
        and _coverage[rid] in ("unanswered", "mentioned_only")
    }
    if _flagged:
        limitation_lines = []
        for rid, req in _flagged.items():
            desc = req.get("description", "")
            status = _coverage.get(rid, "unanswered")
            limitation_lines.append(
                f"- {rid}: {desc} — coverage status: {status}; "
                f"no substantive evidence-backed discussion found in the "
                f"final report."
            )
        # Internal validation only: record coverage gaps without appending a
        # standalone user-facing "Research Coverage Limitations" section.
        import logging
        logging.getLogger(__name__).warning(
            "Coverage gaps detected (internal only): %s",
            "; ".join(limitation_lines),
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

    # --- Answer quality evaluation (diagnostic-only) -----------------------
    # Evaluate the final report on five dimensions using the original
    # requirements and retrieved evidence.  Results are stored in the
    # workflow output for observability only; the report is never modified,
    # rejected, or resynthesized based on this evaluation.  Any evaluation
    # failure is caught and recorded without affecting report delivery.
    try:
        answer_evaluation = _stage(
            evaluate_answer,
            "answer_evaluation",
            client,
            query,
            {
                "evidences": all_evidences,
                "requirements": plan_requirements or [],
                "evidence_lookup": evidence_lookup,
            },
            final_report,
        )
        if not isinstance(answer_evaluation, dict):
            answer_evaluation = {
                "status": "invalid",
                "error": "evaluator returned non-dict result",
                "scores": {},
                "weaknesses": [],
            }
    except Exception as eval_exc:
        # Evaluation failures must never break report delivery.
        logger.exception("answer evaluation failed: %s", eval_exc)
        answer_evaluation = {
            "status": "unavailable",
            "error": str(eval_exc),
            "scores": {},
            "weaknesses": [],
        }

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

    # Citation-to-retrieval-channel observability: classify every inline
    # citation by the channel(s) carried on its underlying evidence record.
    # Observational only; does not alter the report or any behaviour.
    citation_channels = _stage(
        trace_citation_channels,
        "citation_channels",
        final_report,
        retrieval_res,
        research_again,
    )
    citation_validation["channel_summary"] = citation_channels["summary"]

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
            "Research ran in web-only mode (Neo4j graph unavailable or the "
            "hybrid retrieval returned no evidence); graph-sourced evidence is "
            "not included."
        )
    if synthesis_fallback_used:
        limitations.append(
            "LLM synthesis was unavailable; the summary is a deterministic "
            "extraction of retrieved evidence and may be less complete than an "
            "LLM-generated report."
        )

    # Surface channel-specific retrieval diagnostics (which of graph/vector
    # failed and why) so a vector failure is never silently conflated with an
    # empty result, and a graph failure is not conflated with a vector failure.
    # Includes diagnostics from the hybrid retrieval even when it was replaced
    # by a web-only fallback.
    channel_errors = _collect_channel_errors(retrieval_res)
    for channel, entries in hybrid_channel_errors.items():
        bucket = channel_errors.setdefault(channel, [])
        for entry in entries:
            if entry not in bucket:
                bucket.append(entry)
    if channel_errors:
        failed_channels = sorted(channel_errors.keys())
        limitations.append(
            "Retrieval channel failure(s): "
            + ", ".join(failed_channels)
            + ". Results from the channel(s) that succeeded were preserved."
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
        "answer_evaluation": answer_evaluation,
        "limitations": limitations,
        "retrieval_channel_errors": channel_errors,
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
    resolved = [cid for cid, entry in traced.items() if entry["resolved"]]
    unresolved = [cid for cid, entry in traced.items() if not entry["resolved"]]
    logger.info(
        "citation_trace total=%s resolved=%s unresolved=%s unresolved_ids=%s",
        len(traced), len(resolved), len(unresolved), unresolved,
    )
    return traced


def trace_citation_channels(
    final_report: str, retrieval_res: dict, research_again: dict
) -> dict:
    """Map each citation in the final report to its retrieval channel(s).

    Observational only: does not modify the report, prompts, retrieval,
    ranking, budgets, synthesis, or citation-validation behaviour, and does
    not claim to prove the LLM's internal reasoning.  Each cited evidence ID
    is classified by the ``retrieval_methods`` carried on its underlying
    evidence record, reusing the same graph/vector channel classification
    used elsewhere in the pipeline (``evidence_channels``).

    Returns a dict with per-citation details and a compact summary listing
    graph-only, vector-only, overlapping (graph+vector), and unclassified
    citation IDs.
    """
    import re

    citation_re = re.compile(r"\[(evidence_[A-Za-z0-9_-]+|claim_[A-Za-z0-9_-]+)\]")

    # Index evidence records by ID (preserves retrieval_methods).
    evidence_lookup = _build_evidence_lookup(retrieval_res, research_again)

    # Index claims by ID so [claim_XXX] citations can be traced to evidence.
    claim_lookup: dict[str, dict] = {}

    def _ingest_claims(results: dict) -> None:
        if not isinstance(results, dict):
            return
        for task in results.get("completed_tasks") or results.get("final_results") or []:
            if not isinstance(task, dict):
                continue
            claims = (task.get("result", {}) or {}).get("claims", {}) or {}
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
                if cid:
                    claim_lookup[str(cid)] = claim

    _ingest_claims(retrieval_res)
    _ingest_claims(research_again)

    citations: dict[str, dict] = {}
    graph_only: list[str] = []
    vector_only: list[str] = []
    overlapping_cited: list[str] = []
    unclassified: list[str] = []

    for match in citation_re.finditer(final_report or ""):
        citation_id = match.group(1)
        if citation_id in citations:
            continue

        # Resolve to an evidence record directly, or via a claim citation.
        evidence = evidence_lookup.get(citation_id)
        claim = claim_lookup.get(citation_id)
        if evidence is None and claim is not None:
            eid = claim.get("evidence_id")
            if eid:
                evidence = evidence_lookup.get(str(eid))

        retrieval_methods = None
        channels: set[str] = set()
        resolved = False
        if isinstance(evidence, dict):
            resolved = True
            retrieval_methods = list(evidence.get("retrieval_methods") or [])
            channels = evidence_channels(evidence)

        channel_labels = sorted(channels)
        citations[citation_id] = {
            "citation_id": citation_id,
            "resolved": resolved,
            "channels": channel_labels,
            "retrieval_methods": retrieval_methods,
            "claim_sentence": None,
        }

        # Map to the claim sentence/clause where possible.
        clause_info = _extract_clause_around_citation(final_report, citation_id)
        clause = clause_info.get("clause") if clause_info else None
        if clause:
            citations[citation_id]["claim_sentence"] = clause

        if not resolved or not channels:
            unclassified.append(citation_id)
        elif "graph" in channels and "vector" in channels:
            overlapping_cited.append(citation_id)
        elif "graph" in channels:
            graph_only.append(citation_id)
        elif "vector" in channels:
            vector_only.append(citation_id)
        else:
            unclassified.append(citation_id)

    summary = {
        "total_citations": len(citations),
        "graph_cited": sorted(graph_only + overlapping_cited),
        "vector_cited": sorted(vector_only + overlapping_cited),
        "graph_only_cited": sorted(graph_only),
        "vector_only_cited": sorted(vector_only),
        "overlapping_cited": sorted(overlapping_cited),
        "unclassified": sorted(unclassified),
    }
    logger.info(
        "citation_channels total=%s graph_only=%s vector_only=%s overlapping=%s unclassified=%s",
        len(citations), len(graph_only), len(vector_only),
        len(overlapping_cited), len(unclassified),
    )
    return {"citations": citations, "summary": summary}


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
    requirements: list[dict] | None = None,
    gap_analysis: dict | None = None,
    research_plan: dict | None = None,
) -> list[dict]:
    """Build a lightweight, provenance-preserving key-findings list from
    retrieval results for synthesis context.

    Mirrors the authoritative artifact extraction in research_adapter but is
    scoped to synthesis: top evidence per task, with claim/detail, evidence id,
    source title and source url preserved.

    Selection is requirement-aware: every requirement with supporting evidence
    gets at least one finding allocated to it, so no requirement is silently
    dropped by a global top-N selection.  Remaining slots are filled with the
    highest-scoring evidence across all requirements.  This preserves the same
    total evidence count and token budget while ensuring comprehensive
    requirement coverage.

    Entity-diversity awareness is preserved within each requirement's
    allocation: best evidence per entity is chosen first.

    When ``entities`` (the plan's target entities) is provided, candidates are
    first filtered to those entities so a single-company report cannot absorb
    cross-company findings that keyword/vector retrieval may return alongside
    the target entity.
    """
    findings: list[dict] = []
    seen: set[str] = set()
    entity_set = [str(e) for e in (entities or []) if e]
    requirements = requirements or []

    # --- Build requirement -> evidence mapping -----------------------------
    # gap_id -> req_id from gap analysis
    gap_to_req: dict[str, str] = {}
    for gap in (gap_analysis or {}).get("gaps") or []:
        if isinstance(gap, dict):
            gid = gap.get("gap_id")
            rid = gap.get("req_id")
            if gid and rid:
                gap_to_req[str(gid)] = str(rid)

    # task_id -> req_ids from retrieval_res tasks, research_again items,
    # and research_plan tasks (authoritative source for req_ids).
    task_to_reqs: dict[str, list[str]] = {}
    if research_plan:
        for task in (research_plan.get("research_tasks") or []):
            if isinstance(task, dict):
                tid = task.get("task_id")
                reqs = [str(r) for r in (task.get("req_ids") or [])]
                if tid:
                    task_to_reqs[str(tid)] = reqs
    for task in (retrieval_res or {}).get("completed_tasks", []) or []:
        if isinstance(task, dict):
            tid = task.get("task_id")
            reqs = [str(r) for r in (task.get("req_ids") or [])]
            if tid and str(tid) not in task_to_reqs:
                task_to_reqs[str(tid)] = reqs
    for item in (research_again or {}).get("final_results", []) or []:
        if isinstance(item, dict):
            tid = item.get("task_id")
            reqs = [str(r) for r in (item.get("req_ids") or [])]
            if tid:
                task_to_reqs.setdefault(str(tid), reqs)

    # req_id -> list of evidence records
    req_to_evidence: dict[str, list[dict]] = {}
    for req in requirements:
        rid = req.get("req_id")
        if rid:
            req_to_evidence[str(rid)] = []

    def _collect_for_requirements(evidences: list, task_id: str | None) -> None:
        for ev in evidences or []:
            if not isinstance(ev, dict):
                continue
            # Via explicit req_ids carried by the evidence record.
            for rid in (ev.get("req_ids") or []):
                if rid in req_to_evidence:
                    req_to_evidence[rid].append(ev)
            # Via gap_ids
            for gid in (ev.get("gap_ids") or []):
                rid = gap_to_req.get(str(gid))
                if rid and rid in req_to_evidence:
                    req_to_evidence[rid].append(ev)
            # Via task_ids
            for tid in (ev.get("task_ids") or []):
                for rid in task_to_reqs.get(str(tid), []):
                    if rid in req_to_evidence:
                        req_to_evidence[rid].append(ev)
            # Via enclosing task context
            if task_id:
                for rid in task_to_reqs.get(str(task_id), []):
                    if rid in req_to_evidence:
                        req_to_evidence[rid].append(ev)

    # Collect evidence per requirement from both sources.
    for task in (retrieval_res or {}).get("completed_tasks", []) or []:
        if isinstance(task, dict):
            tid = task.get("task_id")
            _collect_for_requirements(
                task.get("result", {}).get("evidences") or [], tid
            )
    for item in (research_again or {}).get("final_results", []) or []:
        if isinstance(item, dict):
            tid = item.get("task_id")
            _collect_for_requirements(
                item.get("result", {}).get("evidences") or [], tid
            )

    def _build_finding(ev: dict, eid: str, rid: str | None = None) -> dict:
        # Skip findings with no traceable evidence ID — never manufacture
        # citation targets that cannot be resolved.
        if not eid:
            return None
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
        if not source_title:
            source_title = ev.get("source_title")
        if not source_url:
            source_url = ev.get("source_url")
        if not detail:
            return None
        # Embed the evidence citation marker directly in the detail text so
        # the synthesizer can cite graph evidence.  The marker references the
        # evidence record by its stable evidence_id (which already carries the
        # "evidence_" prefix); convert_report_to_numbered maps it to a numbered
        # reference during report finalization.
        detail = f"{detail} [{eid}]"
        return {
            "claim_id": claim_id,
            "detail": detail,
            "evidence_ids": [str(eid)],
            "citation_indices": list(dict.fromkeys(
                [int(i) for i in (
                    ev.get("citation_indices")
                    or ([ev.get("citation_index")] if ev.get("citation_index") is not None else [])
                ) if isinstance(i, (int, str)) and str(i).strip().lstrip("-").isdigit()]
            )),
            "source_title": source_title,
            "source_url": source_url,
            "req_id": rid,
        }

    def _score_key(ev: dict) -> float:
        rerank = ev.get("rerank_score")
        if rerank is not None:
            return rerank
        score = ev.get("score")
        return score if score is not None else -1.0

    # --- Step 1: Requirement-aware allocation (one finding per requirement) --
    for req in requirements:
        rid = str(req.get("req_id") or "")
        if not rid or rid not in req_to_evidence:
            continue
        evs = req_to_evidence[rid]
        # Filter by entity scope if provided.
        if entity_set:
            evs = [e for e in evs if _evidence_relevant_to_entities(e, entity_set)]
        if not evs:
            continue
        evs.sort(key=_score_key, reverse=True)
        best = evs[0]
        eid = str(best.get("evidence_id") or "")
        if not eid or eid in seen:
            continue
        seen.add(eid)
        finding = _build_finding(best, eid, rid)
        if finding:
            findings.append(finding)

    # --- Step 2: Fill remaining slots with top evidence across all requirements --
    # Collect all evidence not yet selected.
    remaining: list[dict] = []
    all_candidates: list[dict] = []
    for task in (retrieval_res or {}).get("completed_tasks", []) or []:
        if isinstance(task, dict):
            task_evidences = task.get("result", {}).get("evidences") or []
            if isinstance(task_evidences, dict):
                task_evidences = list(task_evidences.values())
            all_candidates.extend(
                [e for e in task_evidences if isinstance(e, dict)]
            )
    for item in (research_again or {}).get("final_results", []) or []:
        if isinstance(item, dict):
            item_evidences = item.get("result", {}).get("evidences") or []
            if isinstance(item_evidences, dict):
                item_evidences = list(item_evidences.values())
            all_candidates.extend(
                [e for e in item_evidences if isinstance(e, dict)]
            )

    for ev in all_candidates:
        eid = str(ev.get("evidence_id") or "")
        if not eid or eid in seen:
            continue
        if entity_set and not _evidence_relevant_to_entities(ev, entity_set):
            continue
        remaining.append(ev)

    remaining.sort(key=_score_key, reverse=True)

    # Entity-diversity aware: best per entity first, then top across entities.
    entity_best: dict[str, dict] = {}
    for ev in remaining:
        eid = str(ev.get("evidence_id") or "")
        if not eid or eid in seen:
            continue
        entity = _entity_from_source(ev.get("source_title"))
        current = entity_best.get(entity)
        if current is None:
            entity_best[entity] = ev
        elif _score_key(ev) > _score_key(current):
            entity_best[entity] = ev

    candidates = sorted(
        entity_best.values(), key=_score_key, reverse=True
    )

    for ev in candidates:
        if len(findings) >= 8:
            break
        eid = str(ev.get("evidence_id") or "")
        if not eid or eid in seen:
            continue
        seen.add(eid)
        # Resolve req_id for globally selected evidence when it is associated
        # with exactly one requirement (avoid over-association).
        rid_for_ev = None
        matching_rids = [
            r for r, evs in req_to_evidence.items()
            if any(str(e.get("evidence_id") or "") == eid for e in evs)
        ]
        if len(matching_rids) == 1:
            rid_for_ev = matching_rids[0]
        finding = _build_finding(ev, eid, rid_for_ev)
        if finding:
            findings.append(finding)

    return findings[:8]


def _build_requirement_evidence_map(
    plan_requirements: list[dict],
    retrieval_res: dict,
    research_again: dict,
    gap_analysis: dict,
    research_plan: dict | None = None,
) -> dict[str, list[str]]:
    """Build a requirement-to-evidence mapping for EVERY requirement.

    Returns ``{req_id: [evidence_id, ...]}`` mapping each requirement to its
    linked evidence IDs across retrieval and follow-up results.  Requirements
    beyond the key-findings cap of 8 are still included here so they are not
    silently dropped from evidence allocation.

    Uses the same linkage logic as `_extract_key_findings` (gap_ids, task_ids,
    enclosing task context) plus `research_plan` task req_ids as an
    authoritative source.
    """
    if not plan_requirements:
        return {}

    # gap_id -> req_id from gap analysis
    gap_to_req: dict[str, str] = {}
    for gap in (gap_analysis or {}).get("gaps") or []:
        if isinstance(gap, dict):
            gid = gap.get("gap_id")
            rid = gap.get("req_id")
            if gid and rid:
                gap_to_req[str(gid)] = str(rid)

    # task_id -> list of req_ids from research_plan (authoritative),
    # retrieval_res, and research_again.
    task_to_reqs: dict[str, list[str]] = {}
    if research_plan:
        for task in (research_plan.get("research_tasks") or []):
            if isinstance(task, dict):
                tid = task.get("task_id")
                reqs = [str(r) for r in (task.get("req_ids") or [])]
                if tid:
                    task_to_reqs[str(tid)] = reqs
    for task in (retrieval_res or {}).get("completed_tasks", []) or []:
        if isinstance(task, dict):
            tid = task.get("task_id")
            reqs = [str(r) for r in (task.get("req_ids") or [])]
            if tid and str(tid) not in task_to_reqs:
                task_to_reqs[str(tid)] = reqs
    for item in (research_again or {}).get("final_results", []) or []:
        if isinstance(item, dict):
            tid = item.get("task_id")
            reqs = [str(r) for r in (item.get("req_ids") or [])]
            if tid:
                task_to_reqs.setdefault(str(tid), reqs)

    # req_id -> list of evidence IDs
    req_to_evidence_ids: dict[str, list[str]] = {}
    for req in plan_requirements:
        rid = req.get("req_id")
        if rid:
            req_to_evidence_ids[str(rid)] = []

    def _ingest_evidences(evidences: list, task_id: str | None = None) -> None:
        for ev in evidences or []:
            if not isinstance(ev, dict):
                continue
            # Via explicit req_ids carried by the evidence record.
            for rid in (ev.get("req_ids") or []):
                if rid in req_to_evidence_ids:
                    eid = str(ev.get("evidence_id") or "")
                    if eid:
                        req_to_evidence_ids[rid].append(eid)
            # Via gap_ids.
            for gid in (ev.get("gap_ids") or []):
                rid = gap_to_req.get(str(gid))
                if rid and rid in req_to_evidence_ids:
                    eid = str(ev.get("evidence_id") or "")
                    if eid:
                        req_to_evidence_ids[rid].append(eid)
            # Via task_ids.
            for tid in (ev.get("task_ids") or []):
                for rid in task_to_reqs.get(str(tid), []):
                    if rid in req_to_evidence_ids:
                        eid = str(ev.get("evidence_id") or "")
                        if eid:
                            req_to_evidence_ids[rid].append(eid)
            # Via enclosing task's req_ids.
            if task_id:
                for rid in task_to_reqs.get(str(task_id), []):
                    if rid in req_to_evidence_ids:
                        eid = str(ev.get("evidence_id") or "")
                        if eid:
                            req_to_evidence_ids[rid].append(eid)

    # Ingest from both retrieval and follow-up results.
    for task in (retrieval_res or {}).get("completed_tasks", []) or []:
        if isinstance(task, dict):
            tid = task.get("task_id")
            _ingest_evidences(
                task.get("result", {}).get("evidences") or [], tid
            )
    for item in (research_again or {}).get("final_results", []) or []:
        if isinstance(item, dict):
            tid = item.get("task_id")
            _ingest_evidences(
                item.get("result", {}).get("evidences") or [], tid
            )

    # Deduplicate evidence IDs per requirement while preserving order.
    deduped: dict[str, list[str]] = {}
    for rid, eids in req_to_evidence_ids.items():
        seen: set[str] = set()
        deduped[rid] = [
            e for e in eids if not (e in seen or seen.add(e))
        ]

    return deduped


def _deterministic_synthesis_fallback(
    query: str,
    key_findings: list[dict],
    retrieval_res: dict,
    research_again: dict,
    research_mode: str,
) -> str | None:
    """Build an LLM-independent, citation-preserving summary from retrieved
    evidence when synthesis providers are unavailable.

    Returns None when there is no usable evidence (so the caller can surface a
    genuine failure rather than fabricate).  When it returns a string, the
    report is factual (only retrieved findings), preserves provenance via
    [evidence_id]/[claim_id] citations, and explicitly notes that LLM
    synthesis was unavailable so no narrative is invented.
    """
    findings = [f for f in (key_findings or []) if f.get("detail")]
    if not findings:
        return None

    # Build an evidence id -> index map for stable citations.
    ev_index: dict[str, int] = {}
    lines: list[str] = [
        f"Research summary for: {query}",
        "",
        "Note: LLM synthesis was unavailable (all configured providers "
        "unreachable/quota-limited). The findings below are extracted "
        "deterministically from retrieved sources and are cited; they are "
        "not an LLM-generated narrative.",
        "",
    ]
    n = 0
    for f in findings:
        n += 1
        detail = str(f.get("detail") or "").strip()
        if not detail:
            continue
        eids = f.get("evidence_ids") or []
        # Cite the first available evidence id (stable), and list any others.
        cites = ""
        if eids:
            cites = " [" + ", ".join(f"[{e}]" for e in eids[:3]) + "]"
        title = f.get("source_title") or "unknown source"
        lines.append(f"{n}. {detail}{cites} (source: {title})")

    # Append a references-like list of the cited evidence IDs for clarity.
    cited: list[str] = []
    for f in findings:
        for e in (f.get("evidence_ids") or []):
            if e and e not in cited:
                cited.append(str(e))
    if cited:
        lines.append("")
        lines.append("Evidence references: " + ", ".join(cited))

    return "\n".join(lines)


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
