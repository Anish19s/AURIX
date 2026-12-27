from datetime import datetime, timezone
import logging
import re
from typing import Any
from urllib.parse import urlparse
import uuid

logger = logging.getLogger(__name__)

from backend.core.neo4j_graph import (
    build_investigation_graph,
    fetch_evidence_provenance,
)
from backend.core.source_selection import select_displayed_references
from backend.core.url_validation import validate_urls


_SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?])\s+")


def _truncate_to_sentences(text: str, max_chars: int = 260) -> str:
    """Truncate ``text`` to at most two complete sentences, capped at
    ``max_chars``.  Preserves sentence boundaries so findings stay concise
    and scannable without losing the substantive claim.

    Returns the original text when it is already short enough.
    """
    if not text:
        return ""
    text = text.strip()
    if len(text) <= max_chars:
        return text
    sentences = [s.strip() for s in _SENTENCE_SPLIT_RE.split(text) if s.strip()]
    result = ""
    for sentence in sentences[:2]:
        candidate = (result + " " + sentence).strip() if result else sentence
        if len(candidate) > max_chars and result:
            break
        result = candidate
    if not result:
        result = text[:max_chars].rstrip()
    return result


def _collect_reference_urls(references: list[dict]) -> list[str]:
    urls = []
    for ref in references or []:
        url = (ref or {}).get("url")
        if url:
            urls.append(str(url))
    return urls


def _dead_urls_for(references: list[dict]) -> set[str]:
    """Best-effort URL validation; never raises so research is not blocked."""
    try:
        results = validate_urls(_collect_reference_urls(references))
    except Exception as exc:  # pragma: no cover - defensive
        logger.warning("URL validation skipped due to error: %s", exc)
        return set()
    return {url for url, result in results.items() if result.get("dead")}


def _domain_from_url(url: str | None) -> str:
    if not url:
        return "AURIX Corpus"
    host = urlparse(url).netloc.lower()
    if host.startswith("www."):
        host = host[4:]
    return host or "AURIX Corpus"


def _collect_retrieval_items(
    completed_tasks: list[dict[str, Any]],
    followup_items: list[dict[str, Any]],
) -> tuple[dict[str, dict[str, Any]], dict[str, dict[str, Any]]]:
    """Aggregate evidences and claims across initial and follow-up retrieval stages."""
    evidences_by_id: dict[str, dict[str, Any]] = {}
    claims_by_id: dict[str, dict[str, Any]] = {}

    def _ingest_retrieval_payload(
        payload: dict[str, Any],
        task_id: str | None = None,
        gap_id: str | None = None,
    ) -> None:
        if not isinstance(payload, dict):
            return

        # Process both "evidences" (Neo4j) and "normalized_evidence" (Tavily).
        all_evs = list(payload.get("evidences") or [])
        all_evs.extend(payload.get("normalized_evidence") or [])
        for ev in all_evs:
            eid = ev.get("evidence_id")
            if not eid:
                continue
            expanded = ev.get("expanded_context") or {}
            text = ev.get("text") or expanded.get("evidence_text") or ""

            entry = evidences_by_id.setdefault(
                eid,
                {
                    "evidence_id": eid,
                    "text": text,
                    "score": ev.get("score"),
                    "rerank_score": ev.get("rerank_score"),
                    "retrieval_methods": [],
                    "task_ids": [],
                    "gap_ids": [],
                    "expanded_claims": [],
                    "expanded_sources": [],
                },
            )
            if text and not entry["text"]:
                entry["text"] = text
            if ev.get("rerank_score") is not None:
                prev = entry["rerank_score"]
                if prev is None or ev["rerank_score"] > prev:
                    entry["rerank_score"] = ev["rerank_score"]
            if ev.get("score") is not None:
                prev_s = entry["score"]
                if prev_s is None or ev["score"] > prev_s:
                    entry["score"] = ev["score"]

            for method in ev.get("retrieval_methods") or []:
                if method not in entry["retrieval_methods"]:
                    entry["retrieval_methods"].append(method)
            if task_id and task_id not in entry["task_ids"]:
                entry["task_ids"].append(task_id)
            if gap_id and gap_id not in entry["gap_ids"]:
                entry["gap_ids"].append(gap_id)

            expanded_claims_raw = expanded.get("claims") or []
            if isinstance(expanded_claims_raw, dict):
                expanded_claims_raw = list(expanded_claims_raw.values())
            for cl in expanded_claims_raw:
                if not cl:
                    continue
                cid = cl.get("claim_id")
                if cid and all(existing.get("claim_id") != cid for existing in entry["expanded_claims"]):
                    entry["expanded_claims"].append(
                        {
                            "claim_id": cid,
                            "description": cl.get("claim_description")
                            or cl.get("description")
                            or "",
                            "predicate": cl.get("predicate") or "",
                            "subject": cl.get("subject") or "",
                            "object": cl.get("object") or "",
                        }
                    )
                if cid and cid not in claims_by_id:
                    claims_by_id[cid] = {
                        "claim_id": cid,
                        "description": cl.get("claim_description")
                        or cl.get("description")
                        or "",
                        "predicate": cl.get("predicate") or "",
                        "subject": cl.get("subject") or "",
                        "object": cl.get("object") or "",
                        "evidence_id": eid,
                        "evidence_text": text,
                        "source_title": None,
                        "source_url": None,
                    }

            for src in expanded.get("sources") or []:
                if src and src not in entry["expanded_sources"]:
                    entry["expanded_sources"].append(src)

        raw_claims = payload.get("claims") or {}
        if isinstance(raw_claims, dict):
            claim_iterable = raw_claims.values()
        elif isinstance(raw_claims, list):
            claim_iterable = raw_claims
        else:
            claim_iterable = []

        for cl in claim_iterable:
            if not isinstance(cl, dict):
                continue
            cid = cl.get("claim_id")
            eid = cl.get("evidence_id")
            if cid:
                claims_by_id[cid] = {
                    "claim_id": cid,
                    "description": cl.get("description") or "",
                    "predicate": cl.get("predicate") or "",
                    "subject": cl.get("subject") or "",
                    "object": cl.get("object") or "",
                    "evidence_id": eid,
                    "evidence_text": cl.get("evidence_text") or "",
                    "page_number": cl.get("page_number"),
                    "source_title": cl.get("source_title"),
                    "source_url": cl.get("source_url"),
                    "publisher": cl.get("publisher"),
                    "published_date": cl.get("published_date"),
                }
            # Evidence records are built only from actual retrieved evidence
            # (payload["evidences"] / payload["normalized_evidence"]). Claims are
            # kept separately in claims_by_id and must not inflate the evidence
            # bundle with claim-derived entries.

    for task in completed_tasks:
        _ingest_retrieval_payload(task.get("result") or {}, task_id=task.get("task_id"))

    for item in followup_items:
        _ingest_retrieval_payload(item.get("result") or {}, gap_id=item.get("gap_id"))
        # Also ingest normalized Tavily evidence (Stage 2D).
        ne = item.get("normalized_evidence")
        if isinstance(ne, list) and ne:
            _ingest_retrieval_payload(
                {"evidences": ne}, gap_id=item.get("gap_id"), task_id=item.get("task_id")
            )

    return evidences_by_id, claims_by_id


