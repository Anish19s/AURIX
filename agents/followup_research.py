from concurrent.futures import ThreadPoolExecutor, as_completed
import json
import re

from agents.web_search import search_web
from ingestion.extraction.llm_client import generate_content_with_failover

# Tavily follow-up searches are independent I/O calls; parallelise them with
# bounded concurrency so multiple gap investigations don't add linearly.
MAX_FOLLOWUP_WORKERS = 4

# Near-duplicate follow-up queries are skipped to avoid repeatedly requesting
# nearly identical searches (wasting API credits without new coverage).
_NEAR_DUP_JACCARD_THRESHOLD = 0.8


def _normalize_query(query: str) -> str:
    """Lowercase, collapse whitespace and strip punctuation.

    Used for duplicate-query detection so trailing ``!``/``?``/``.``/``-`` etc.
    do not make two otherwise identical queries look different.
    """
    normalized = (query or "").strip().lower()
    tokens = [t for t in re.split(r"[^0-9a-z]+", normalized) if t]
    return " ".join(tokens)


def _queries_are_near_dups(a: str, b: str) -> bool:
    """True when two queries are identical or share most of their words."""
    ta = set(_normalize_query(a).split())
    tb = set(_normalize_query(b).split())
    if not ta or not tb:
        return a == b
    overlap = len(ta & tb) / len(ta | tb)
    return overlap >= _NEAR_DUP_JACCARD_THRESHOLD


def _search_one_gap(
    gap: dict,
    seen_urls: set[str] | None = None,
    seen_queries: list[str] | None = None,
) -> dict:
    """Search a single gap and normalize its results into evidence records.

    Near-duplicate queries are filtered up-front in ``conduct_followup_research``
    (deterministically, before any search runs); cross-gap evidence dedup is
    applied after collection in ``_dedupe_across_gaps``. This function only
    performs the individual gap's search and within-gap URL/ID dedup.
    """
    question = gap.get("research_question") or ""

    try:
        retrieve = search_web(
            question,
            max_results=5
        )
        error = retrieve.get("error")
    except Exception as e:
        retrieve = {"results": []}
        error = str(e)

    normalized_evidence = _normalize_gap_results(gap, retrieve)

    # Promote normalized web evidence into the standard "evidences" slot inside
    # the result dict (matching the retrieval_res task structure) so downstream
    # stages (key findings, evidence lookup, synthesis task sections) can
    # consume web evidence the same way as graph evidence.
    retrieve["evidences"] = normalized_evidence

    return {
        "gap_id": gap.get("gap_id"),
        "task_id": gap.get("task_id"),
        "research_question": question,
        "result": retrieve,
        "normalized_evidence": normalized_evidence,
        "evidences": normalized_evidence,
        "error": error
    }


def _canonical_url(url: str | None) -> str:
    """Canonicalize a URL for deduplication (lowercase, strip trailing slash)."""
    if not url:
        return ""
    url = str(url).strip().lower()
    if url.endswith("/"):
        url = url[:-1]
    return url


def _normalize_tavily_result(
    result: dict,
    gap: dict,
    existing_evidence_ids: set[str] | None = None,
    seen_urls: set[str] | None = None,
) -> dict | None:
    """Normalize a single Tavily result into an evidence record.

    Returns None if the result is malformed or missing required fields.
    Uses deterministic evidence ID based on canonical URL, with collision
    handling via gap_id suffix.

    Does NOT mark the evidence as validated — verification is separate.
    """
    if not isinstance(result, dict):
        return None

    url = result.get("url")
    title = result.get("title")
    content = result.get("content")
    score = result.get("score")

    # Require at least a URL or title to form a meaningful evidence record.
    if not url and not title:
        return None

    canonical = _canonical_url(url)
    gap_id = gap.get("gap_id") or "unknown"
    task_id = gap.get("task_id")

    # Deterministic evidence ID based on canonical URL.
    if canonical:
        # Use a hash-like stable ID from the URL.
        import hashlib
        url_hash = hashlib.sha256(canonical.encode("utf-8")).hexdigest()[:12]
        evidence_id = f"tavily_{url_hash}"
    else:
        # Fallback for results without URL: use gap_id + title hash.
        import hashlib
        title_hash = hashlib.sha256(str(title or "").encode("utf-8")).hexdigest()[:12]
        evidence_id = f"tavily_{gap_id}_{title_hash}"

    # Collision handling: if ID already exists, append gap_id.
    existing = existing_evidence_ids or set()
    if evidence_id in existing:
        evidence_id = f"{evidence_id}_{gap_id}"

    return {
        "evidence_id": evidence_id,
        "text": content or "",
        "source_title": title,
        "source_url": url,
        "score": score,
        "rerank_score": None,
        "retrieval_methods": ["tavily"],
        "task_ids": [task_id] if task_id else [],
        "gap_ids": [gap_id] if gap_id else [],
        "claims": [],
        "expanded_context": {
            "sources": [{"source_title": title, "source_url": url}],
            "claims": [],
        },
        "_raw_tavily": result,  # preserve raw for debugging
    }


