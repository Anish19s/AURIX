from datetime import datetime, timezone
import logging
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

        for ev in payload.get("evidences") or []:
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

            for cl in expanded.get("claims") or []:
                if not cl:
                    continue
                cid = cl.get("claim_id")
                if cid and all(existing.get("claim_id") != cid for existing in entry["expanded_claims"]):
                    entry["expanded_claims"].append(
                        {
                            "claim_id": cid,
                            "description": cl.get("claim_description") or "",
                            "predicate": cl.get("predicate") or "",
                            "subject": cl.get("subject") or "",
                            "object": cl.get("object") or "",
                        }
                    )
                if cid and cid not in claims_by_id:
                    claims_by_id[cid] = {
                        "claim_id": cid,
                        "description": cl.get("claim_description") or "",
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
            if eid and eid not in evidences_by_id:
                evidences_by_id[eid] = {
                    "evidence_id": eid,
                    "text": cl.get("evidence_text") or "",
                    "score": None,
                    "rerank_score": None,
                    "retrieval_methods": list(cl.get("retrieval_methods") or ["keyword"]),
                    "task_ids": [task_id] if task_id else [],
                    "gap_ids": [gap_id] if gap_id else [],
                    "expanded_claims": [
                        {
                            "claim_id": cid,
                            "description": cl.get("description") or "",
                            "predicate": cl.get("predicate") or "",
                            "subject": cl.get("subject") or "",
                            "object": cl.get("object") or "",
                        }
                    ]
                    if cid
                    else [],
                    "expanded_sources": [
                        {
                            "source_title": cl.get("source_title"),
                            "source_url": cl.get("source_url"),
                        }
                    ]
                    if cl.get("source_title") or cl.get("source_url")
                    else [],
                }
            elif eid:
                entry = evidences_by_id[eid]
                if task_id and task_id not in entry["task_ids"]:
                    entry["task_ids"].append(task_id)
                if gap_id and gap_id not in entry["gap_ids"]:
                    entry["gap_ids"].append(gap_id)
                for method in cl.get("retrieval_methods") or []:
                    if method not in entry["retrieval_methods"]:
                        entry["retrieval_methods"].append(method)

    for task in completed_tasks:
        _ingest_retrieval_payload(task.get("result") or {}, task_id=task.get("task_id"))

    for item in followup_items:
        _ingest_retrieval_payload(item.get("result") or {}, gap_id=item.get("gap_id"))

    return evidences_by_id, claims_by_id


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

    # Build structured Evidence Records.
    sorted_evidences = sorted(
        evidences_by_id.values(),
        key=lambda e: (
            e["rerank_score"] if e["rerank_score"] is not None else -1,
            e["score"] if e["score"] is not None else -1.0,
        ),
        reverse=True,
    )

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
    key_findings: list[dict[str, Any]] = []
    seen_finding_texts: set[str] = set()
    for ev in evidence_records:
        if len(key_findings) >= 6:
            break
        cit_list = [ev["citation_index"]] if ev["citation_index"] else []
        if ev["claims"]:
            primary_claim = ev["claims"][0]
            detail = primary_claim["description"] or ev["text"]
            norm = detail.strip().lower()
            if not norm or norm in seen_finding_texts:
                continue
            seen_finding_texts.add(norm)
            key_findings.append(
                {
                    "id": primary_claim["claim_id"],
                    "title": _build_finding_title(primary_claim, ev),
                    "detail": detail,
                    "evidence_ids": [ev["evidence_id"]],
                    "citation_indices": cit_list,
                    "claim_id": primary_claim["claim_id"],
                    "rerank_score": ev["rerank_score"],
                }
            )
        else:
            norm = ev["text"].strip().lower()
            if not norm or norm in seen_finding_texts:
                continue
            seen_finding_texts.add(norm)
            key_findings.append(
                {
                    "id": ev["evidence_id"],
                    "title": ev["section"] or f"Retrieved Evidence {ev['evidence_id']}",
                    "detail": ev["text"],
                    "evidence_ids": [ev["evidence_id"]],
                    "citation_indices": cit_list,
                    "claim_id": None,
                    "rerank_score": ev["rerank_score"],
                }
            )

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
                    "excerpt": content,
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
                "detail": content,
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

    return {
        "report_id": report_id,
        "query": query,
        "status": "completed",
        "generated_at": generated_at,
        "final_report": workflow_result.get("final_report") or "",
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
    }