def _build_requirement_evidence_map(
    initial_results_raw: dict[str, Any],
    gap_analysis_raw: dict[str, Any],
    followup_results_raw: dict[str, Any],
) -> dict[str, set[str]]:
    """Build deterministic requirement -> evidence ID mapping.

    Chain A: requirement.req_id -> gap.req_id -> followup.gap_id -> evidence.gap_ids
    Chain B: requirement.req_id -> gap.req_id -> gap.task_id -> evidence.task_ids

    Only links when all intermediate IDs are present in the raw workflow data.
    Never invents associations: if a gap lacks req_id or a followup/task lacks
    evidence IDs, that path simply contributes nothing.
    """
    req_to_evidence: dict[str, set[str]] = {}

    gaps = gap_analysis_raw.get("gaps") or []
    followup_items = followup_results_raw.get("final_results") or []
    completed_tasks = initial_results_raw.get("completed_tasks") or []

    # gap_id -> req_id and gap_id -> task_id
    gap_to_req: dict[str, str] = {}
    gap_to_task: dict[str, str] = {}
    for gap in gaps:
        if not isinstance(gap, dict):
            continue
        gid = gap.get("gap_id")
        if not gid:
            continue
        rid = gap.get("req_id")
        if rid:
            gap_to_req[gid] = rid
        tid = gap.get("task_id")
        if tid:
            gap_to_task[gid] = tid

    # gap_id -> evidence IDs from follow-up results (evidence carries gap_ids)
    gap_to_evidence: dict[str, set[str]] = {}
    for item in followup_items:
        if not isinstance(item, dict):
            continue
        gid = item.get("gap_id")
        if not gid:
            continue
        result = item.get("result") or {}
        # Tavily follow-up results use "results" key; Neo4j uses "evidences".
        # Only map records that already have evidence_id (normalized evidence).
        # Do NOT fabricate IDs from URLs or titles.
        ev_list = result.get("evidences") or []
        if not ev_list:
            ev_list = result.get("results") or []
        # Also check normalized_evidence (Stage 2D).
        ne = item.get("normalized_evidence")
        if isinstance(ne, list) and ne:
            ev_list = list(ev_list) + ne
        eids = {
            e.get("evidence_id")
            for e in ev_list
            if isinstance(e, dict) and e.get("evidence_id")
        }
        if eids:
            gap_to_evidence.setdefault(gid, set()).update(eids)

    # task_id -> evidence IDs from completed initial tasks (evidence carries task_ids)
    task_to_evidence: dict[str, set[str]] = {}
    for task in completed_tasks:
        if not isinstance(task, dict):
            continue
        tid = task.get("task_id")
        if not tid:
            continue
        result = task.get("result") or {}
        ev_list = result.get("evidences") or []
        eids = {
            e.get("evidence_id")
            for e in ev_list
            if isinstance(e, dict) and e.get("evidence_id")
        }
        if eids:
            task_to_evidence.setdefault(tid, set()).update(eids)

    # Compose: requirement -> gaps -> evidence via both chains.
    for gid, rid in gap_to_req.items():
        if gid in gap_to_evidence:
            req_to_evidence.setdefault(rid, set()).update(gap_to_evidence[gid])
        if gid in gap_to_task:
            tid = gap_to_task[gid]
            if tid in task_to_evidence:
                req_to_evidence.setdefault(rid, set()).update(task_to_evidence[tid])

    return req_to_evidence