def _normalize_gap_results(
    gap: dict,
    search_result: dict,
    seen_urls: set[str] | None = None,
) -> list[dict]:
    """Normalize all Tavily results for a single gap into evidence records.

    Results whose canonical URL was already seen (across gaps) are skipped so
    the same source is not re-fetched for multiple gaps.
    """
    seen_urls = seen_urls or set()
    raw_results = (search_result or {}).get("results") or []
    if not isinstance(raw_results, list):
        return []

    normalized: list[dict] = []
    seen_ids: set[str] = set()
    for result in raw_results:
        if not isinstance(result, dict):
            continue
        canonical = _canonical_url(result.get("url"))
        if canonical and canonical in seen_urls:
            continue  # deduplicate by canonical URL across gaps
        ev = _normalize_tavily_result(result, gap, seen_ids, seen_urls)
        if ev is not None:
            if ev["evidence_id"] not in seen_ids:
                seen_ids.add(ev["evidence_id"])
                if canonical:
                    seen_urls.add(canonical)
                normalized.append(ev)
    return normalized


def _verify_gap_evidence(client, gap: dict, search_result: dict) -> dict:
    """Verify that the retrieved evidence actually addresses the gap's requirement."""
    evidence_text = ""
    for result in search_result.get("results", []):
        content = result.get("content", "")
        title = result.get("title", "")
        evidence_text += f"Title: {title}\nContent: {content}\n\n"

    if not evidence_text.strip():
        return {
            "verified": False,
            "reason": "No evidence retrieved",
            "status": "insufficiently_supported"
        }

    # Check if client is a valid LLM client (has models attribute)
    if not hasattr(client, 'models'):
        # In tests or when client is not a real LLM client, do a simple heuristic check
        evidence_lower = evidence_text.lower()
        question_lower = gap["research_question"].lower()
        # Simple keyword overlap check
        question_words = set(question_lower.split())
        evidence_words = set(evidence_lower.split())
        overlap = len(question_words & evidence_words) / max(len(question_words), 1)
        if overlap > 0.3:
            return {
                "verified": True,
                "status": "adequately_covered",
                "reason": "Heuristic: sufficient keyword overlap"
            }
        else:
            return {
                "verified": False,
                "status": "insufficiently_supported",
                "reason": "Heuristic: insufficient keyword overlap"
            }

    # Build verification prompt
    verification_prompt = f"""You are a research verification agent.

Determine whether the retrieved evidence adequately addresses the research gap.

Gap Research Question: {gap["research_question"]}
Original Requirement ID: {gap.get("req_id", "N/A")}
Missing Area: {gap.get("missing_area", "N/A")}

Retrieved Evidence:
{evidence_text[:3000]}

Classify the evidence as one of:
- adequately_covered: Evidence directly and sufficiently answers the research question
- partially_covered: Some relevant evidence exists but is incomplete
- insufficiently_supported: Evidence is irrelevant, lacks detail, or does not adequately address the question
- not_researched: No evidence addresses this question

Return JSON only:
{{
    "verdict": "adequately_covered|partially_covered|insufficiently_supported|not_researched",
    "reason": "Brief explanation"
}}"""

    reason = "Verification failed"
    try:
        response = generate_content_with_failover(
            client,
            verification_prompt,
            config={"response_mime_type": "application/json", "temperature": 0},
        )
        if response.text:
            verification = json.loads(response.text)
            verdict = verification.get("verdict", "insufficiently_supported")
            reason = verification.get("reason", "Verification failed")
            # ``partially_covered`` means relevant evidence was retrieved but is
            # incomplete — it is still verified coverage, just not complete.
            # Only truly insufficient/unsupported verdicts count as failures.
            if verdict in ("adequately_covered", "partially_covered"):
                return {
                    "verified": True,
                    "status": verdict,
                    "reason": reason,
                }
            return {
                "verified": False,
                "status": verdict,
                "reason": reason,
            }
    except Exception as e:
        reason = f"Verification error: {e}"

    return {
        "verified": False,
        "status": "insufficiently_supported",
        "reason": reason,
    }


