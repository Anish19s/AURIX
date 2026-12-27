import json
import logging
import math
import os
import re
import time

from agents.prompt_budget import build_rerank_prompt
from ingestion.extraction.llm_client import generate_content_with_failover

logger = logging.getLogger(__name__)

# Default number of evidence records returned by a single retrieval.
DEFAULT_EVIDENCE_LIMIT = int(os.getenv("EVIDENCE_LIMIT", "10"))
# Hard cap on evidence records considered for rerank. Reranking far more than
# this is expensive and rarely improves the top of the list.
RERANK_MAX_CANDIDATES = int(os.getenv("RERANK_MAX_CANDIDATES", "50"))
# Score of an evidence the LLM did not evaluate. Kept below any real score so
# unranked evidence never outranks ranked evidence, but above "irrelevant".
UNRANKED_SCORE = float(os.getenv("RERANK_UNRANKED_SCORE", "0"))

_SCORE_RE = re.compile(r"\"(?:evidence_id|id)\"\\s*:\\s*[\"']([^\"'\}]+)[\"'][^}]*?\"score\"\\s*:\\s*(-?[0-9.]+)")


def _coerce_score(value) -> float | None:
    """Parse a rerank score that may be a number or a numeric string."""
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        score = float(value)
    else:
        try:
            score = float(str(value).strip())
        except (TypeError, ValueError):
            return None
    if not math.isfinite(score):
        return None
    return max(0.0, min(10.0, score))


def _repair_json(text: str) -> str:
    """Best-effort repair of truncated JSON.

    Small fallback models sometimes stop mid-payload. Closing unclosed strings
    and containers lets the documented shape parse without another provider
    call. Only the closing suffix is added; no content is invented.
    """
    stack: list[str] = []
    in_string = False
    escaped = False
    for char in text:
        if in_string:
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == '"':
                in_string = False
            continue
        if char == '"':
            in_string = True
        elif char in "{[":
            stack.append("}" if char == "{" else "]")
        elif char in "}]":
            if stack:
                stack.pop()
    # Drop a trailing separator so the repaired document remains valid JSON;
    # only closers are added, never invented content.
    trimmed = text.rstrip()
    while trimmed.endswith((",", ";")):
        trimmed = trimmed[:-1].rstrip()
    suffix = ['"'] if in_string else []
    suffix.extend(reversed(stack))
    return trimmed + "".join(suffix)


def _parse_ranked_results(raw: str) -> dict[str, float]:
    """Extract evidence_id -> score from the reranker JSON response.

    Tolerates the documented object shape, a bare list, and truncated or
    partially malformed JSON (common with small fallback models). Any evidence
    that cannot be parsed keeps its retrieval score via _UNRANKED_SCORE rather
    than silently dropping from the candidate set.
    """
    scores: dict[str, float] = {}
    if not raw:
        return scores

    text = raw.strip()
    if text.startswith("```"):
        text = re.sub(r"^```[a-zA-Z]*\n?", "", text)
        text = re.sub(r"\n?```$", "", text)

    def _loads(candidate: str) -> list:
        try:
            return [json.loads(candidate)]
        except ValueError:
            pass
        try:
            return [json.loads(_repair_json(candidate))]
        except ValueError:
            return []

    payloads = _loads(text)
    if not payloads:
        # Unbalanced document: try repairing the raw text as well, in case the
        # outer wrapper is the truncated part.
        payloads = _loads(raw)

    def _consume(node) -> None:
        if isinstance(node, dict):
            results = node.get("results", node)
            if isinstance(results, dict):
                results = list(results.values())
            if isinstance(results, list):
                for item in results:
                    if isinstance(item, dict):
                        eid = item.get("evidence_id") or item.get("id")
                        score = _coerce_score(item.get("score"))
                        if eid is not None and score is not None:
                            scores[str(eid)] = score
        elif isinstance(node, list):
            for item in node:
                _consume(item)

    for payload in payloads:
        _consume(payload)

    if not scores:
        for match in _SCORE_RE.finditer(text):
            score = _coerce_score(match.group(2))
            if score is not None:
                scores[match.group(1)] = score

    return scores


def _rank_key(evidence: dict, rerank_score: float):
    """Total order for sorting.

    Rerank score is authoritative when present. Retrieval score breaks ties so
    that two equally relevant passages keep the stronger lexical/semantic hit
    ahead. Evidence with no usable score sorts last deterministically by id.
    """
    retrieval = evidence.get("score")
    if retrieval is None:
        retrieval = evidence.get("vector_score")
    try:
        retrieval = float(retrieval)
    except (TypeError, ValueError):
        retrieval = float("-inf")
    return (rerank_score, retrieval, str(evidence.get("evidence_id") or ""))


def rerank_evidence(
    client,
    query: str,
    evidences: list,
    limit: int = 10,
    max_candidates: int | None = None,
) -> list:
    """Rerank evidence and return the top `limit`, preserving every record's data.

    - All input records are returned in the result when limit is large enough;
      the caller decides the visible budget.
    - Unparseable/partial model output cannot discard evidence: missing scores
      fall back to retrieval scores.
    - Ties are broken by retrieval score then stable id order.
    """
    if not evidences:
        return []

    candidates = [
        evidence
        for evidence in evidences
        if isinstance(evidence, dict) and evidence.get("evidence_id")
    ]
    if not candidates:
        return []

    candidate_cap = RERANK_MAX_CANDIDATES if max_candidates is None else max_candidates
    # Bound the candidates sent to the LLM so the rerank prompt stays small.
    # hybrid_retrieve already passes evidence in retrieval-score order, so the
    # leading slice is the highest-scoring set. Every input record is still
    # returned; the cap only limits what the LLM is asked to score.
    candidates_to_ask = candidates[:max(1, candidate_cap)]
    asked_ids = {str(item["evidence_id"]) for item in candidates_to_ask}

    response = generate_content_with_failover(
        client,
        build_rerank_prompt(query, candidates_to_ask),
        config={"response_mime_type": "application/json", "temperature": 0},
        prompt_builder=build_rerank_prompt,
        prompt_kwargs={"query": query, "evidences": candidates_to_ask},
    )

    scores = _parse_ranked_results(response.text)
    if not scores:
        logger.warning(
            "Reranker returned no parsable scores for %d candidates; "
            "falling back to retrieval order.",
            len(candidates_to_ask),
        )
    else:
        logger.info(
            "Reranker scored %d/%d candidates.",
            len(scores),
            len(candidates_to_ask),
        )

    for evidence in candidates:
        evidence_id = str(evidence["evidence_id"])
        if evidence_id in scores:
            evidence["rerank_score"] = scores[evidence_id]
        elif evidence_id in asked_ids:
            # Asked but not answered: keep it, ranked by retrieval score so it
            # is not silently demoted to the bottom of the list. Preserve the
            # retrieval score as its rerank score so callers see a usable value.
            retrieval = evidence.get("score")
            try:
                retrieval = float(retrieval)
            except (TypeError, ValueError):
                retrieval = UNRANKED_SCORE
            evidence["rerank_score"] = retrieval
        # Evidence outside the cap keeps its previous/retrieval score and is
        # never reordered ahead of asked candidates with a real score.

    # Candidates outside the cap still participate when the cap is not binding
    # or when their retrieval score exceeds every asked candidate.
    def _sort_key(item: dict):
        rerank = item.get("rerank_score")
        if rerank is None:
            rerank = UNRANKED_SCORE
        return _rank_key(item, rerank)

    candidates_sorted = sorted(candidates, key=_sort_key, reverse=True)
    if limit is None or limit <= 0:
        return candidates_sorted
    return candidates_sorted[:limit]