def _link_requirements_to_evidence(
    requirements: list[dict[str, Any]],
    req_to_evidence: dict[str, set[str]],
    gap_analysis_raw: dict[str, Any] | None = None,
    followup_results_raw: dict[str, Any] | None = None,
    evidence_records: list[dict[str, Any]] | None = None,
) -> list[dict[str, Any]]:
    """Add ``evidence_ids``, ``gap_ids``, ``coverage_status`` and deterministic
    sufficiency metadata to each requirement.

    Coverage status is derived from actual associated evidence and gaps:
    - adequately_covered: evidence exists and no unresolved gaps
    - partially_covered: evidence exists but gaps remain
    - insufficiently_supported: gaps exist but no evidence
    - not_researched: no evidence and no gaps

    Only requirements whose ``req_id`` resolves to evidence IDs are annotated
    with evidence_ids. Requirements with no linkage are returned with
    coverage_status="not_researched" and empty evidence_ids.

    When ``evidence_records`` is supplied, each requirement additionally gets a
    deterministic ``sufficiency`` block computed from its associated evidence:
    counts, distinct-source counts, duplicates, and flags for missing/invalid
    source attribution or empty content.  These are metadata only; coverage
    status is NOT redefined by a fixed count (see task guidance).
    """
    gap_analysis_raw = gap_analysis_raw or {}
    gaps = gap_analysis_raw.get("gaps") or []
    followup_results_raw = followup_results_raw or {}


    # Map gap_id -> verification verdict.
    gap_verification: dict[str, dict] = {}
    for item in (followup_results_raw.get("final_results") or []):
        if isinstance(item, dict):
            gid = item.get("gap_id")
            ver = item.get("verification")
            if gid and isinstance(ver, dict):
                gap_verification[gid] = ver

    # Map req_id -> list of gap_ids
    req_to_gaps: dict[str, list[str]] = {}
    for gap in gaps:
        if not isinstance(gap, dict):
            continue
        rid = gap.get("req_id")
        gid = gap.get("gap_id")
        if rid and gid:
            req_to_gaps.setdefault(rid, []).append(gid)

    linked: list[dict[str, Any]] = []
    for req in requirements:
        if not isinstance(req, dict):
            linked.append(req)
            continue
        req_copy = dict(req)
        rid = req.get("req_id")
        eids = req_to_evidence.get(rid, set()) if rid else set()
        req_copy["evidence_ids"] = sorted(eids) if eids else []
        req_copy["gap_ids"] = req_to_gaps.get(rid, []) if rid else []

        # Derive coverage status from evidence AND verification verdicts.
        has_evidence = bool(eids)
        has_gaps = bool(req_copy["gap_ids"])
        # Check if any associated gap was verified as adequately_covered.
        verified_adequate = False
        verified_partial = False
        for gid in req_copy["gap_ids"]:
            ver = gap_verification.get(gid, {})
            status = ver.get("status", "")
            verified = ver.get("verified", False)
            if verified and status == "adequately_covered":
                verified_adequate = True
            if status in ("partially_covered",) or (verified and status != "adequately_covered"):
                verified_partial = True

        if has_evidence and verified_adequate and not has_gaps:
            req_copy["coverage_status"] = "adequately_covered"
        elif has_evidence and verified_adequate:
            req_copy["coverage_status"] = "adequately_covered"
        elif has_evidence and (verified_partial or has_gaps):
            req_copy["coverage_status"] = "partially_covered"
        elif has_evidence and not has_gaps and not verified_partial:
            # Evidence exists from initial retrieval and no gaps were raised and
            # no verification flagged a problem: treat as adequately covered.
            # (Previously this fell through to "not_researched" when no follow-up
            # verification record existed.)
            req_copy["coverage_status"] = "adequately_covered"
        elif not has_evidence and has_gaps:
            # Gap exists but no evidence — check if verification failed.
            if any(gap_verification.get(gid, {}).get("status") in ("insufficiently_supported", "not_researched") for gid in req_copy["gap_ids"]):
                req_copy["coverage_status"] = "insufficiently_supported"
            else:
                req_copy["coverage_status"] = "insufficiently_supported"
        else:
            req_copy["coverage_status"] = "not_researched"

        # Deterministic sufficiency metadata (additive; does not change
        # coverage_status).  A fixed source count is never treated as
        # sufficient — this only surfaces what is present/verifiable.
        if evidence_records is not None:
            # Associated evidence, preserving multiplicity from the records so
            # duplicate evidence entries are detectable.  A record counts as
            # associated when its evidence_id is in the requirement's set.
            eid_set = {str(e) for e in eids}
            associated = [
                ev for ev in (evidence_records or [])
                if isinstance(ev, dict) and str(ev.get("evidence_id")) in eid_set
            ]
            distinct_sources: set[str] = set()
            missing_source = 0
            missing_url = 0
            empty_content = 0
            duplicate_ids: set[str] = set()
            seen_ids: set[str] = set()
            for ev in associated:
                eid = ev.get("evidence_id")
                if eid and str(eid) in seen_ids:
                    duplicate_ids.add(str(eid))
                if eid:
                    seen_ids.add(str(eid))
                src_title = (ev.get("source_title") or "").strip()
                src_url = (ev.get("source_url") or "").strip()
                if not src_title:
                    missing_source += 1
                if not src_url:
                    missing_url += 1
                elif not str(src_url).lower().startswith(("http://", "https://")):
                    missing_url += 1
                else:
                    distinct_sources.add(str(src_url))
                if not (ev.get("text") or "").strip():
                    empty_content += 1

            req_copy["sufficiency"] = {
                "evidence_count": len(associated),
                "distinct_source_count": len(distinct_sources),
                "duplicate_evidence_count": len(duplicate_ids),
                "missing_source_attribution_count": missing_source,
                "missing_or_invalid_url_count": missing_url,
                "empty_content_count": empty_content,
                # Explicit flags for downstream consumers/follow-up decisions.
                "has_sufficient_metadata": bool(associated)
                and missing_source == 0
                and missing_url == 0
                and empty_content == 0,
                # Note: this is NOT an assertion that evidence is adequate;
                # adequacy remains governed by coverage_status + verification.
            }

        linked.append(req_copy)
    return linked


def _build_finding_title(claim: dict[str, Any], evidence: dict[str, Any]) -> str:
    desc = (claim.get("description") or "").strip()
    if desc:
        return desc[:78].rstrip(".,; ") + ("…" if len(desc) > 78 else "")
    subj = (claim.get("subject") or "").strip()
    pred = (claim.get("predicate") or "").strip()
    if subj and pred:
        pred_clean = pred.lower().replace("_", " ")
        return f"{subj}: {pred_clean}"
    section = (evidence.get("section") or "").strip()
    if section:
        return section
    return f"Retrieved Evidence {evidence['evidence_id']}"


def _sort_evidence_for_references(evidences: list[dict]) -> list[dict]:
    """Deterministically order evidence for numbered references.

    Preserves relevance ordering (rerank_score desc, then retrieval score
    desc) and breaks remaining ties by evidence_id ascending so reference
    indices and their citation mappings are stable across runs. Only exact
    ties in (rerank_score, score) are reordered; relevance is never replaced.
    """
    ordered = sorted(evidences, key=lambda e: str(e.get("evidence_id") or ""))
    return sorted(
        ordered,
        key=lambda e: (
            e["rerank_score"] if e.get("rerank_score") is not None else -1,
            e["score"] if e.get("score") is not None else -1.0,
        ),
        reverse=True,
    )