def _dedupe_across_gaps(results: list[dict]) -> list[dict]:
    """Deduplicate evidence across follow-up gaps deterministically.

    Searches run in parallel, so a shared ``seen_urls`` set cannot be trusted
    during execution. After all searches complete we rebuild the evidence
    lists, keeping the first occurrence of each canonical URL / evidence_id.
    """
    seen_ids: set[str] = set()
    seen_urls: set[str] = set()
    out: list[dict] = []
    for item in results:
        result = item.get("result") or {}
        evidences = list(result.get("evidences") or [])
        deduped: list[dict] = []
        for ev in evidences:
            eid = ev.get("evidence_id")
            canonical = _canonical_url(ev.get("source_url"))
            if eid and eid in seen_ids:
                continue
            if canonical and canonical in seen_urls:
                continue
            if eid:
                seen_ids.add(eid)
            if canonical:
                seen_urls.add(canonical)
            deduped.append(ev)
        # Keep every result slot (gaps remain), but replace its evidence list
        # with the deduped version so cross-gap duplicates are removed while
        # the gap still carries its other sources.
        new_result = dict(result)
        new_result["evidences"] = deduped
        new_result["normalized_evidence"] = deduped
        item = dict(item)
        item["result"] = new_result
        item["evidences"] = deduped
        out.append(item)
    return out


def _dedupe_near_duplicate_gaps(gaps: list[dict]) -> list[dict]:
    """Drop follow-up gaps whose research_question is near-duplicate.

    Keeps the first occurrence of each distinct (or near-duplicate) query so
    near-identical searches are not repeated. Deterministic and order-stable.
    """
    kept: list[dict] = []
    kept_queries: list[str] = []
    for gap in gaps:
        question = gap.get("research_question") or ""
        if any(_queries_are_near_dups(question, q) for q in kept_queries):
            continue
        kept.append(gap)
        kept_queries.append(question)
    return kept


def conduct_followup_research(driver, client, gap_analysis: dict) -> dict:
    gaps = gap_analysis["gaps"]

    # Deterministic near-duplicate query filtering BEFORE any search runs, so
    # near-identical follow-ups are not re-executed regardless of parallelism.
    gaps = _dedupe_near_duplicate_gaps(gaps)

    if len(gaps) <= 1:
        results = [_search_one_gap(g) for g in gaps]
    else:
        max_workers = min(MAX_FOLLOWUP_WORKERS, len(gaps))
        results = []
        with ThreadPoolExecutor(max_workers=max_workers) as executor:
            future_to_gap = {
                executor.submit(_search_one_gap, gap): gap
                for gap in gaps
            }
            for future in as_completed(future_to_gap):
                results.append(future.result())

    # Keep gap order deterministic for downstream stages.
    results.sort(key=lambda r: r["gap_id"])

    # Race-free cross-gap evidence dedup (parallel searches may have fetched
    # the same URL for more than one gap).
    results = _dedupe_across_gaps(results)

    # Verify each gap's evidence addresses the requirement
    verified_results = []
    for i, result in enumerate(results):
        gap = gaps[i]
        verification = _verify_gap_evidence(client, gap, result.get("result", {}))
        result["verification"] = verification
        verified_results.append(result)

    return {
        "final_results": verified_results
    }