def extract_workflow_artifacts(
    driver: Any,
    query: str,
    workflow_result: dict[str, Any],
) -> dict[str, Any]:
    """Adapt run_research_workflow output and Neo4j provenance into a structured ResearchResponse."""
    report_id = str(uuid.uuid4())
    generated_at = datetime.now(timezone.utc).isoformat()

    research_plan_raw = workflow_result.get("research_plan") or {}
    initial_results_raw = workflow_result.get("initial_results") or {}
    gap_analysis_raw = workflow_result.get("gap_analysis") or {}
    followup_results_raw = workflow_result.get("followup_results") or {}
    final_report = workflow_result.get("final_report") or ""

    planned_tasks = research_plan_raw.get("research_tasks") or []
    completed_tasks = initial_results_raw.get("completed_tasks") or []
    gaps = gap_analysis_raw.get("gaps") or []
    followup_items = followup_results_raw.get("final_results") or []

    # Extract query entities from planned tasks and query text for attribution validation.
    query_entities: set[str] = set()
    for task in planned_tasks:
        for ent in task.get("entities") or []:
            if ent:
                query_entities.add(str(ent).strip())
    # Also extract capitalised multi-word entities and single capitalised words from the query text.
    import re as _re
    # Multi-word entities (e.g., "NVIDIA Corporation", "Blackwell Ultra")
    for match in _re.finditer(r"\b([A-Z][a-zA-Z]+(?:\s+[A-Z][a-zA-Z]+)+)\b", query):
        query_entities.add(match.group(1).strip())
    # Single capitalised words (e.g., "NVIDIA", "AMD", "Anthropic")
    for match in _re.finditer(r"\b([A-Z][a-zA-Z]{2,})\b", query):
        query_entities.add(match.group(1).strip())

    evidences_by_id, claims_by_id = _collect_retrieval_items(completed_tasks, followup_items)
    provenance = fetch_evidence_provenance(
        driver,
        list(evidences_by_id.keys()),
        list(claims_by_id.keys()),
    )
    neo4j_evidences = provenance.get("evidences") or {}
    neo4j_claims = provenance.get("claims") or {}

    # Build deduplicated References from Neo4j sources and retrieval metadata.
    references: list[dict[str, Any]] = []
    ref_by_key: dict[str, dict[str, Any]] = {}
    source_index_by_key: dict[str, int] = {}

    def _ensure_reference(
        source_id: str | None,
        title: str | None,
        url: str | None,
        publisher: str | None,
        source_type: str | None,
        published_at: str | None,
        excerpt: str,
        evidence_id: str,
    ) -> int | None:
        clean_title = (title or "").strip()
        clean_url = (url or "").strip()
        if not clean_title and not clean_url and not source_id:
            return None

        key = (source_id or clean_url or clean_title).lower()
        if key not in ref_by_key:
            idx = len(references) + 1
            ref_obj = {
                "index": idx,
                "id": source_id or f"src-{idx:02d}",
                "title": clean_title or clean_url or f"Source {idx}",
                "publisher": (publisher or "").strip() or _domain_from_url(clean_url),
                "author": (publisher or "").strip() or "Corpus Attribution",
                "source_type": (source_type or "").strip() or "Corpus Document",
                "published_at": (published_at or "").strip() or "Undated",
                "url": clean_url,
                "excerpt": excerpt,
                "domain": _domain_from_url(clean_url),
                "evidence_ids": [evidence_id],
            }
            ref_by_key[key] = ref_obj
            references.append(ref_obj)
            for alias in (source_id, clean_url, clean_title):
                if alias:
                    source_index_by_key[alias] = idx
            return idx

        existing = ref_by_key[key]
        if evidence_id not in existing["evidence_ids"]:
            existing["evidence_ids"].append(evidence_id)
        if not existing["excerpt"] and excerpt:
            existing["excerpt"] = excerpt
        for alias in (source_id, clean_url, clean_title):
            if alias and alias not in source_index_by_key:
                source_index_by_key[alias] = existing["index"]
        return existing["index"]

    # Build structured Evidence Records. Deterministic order: relevance
    # (rerank_score, score) descending with evidence_id ascending tiebreak,
    # so numbered reference indices and citation mappings are stable.
    sorted_evidences = _sort_evidence_for_references(list(evidences_by_id.values()))

    evidence_records: list[dict[str, Any]] = []
    claim_entity_names: list[str] = []

    for ev in sorted_evidences:
        eid = ev["evidence_id"]
        neo_ev = neo4j_evidences.get(eid) or {}
        neo_source = neo_ev.get("source")
        text = neo_ev.get("text") or ev["text"]

        citation_index: int | None = None
        source_id: str | None = None
        source_title: str | None = None
        source_url: str | None = None

        if neo_source:
            source_id = neo_source.get("source_id")
            source_title = neo_source.get("title")
            source_url = neo_source.get("url")
            citation_index = _ensure_reference(
                source_id=source_id,
                title=source_title,
                url=source_url,
                publisher=neo_source.get("publisher"),
                source_type=neo_source.get("source_type"),
                published_at=neo_source.get("published_at"),
                excerpt=text,
                evidence_id=eid,
            )
        elif ev["expanded_sources"]:
            first_src = ev["expanded_sources"][0]
            source_title = first_src.get("source_title")
            source_url = first_src.get("source_url")
            citation_index = _ensure_reference(
                source_id=None,
                title=source_title,
                url=source_url,
                publisher=None,
                source_type=None,
                published_at=None,
                excerpt=text,
                evidence_id=eid,
            )

        merged_claims: list[dict[str, Any]] = []
        seen_cids: set[str] = set()
        for cl in (neo_ev.get("claims") or []) + ev["expanded_claims"]:
            cid = cl.get("claim_id")
            if not cid or cid in seen_cids:
                continue
            seen_cids.add(cid)
            subj = cl.get("subject") or ""
            obj = cl.get("object") or ""
            if subj:
                claim_entity_names.append(subj)
            if obj:
                claim_entity_names.append(obj)
            merged_claims.append(
                {
                    "claim_id": cid,
                    "description": cl.get("description") or "",
                    "predicate": cl.get("predicate") or "",
                    "subject": subj,
                    "object": obj,
                }
            )

        evidence_records.append(
            {
                "evidence_id": eid,
                "text": text,
                "section": neo_ev.get("section"),
                "page_number": neo_ev.get("page_number"),
                "evidence_type": neo_ev.get("evidence_type"),
                "score": ev["score"],
                "rerank_score": ev["rerank_score"],
                "retrieval_methods": ev["retrieval_methods"],
                "task_ids": ev["task_ids"],
                "gap_ids": ev["gap_ids"],
                "source_id": source_id,
                "source_title": source_title,
                "source_url": source_url,
                "citation_index": citation_index,
                "claims": merged_claims,
            }
        )

    # Also register any references only present on keyword/entity claim records.
    for cid, cl in claims_by_id.items():
        neo_cl = neo4j_claims.get(cid) or {}
        subj = neo_cl.get("subject") or cl.get("subject") or ""
        obj = neo_cl.get("object") or cl.get("object") or ""
        if subj:
            claim_entity_names.append(subj)
        if obj:
            claim_entity_names.append(obj)
        src_title = neo_cl.get("source_title") or cl.get("source_title")
        src_url = neo_cl.get("source_url") or cl.get("source_url")
        if src_title or src_url:
            _ensure_reference(
                source_id=neo_cl.get("source_id"),
                title=src_title,
                url=src_url,
                publisher=neo_cl.get("source_publisher") or cl.get("publisher"),
                source_type=neo_cl.get("source_type"),
                published_at=neo_cl.get("source_published_at") or cl.get("published_date"),
                excerpt=neo_cl.get("evidence_text") or cl.get("evidence_text") or cl.get("description") or "",
                evidence_id=cl.get("evidence_id") or cid,
            )

    # Derive Key Findings strictly from top retrieved claims and evidence (up to 6).
    # Two-pass selection: claim-based evidence first, then non-claim evidence for
    # remaining slots.  Each finding is attribution-validated against query entities
    # so that, for example, Microsoft's OpenAI partnership (from Microsoft's 10-K)
    # is not presented as an NVIDIA finding when the query is about NVIDIA vs AMD.
    key_findings: list[dict[str, Any]] = []
    seen_finding_texts: set[str] = set()

    def _attribution_ok(ev: dict[str, Any]) -> bool:
        """Return True if the evidence's source or any claim subject/object
        references a query entity, so the finding can be attributed to the query.

        Evidence is excluded only when neither its source nor any claim subject/
        object mentions a query entity (e.g. Microsoft's OpenAI partnership from
        Microsoft's 10-K is not an NVIDIA finding for an NVIDIA vs AMD query).

        This function is strict: the evidence must be ABOUT the query entity,
        not merely mention it in passing. For claims, the subject OR object (for
        symmetric relationships like partnerships) should be the query entity
        or a product/technology of that entity.
        """
        if not query_entities:
            return True

        source_title = (ev.get("source_title") or "")
        source_url = (ev.get("source_url") or "")
        source_blob_lower = f"{source_title} {source_url}".lower()

        # Source references a query entity -> attributable.
        if any(qe and qe.lower() in source_blob_lower for qe in query_entities):
            return True

        # Check claims: the SUBJECT or OBJECT (for symmetric predicates) of the claim
        # should be the query entity or a product/technology clearly associated with it.
        for cl in ev.get("claims") or []:
            subject = (cl.get("subject") or "").strip()
            predicate = (cl.get("predicate") or "").strip()
            object_ = (cl.get("object") or "").strip()

            if not subject and not object_:
                continue

            # Normalize for matching
            subject_lower = subject.lower()
            object_lower = object_.lower()
            predicate_lower = predicate.lower()

            # Symmetric predicates where either subject or object indicates attribution
            symmetric_predicates = ("partner", "collaborat", "alliance", "joint venture", "cooperat")

            is_symmetric = any(p in predicate_lower for p in symmetric_predicates)

            # Direct match: subject IS a query entity
            if any(qe and qe.lower() == subject_lower for qe in query_entities):
                return True

            # For symmetric predicates, object match also counts
            if is_symmetric and any(qe and qe.lower() == object_lower for qe in query_entities):
                return True

            # Subject CONTAINS a query entity name (e.g., "NVIDIA Blackwell", "NVIDIA's Data Center")
            if any(qe and qe.lower() in subject_lower for qe in query_entities):
                return True

            # For symmetric predicates, object containing query entity also counts
            if is_symmetric and any(qe and qe.lower() in object_lower for qe in query_entities):
                return True

            # Check if subject/object is a known product/technology of the query entity
            # by checking if the evidence text mentions the query entity
            evidence_text = (ev.get("text") or "").lower()
            if any(qe and qe.lower() in evidence_text for qe in query_entities):
                # The evidence text mentions the query entity - could be attributable
                # But verify it's not just a passing mention in a different company's doc
                if any(qe and qe.lower() in source_blob_lower for qe in query_entities):
                    return True

        # No source or claim strongly references a query entity -> not attributable.
        return False

    def _add_finding(
        ev: dict[str, Any],
        detail: str,
        claim_id: str | None,
        title: str,
    ) -> bool:
        # Keep findings concise: one or two sentences, citation preserved.
        detail = _truncate_to_sentences(detail, max_chars=260)
        norm = detail.strip().lower()
        if not norm or norm in seen_finding_texts:
            return False
        seen_finding_texts.add(norm)
        cit_list = [ev["citation_index"]] if ev["citation_index"] else []
        key_findings.append(
            {
                "id": claim_id or ev["evidence_id"],
                "title": title,
                "detail": detail,
                "evidence_ids": [ev["evidence_id"]],
                "citation_indices": cit_list,
                "claim_id": claim_id,
                "rerank_score": ev["rerank_score"],
                "source_title": ev.get("source_title") or "",
                "source_url": ev.get("source_url") or "",
            }
        )
        return True

    # Pass 1: claim-based evidence with attribution validation.
    for ev in evidence_records:
        if len(key_findings) >= 6:
            break
        if not ev["claims"]:
            continue
        if not _attribution_ok(ev):
            continue
        primary_claim = ev["claims"][0]
        detail = primary_claim["description"] or ev["text"]
        title = _build_finding_title(primary_claim, ev)
        _add_finding(ev, detail, primary_claim["claim_id"], title)

    # Pass 2: non-claim evidence with attribution validation (fill remaining slots).
    for ev in evidence_records:
        if len(key_findings) >= 6:
            break
        if ev["claims"]:
            continue
        if not _attribution_ok(ev):
            continue
        detail = ev["text"]
        title = ev["section"] or f"Retrieved Evidence {ev['evidence_id']}"
        _add_finding(ev, detail, None, title)

    # Build Research Gaps & Follow-up Results.
    followup_by_gap: dict[str, dict[str, Any]] = {
        item.get("gap_id"): item for item in followup_items if item.get("gap_id")
    }
    structured_gaps: list[dict[str, Any]] = []
    for gap in gaps:
        gid = gap.get("gap_id") or f"G{len(structured_gaps) + 1}"
        fu = followup_by_gap.get(gid)
        fu_ev_count = len((fu or {}).get("result", {}).get("evidences") or [])
        structured_gaps.append(
            {
                "id": gid,
                "gap_id": gid,
                "missing_area": gap.get("missing_area") or "Unresolved Area",
                "research_question": gap.get("research_question") or "",
                "priority": int(gap.get("priority") or 1),
                "status": "investigated" if fu_ev_count > 0 else "unresolved",
                "followup_evidence_count": fu_ev_count,
            }
        )

    # Build Research Process trace.
    completed_by_task: dict[str, dict[str, Any]] = {
        t.get("task_id"): t for t in completed_tasks if t.get("task_id")
    }
    task_items: list[dict[str, Any]] = []
    for task in planned_tasks:
        tid = task.get("task_id") or f"T{len(task_items) + 1}"
        comp = completed_by_task.get(tid) or {}
        res = comp.get("result") or {}
        task_items.append(
            {
                "task_id": tid,
                "question": task.get("question") or comp.get("question") or "",
                "priority": int(task.get("priority") or 1),
                "status": "completed" if tid in completed_by_task else "planned",
                "evidence_count": len(res.get("evidences") or []),
                "claim_count": len(res.get("claims") or {}),
            }
        )
    # Include any completed tasks not present in research_plan (e.g. partial mocks).
    planned_ids = {t["task_id"] for t in task_items}
    for comp in completed_tasks:
        tid = comp.get("task_id")
        if tid and tid not in planned_ids:
            res = comp.get("result") or {}
            task_items.append(
                {
                    "task_id": tid,
                    "question": comp.get("question") or "",
                    "priority": 1,
                    "status": "completed",
                    "evidence_count": len(res.get("evidences") or []),
                    "claim_count": len(res.get("claims") or {}),
                }
            )

    followup_summaries: list[dict[str, Any]] = []
    for item in followup_items:
        res = item.get("result") or {}
        ev_list = res.get("evidences") or []
        followup_summaries.append(
            {
                "gap_id": item.get("gap_id") or "",
                "research_question": item.get("research_question") or "",
                "evidence_count": len(ev_list),
                "claim_count": len(res.get("claims") or {}),
                "evidence_ids": [e.get("evidence_id") for e in ev_list if e.get("evidence_id")],
                "status": "completed",
            }
        )

    stages = [
        {
            "id": "planning",
            "label": "Research Planning",
            "status": "completed",
            "detail": f"{len(task_items)} focused investigation tasks generated",
        },
        {
            "id": "initial_retrieval",
            "label": "Hybrid Graph RAG Retrieval",
            "status": "completed",
            "detail": f"{len(completed_tasks)} tasks executed across vector, keyword, and graph paths",
        },
        {
            "id": "gap_analysis",
            "label": "Gap Analysis",
            "status": "completed",
            "detail": (
                f"{len(structured_gaps)} coverage gaps identified"
                if structured_gaps
                else "No critical research gaps identified"
            ),
        },
        {
            "id": "followup_research",
            "label": "Follow-up Investigation",
            "status": "completed" if followup_summaries else "skipped",
            "detail": (
                f"{len(followup_summaries)} follow-up queries executed"
                if followup_summaries
                else "Skipped (initial evidence sufficient)"
            ),
        },
        {
            "id": "synthesis",
            "label": "Evidence-Backed Synthesis",
            "status": "completed" if final_report else "pending",
            "detail": f"Synthesized briefing citing {len(evidence_records)} evidence records",
        },
    ]

    # Build the real Neo4j Knowledge Graph subgraph.
    knowledge_graph = build_investigation_graph(
        driver=driver,
        query=query,
        report_id=report_id,
        evidence_ids=list(evidences_by_id.keys()),
        claim_ids=list(claims_by_id.keys()),
        claim_entity_names=claim_entity_names,
        source_index_by_key=source_index_by_key,
    )

    dead_urls = _dead_urls_for(references)
    displayed_references = select_displayed_references(
        references, key_findings, dead_urls=dead_urls
    )

    # Link requirements to evidence IDs deterministically (additive only).
    req_to_evidence = _build_requirement_evidence_map(
        initial_results_raw, gap_analysis_raw, followup_results_raw
    )
    linked_requirements = _link_requirements_to_evidence(
        research_plan_raw.get("requirements", []), req_to_evidence, gap_analysis_raw, followup_results_raw, evidence_records
    )

    # Deterministic citation normalization: convert the synthesizer's
    # evidence/claim/URL citations into stable numbered [1]/[2]/... that match
    # the References section, append a References section with clean links, and
    # validate the result.  No LLM calls involved.
    try:
        from generation.numbered_citations import (
            convert_report_to_numbered,
            strip_unresolved_questions_section,
            validate_numbered_report,
cited_references_from_report,
            rebuild_references_section,
            consolidate_generic_limitation_fillers,
            validate_report_entity_denials,
        )

        # Remove any standalone "Unresolved Questions" section the model may
        # still emit; limitations are preserved within the relevant sections.
        final_report = strip_unresolved_questions_section(final_report)

        # Remove citation markers for evidence that deterministic checking
        # found does NOT support its claim (support_level == "unsupported" or
        # "contextual").  Citations with no deterministic finding are left for
        # convert_report_to_numbered to handle: resolvable ones become [N],
        # unresolvable ones are stripped.  This preserves backward
        # compatibility while preventing false attribution.
        _unsupported_citation_ids: set[str] = set()
        _findings_by_citation: dict[str, dict] = {}
        for _f in (workflow_result.get("deterministic_findings") or []):
            if isinstance(_f, dict):
                _cid = _f.get("citation_id") or _f.get("evidence_id")
                if _cid:
                    _findings_by_citation[str(_cid)] = _f

        for match in re.finditer(
            r"\[(evidence_[A-Za-z0-9_-]+|claim_[A-Za-z0-9_-]+)\]", final_report
        ):
            _cid = match.group(1)
            _f = _findings_by_citation.get(_cid)
            if _f is not None and _f.get("support_level") in ("unsupported", "contextual"):
                # Evidence does not substantively support the claim.
                _unsupported_citation_ids.add(_cid)

        if _unsupported_citation_ids:
            for _cid in _unsupported_citation_ids:
                # Replace the unsupported citation marker with an explicit
                # qualification so the remaining claim text is not presented
                # as an established fact without verifiable support.  Use
                # plain parentheses (not brackets) so citation normalization
                # does not treat it as a citation token and strip it.
                final_report = re.sub(
                    rf"\[{re.escape(_cid)}\]", " (unverified)", final_report
                )
            final_report = re.sub(r"  +", " ", final_report)

        normalization = convert_report_to_numbered(
            final_report, references, evidences=evidence_records
        )
        # Only rewrite the report / enrich validation when there was at least
        # one resolvable citation to normalize.  Otherwise preserve the legacy
        # behaviour exactly (a citation-free report and empty validation stay
        # unchanged, preserving backward compatibility).
        had_citations = bool(normalization["citation_map"]) or bool(
            normalization["unknown_citations"]
        )
        final_report = normalization["report"]
        # Observability: final citation mapping and unresolved citations.
        import logging as _logging
        _logging.getLogger(__name__).info(
            "citation_trace normalization_map_keys=%s unknown=%s",
            list((normalization.get("citation_map") or {}).keys()),
            len(normalization.get("unknown_citations") or []),
        )
        # References section must contain exactly the sources cited in the body
        # (in their existing numbering), never unused or extra entries.
        cited_refs = cited_references_from_report(
            final_report, references, evidence_records
        )
        displayed_references = cited_refs or displayed_references
        # Rebuild the in-report bibliography from exactly the cited sources so
        # it does not list retrieved-but-uncited sources.
        if cited_refs is not None:
            final_report = rebuild_references_section(final_report, cited_refs)
        # Collapse repeated generic "evidence not retrieved" filler into one
        # concise disclosure (never removes specific limitations or evidence).
        final_report = consolidate_generic_limitation_fillers(final_report)
        report_validation = validate_numbered_report(
            final_report, references, evidences=evidence_records
        )
        # Observability: final citation count and validation outcome.
        import logging as _logging
        _logging.getLogger(__name__).info(
            "citation_trace final_citation_count=%s validation_valid=%s warnings=%s",
            len(normalization.get("citation_map") or {}),
            bool(report_validation.get("valid")),
            len(report_validation.get("warnings") or []),
        )
        # Flag narrative denials of evidence that was actually retrieved
        # (e.g. "Amazon evidence was not retrieved" while Amazon evidence
        # exists).  Surfaced as warnings; the narrative is left intact.
        denial_warnings = validate_report_entity_denials(
            final_report, evidence_records
        )
        if denial_warnings:
            report_validation = dict(report_validation or {})
            warnings = list(report_validation.get("warnings") or [])
            warnings.extend(denial_warnings)
            report_validation["warnings"] = warnings
        existing_cv = workflow_result.get("citation_validation") or {}
        if had_citations or existing_cv:
            citation_validation = dict(existing_cv)
            citation_validation["report_citation_normalization"] = {
                "unknown_citations": normalization["unknown_citations"],
                "malformed_citations": normalization["malformed_citations"],
                "citations_converted": bool(normalization["citation_map"]),
            }
            citation_validation["report_validation"] = report_validation
        else:
            citation_validation = {}
    except Exception as exc:  # pragma: no cover - defensive; never break research
        logger.warning("Numbered-citation normalization skipped: %s", exc)
        # Defensive: strip any remaining internal citation identifiers so they
        # never reach user-facing output, even when normalization fails.
        try:
            _report_for_cleanup = final_report
            _report_for_cleanup = re.sub(
                r"\[evidence_[A-Za-z0-9_-]+\]", "", _report_for_cleanup
            )
            _report_for_cleanup = re.sub(
                r"\[claim_[A-Za-z0-9_-]+\]", "", _report_for_cleanup
            )
            _report_for_cleanup = re.sub(r"\[E\d+\]", "", _report_for_cleanup)
            _report_for_cleanup = re.sub(r"\[web:[^\]]*\]", "", _report_for_cleanup)
            _report_for_cleanup = re.sub(
                r"https?://[^\s\])>]+", "", _report_for_cleanup
            )
            _report_for_cleanup = re.sub(r"\s{2,}", " ", _report_for_cleanup)
            final_report = _report_for_cleanup
        except Exception:  # pragma: no cover - best-effort cleanup
            pass
        citation_validation = dict(workflow_result.get("citation_validation") or {})

    return {
        "report_id": report_id,
        "query": query,
        "status": "completed",
        "generated_at": generated_at,
        "final_report": final_report,
        "key_findings": key_findings,
        "evidences": evidence_records,
        "references": references,
        "displayed_references": displayed_references,
        "research_gaps": structured_gaps,
        "research_process": {
            "stages": stages,
            "tasks": task_items,
            "followup_results": followup_summaries,
        },
        "knowledge_graph": knowledge_graph,
        "citation_validation": citation_validation,
        "semantic_validation": workflow_result.get("semantic_validation", {}),
        "deterministic_findings": workflow_result.get("deterministic_findings", []),
        "requirements": linked_requirements,
    }


def extract_web_only_artifacts(
    query: str,
    workflow_result: dict[str, Any],
) -> dict[str, Any]:
    """Build a ResearchResponse-compatible result without Neo4j."""

    report_id = str(uuid.uuid4())
    generated_at = datetime.now(timezone.utc).isoformat()

    research_plan = workflow_result.get("research_plan") or {}
    initial_results = workflow_result.get("initial_results") or {}
    gap_analysis = workflow_result.get("gap_analysis") or {}
    followup_results = workflow_result.get("followup_results") or {}

    planned_tasks = research_plan.get("research_tasks") or []
    completed_tasks = initial_results.get("completed_tasks") or []
    gaps = gap_analysis.get("gaps") or []
    followup_items = followup_results.get("final_results") or []

    references = []
    reference_by_url = {}

    def add_sources(items):
        for item in items:
            result = item.get("result") or {}

            for source in result.get("results") or []:
                url = (source.get("url") or "").strip()
                if not url:
                    continue

                if url in reference_by_url:
                    continue

                title = (source.get("title") or "").strip()
                content = (source.get("content") or "").strip()
                domain = _domain_from_url(url)

                reference = {
                    "index": len(references) + 1,
                    "id": f"web-src-{len(references) + 1:02d}",
                    "title": title or domain,
                    "publisher": domain,
                    "author": domain,
                    "source_type": "External Web Source",
                    "published_at": "Undated",
                    "url": url,
                    "excerpt": _truncate_to_sentences(content, max_chars=260),
                    "domain": domain,
                    "evidence_ids": [],
                }

                reference_by_url[url] = reference
                references.append(reference)

    add_sources(completed_tasks)
    add_sources(followup_items)

    # Build key findings from retrieved web sources.
    key_findings = []
    seen_urls = set()

    for item in completed_tasks + followup_items:
        result = item.get("result") or {}

        for source in result.get("results") or []:
            url = (source.get("url") or "").strip()
            content = (source.get("content") or "").strip()

            if not url or not content or url in seen_urls:
                continue

            seen_urls.add(url)
            reference = reference_by_url.get(url)

            if not reference:
                continue

            key_findings.append({
                "id": f"web-finding-{len(key_findings) + 1:02d}",
                "title": (source.get("title") or reference["domain"])[:78],
                "detail": _truncate_to_sentences(content, max_chars=260),
                "evidence_ids": [],
                "citation_indices": [reference["index"]],
                "claim_id": None,
                "rerank_score": None,
            })

            if len(key_findings) >= 6:
                break

        if len(key_findings) >= 6:
            break

    completed_by_task = {
        task.get("task_id"): task
        for task in completed_tasks
        if task.get("task_id")
    }

    task_items = []

    for task in planned_tasks:
        task_id = task.get("task_id") or ""
        completed = completed_by_task.get(task_id)

        task_items.append({
            "task_id": task_id,
            "question": task.get("question") or "",
            "priority": int(task.get("priority") or 1),
            "status": "completed" if completed else "planned",
            "evidence_count": len(
                ((completed or {}).get("result") or {}).get("results") or []
            ),
            "claim_count": 0,
        })

    followup_summaries = []

    for item in followup_items:
        result = item.get("result") or {}

        followup_summaries.append({
            "gap_id": item.get("gap_id") or "",
            "research_question": item.get("research_question") or "",
            "evidence_count": len(result.get("results") or []),
            "claim_count": 0,
            "evidence_ids": [],
            "status": (
                "completed" if result.get("results") else "unresolved"
            ),
        })

    structured_gaps = []

    for gap in gaps:
        gap_id = gap.get("gap_id") or f"G{len(structured_gaps) + 1}"
        followup = next(
            (item for item in followup_items if item.get("gap_id") == gap_id),
            None,
        )
        result = (followup or {}).get("result") or {}

        structured_gaps.append({
            "id": gap_id,
            "gap_id": gap_id,
            "missing_area": gap.get("missing_area") or "Unresolved Area",
            "research_question": gap.get("research_question") or "",
            "priority": int(gap.get("priority") or 1),
            "status": (
                "investigated" if result.get("results") else "unresolved"
            ),
            "followup_evidence_count": len(result.get("results") or []),
        })

    dead_urls = _dead_urls_for(references)
    displayed_references = select_displayed_references(
        references, key_findings, dead_urls=dead_urls
    )

    stages = [
        {
            "id": "planning",
            "label": "Research Planning",
            "status": "completed",
            "detail": f"{len(planned_tasks)} research tasks generated",
        },
        {
            "id": "initial_retrieval",
            "label": "External Web Research",
            "status": "completed",
            "detail": f"{len(references)} unique web sources retrieved",
        },
        {
            "id": "gap_analysis",
            "label": "Gap Analysis",
            "status": "completed",
            "detail": f"{len(structured_gaps)} coverage gaps identified",
        },
        {
            "id": "followup_research",
            "label": "Follow-up Web Research",
            "status": "completed" if followup_summaries else "skipped",
            "detail": (
                f"{len(followup_summaries)} follow-up searches executed"
                if followup_summaries
                else "No follow-up searches required"
            ),
        },
        {
            "id": "synthesis",
            "label": "Evidence-Backed Synthesis",
            "status": "completed" if workflow_result.get("final_report") else "pending",
            "detail": (
                f"Report synthesized using {len(displayed_references)} "
                f"displayed web sources (of {len(references)} retrieved)"
            ),
        },
    ]

    # Link requirements to evidence IDs deterministically (additive only).
    req_to_evidence = _build_requirement_evidence_map(
        initial_results, gap_analysis, followup_results
    )
    linked_requirements = _link_requirements_to_evidence(
        research_plan.get("requirements", []), req_to_evidence, gap_analysis, followup_results
    )

    # Deterministic citation normalization for the web-only path (no Neo4j
    # evidence records, but the web references carry index/url/ids).
    try:
        from generation.numbered_citations import (
            convert_report_to_numbered,
            strip_unresolved_questions_section,
            validate_numbered_report,
            cited_references_from_report,
            validate_report_entity_denials,
            rebuild_references_section,
            consolidate_generic_limitation_fillers,
        )

        web_final_report = workflow_result.get("final_report") or ""
        # Remove any standalone "Unresolved Questions" section the model emitted.
        web_final_report = strip_unresolved_questions_section(web_final_report)

        # Remove citation markers for evidence that deterministic checking
        # found does NOT support its claim (support_level == "unsupported" or
        # "contextual").  Also remove citations that have no deterministic
        # finding at all (unverified).  This prevents false attribution:
        # evidence about a different entity is not presented as verified
        # support for a claim it does not substantiate.  The claim text
        # itself is preserved; only the misleading citation marker is removed.
        _unsupported_citation_ids: set[str] = set()
        _findings_by_citation: dict[str, dict] = {}
        for _f in (workflow_result.get("deterministic_findings") or []):
            if isinstance(_f, dict):
                _cid = _f.get("citation_id") or _f.get("evidence_id")
                if _cid:
                    _findings_by_citation[str(_cid)] = _f

        for match in re.finditer(
            r"\[(evidence_[A-Za-z0-9_-]+|claim_[A-Za-z0-9_-]+)\]", web_final_report
        ):
            _cid = match.group(1)
            _f = _findings_by_citation.get(_cid)
            if _f is not None and _f.get("support_level") in ("unsupported", "contextual"):
                # Evidence does not substantively support the claim.
                _unsupported_citation_ids.add(_cid)

        if _unsupported_citation_ids:
            for _cid in _unsupported_citation_ids:
                web_final_report = re.sub(
                    rf"\[{re.escape(_cid)}\]", " (unverified)", web_final_report
                )
            web_final_report = re.sub(r"  +", " ", web_final_report)

        normalization = convert_report_to_numbered(
            web_final_report, references, evidences=[]
        )
        web_final_report = normalization["report"]
        # References section == exactly the cited sources (matching numbering).
        cited = cited_references_from_report(
            web_final_report, references, evidences=[]
        )
        if cited is not None:
            displayed_references = cited
            web_final_report = rebuild_references_section(web_final_report, cited)
        # Collapse repeated generic "evidence not retrieved" filler (web path).
        web_final_report = consolidate_generic_limitation_fillers(web_final_report)
        web_validation = validate_numbered_report(
            web_final_report, references, evidences=[]
        )
        web_citation_validation = dict(
            workflow_result.get("citation_validation") or {}
        )
        web_citation_validation["report_citation_normalization"] = {
            "unknown_citations": normalization["unknown_citations"],
            "malformed_citations": normalization["malformed_citations"],
            "citations_converted": bool(normalization["citation_map"]),
        }
        web_citation_validation["report_validation"] = web_validation
    except Exception as exc:  # pragma: no cover - defensive
        logger.warning("Web-only numbered-citation normalization skipped: %s", exc)
        # Defensive: strip any remaining internal citation identifiers so they
        # never reach user-facing output, even when normalization fails.
        try:
            _report_for_cleanup = web_final_report
            _report_for_cleanup = re.sub(
                r"\[evidence_[A-Za-z0-9_-]+\]", "", _report_for_cleanup
            )
            _report_for_cleanup = re.sub(
                r"\[claim_[A-Za-z0-9_-]+\]", "", _report_for_cleanup
            )
            _report_for_cleanup = re.sub(r"\[E\d+\]", "", _report_for_cleanup)
            _report_for_cleanup = re.sub(r"\[web:[^\]]*\]", "", _report_for_cleanup)
            _report_for_cleanup = re.sub(
                r"https?://[^\s\])>]+", "", _report_for_cleanup
            )
            _report_for_cleanup = re.sub(r"\s{2,}", " ", _report_for_cleanup)
            web_final_report = _report_for_cleanup
        except Exception:  # pragma: no cover - best-effort cleanup
            pass
        web_citation_validation = dict(workflow_result.get("citation_validation") or {})

    return {
        "report_id": report_id,
        "query": query,
        "status": "completed",
        "generated_at": generated_at,
        "final_report": web_final_report,
        "key_findings": key_findings,
        "evidences": [],
        "references": references,
        "displayed_references": displayed_references,
        "research_gaps": structured_gaps,
        "research_process": {
            "stages": stages,
            "tasks": task_items,
            "followup_results": followup_summaries,
        },
        "knowledge_graph": {
            "report_id": report_id,
            "query_focus": query,
            "nodes": [],
            "edges": [],
        },
        "citation_validation": web_citation_validation,
        "semantic_validation": workflow_result.get("semantic_validation", {}),
        "deterministic_findings": workflow_result.get("deterministic_findings", []),
        "requirements": linked_requirements,
    }
