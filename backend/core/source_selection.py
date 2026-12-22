"""Select a small, evidence-supported reference list for display.

The full API/retrieval reference set remains available for citation
resolution and internal trace-back.  This module only chooses which sources
are shown in the Sources & References section.  Dead or unresolvable URLs are
excluded from the displayed set so they are never presented as verified
sources.
"""

import re
from collections import defaultdict
from typing import Any, Iterable
from urllib.parse import urlparse


MAX_DISPLAYED_REFERENCES = 5


def _domain(reference: dict) -> str:
    url = (reference.get("url") or "").strip()
    if url:
        try:
            host = urlparse(url).netloc.lower()
            if host:
                return host
        except Exception:
            pass
    return (reference.get("domain") or "unknown").strip().lower() or "unknown"


def _authoritative(reference: dict) -> bool:
    text = " ".join(
        str(reference.get(key) or "")
        for key in ("source_type", "title", "publisher", "id")
    ).lower()
    authoritative_terms = (
        "annual report",
        "10-k",
        "10-q",
        "8-k",
        "regulatory",
        "filing",
        "technical report",
        "official",
        "press release",
        "announcement",
    )
    return any(term in text for term in authoritative_terms)


def _recent(reference: dict) -> bool:
    published = str(reference.get("published_at") or "")
    years = re.findall(r"\b(20[0-9]{2})\b", published)
    if not years:
        return False
    try:
        return int(years[-1]) >= 2025
    except ValueError:
        return False


def _citation_hits(
    reference: dict,
    key_findings: Iterable[dict],
) -> int:
    evidence_ids = set(reference.get("evidence_ids") or [])
    hits = 0
    for finding in key_findings:
        cited = bool(finding.get("citation_indices")) and any(
            index == reference.get("index")
            for index in (finding.get("citation_indices") or [])
        )
        evidence_hits = bool(evidence_ids) and bool(
            evidence_ids & set(finding.get("evidence_ids") or [])
        )
        if cited or evidence_hits:
            hits += 1
    return hits


def select_displayed_references(
    references: list[dict],
    key_findings: list[dict],
    max_displayed: int = MAX_DISPLAYED_REFERENCES,
    dead_urls: set[str] | None = None,
) -> list[dict]:
    """Choose up to five references that support key findings.

    The full references list is left untouched for citation resolution.
    If fewer than four references support key findings, fewer are returned.
    If no references support a key finding, the displayed list is empty.

    References whose URL is in ``dead_urls`` are excluded from the displayed
    set so dead links are never presented as verified sources.
    """
    dead_urls = dead_urls or set()
    if not references or not key_findings:
        return []

    ref_by_index = {
        int(reference.get("index")): reference
        for reference in references
        if isinstance(reference, dict) and reference.get("index") is not None
    }
    # Exclude dead URLs from the displayed candidate pool entirely.
    for dead in dead_urls:
        for index in list(ref_by_index):
            if ref_by_index[index].get("url") == dead:
                del ref_by_index[index]
    evidence_to_references: dict[str, list[dict]] = defaultdict(list)
    for reference in ref_by_index.values():
        for evidence_id in reference.get("evidence_ids") or []:
            evidence_to_references[str(evidence_id)].append(reference)

    candidate_indices: set[int] = set()
    for finding in key_findings:
        for index in finding.get("citation_indices") or []:
            try:
                index = int(index)
            except (TypeError, ValueError):
                continue
            if index in ref_by_index:
                candidate_indices.add(index)
        for evidence_id in finding.get("evidence_ids") or []:
            for reference in evidence_to_references.get(str(evidence_id), []):
                index = int(reference["index"])
                if index in ref_by_index:
                    candidate_indices.add(index)

    if not candidate_indices:
        return []

    def score(index: int) -> float:
        reference = ref_by_index[index]
        return (
            _citation_hits(reference, key_findings) * 4.0
            + len(reference.get("evidence_ids") or []) * 0.5
            + (1.0 if _authoritative(reference) else 0.0)
            + (1.0 if _recent(reference) else 0.0)
        )

    ordered = sorted(candidate_indices, key=lambda index: (-score(index), index))
    selected: list[int] = []
    selected_domains: set[str] = set()

    for index in ordered:
        if len(selected) >= max_displayed:
            break
        reference = ref_by_index[index]
        domain = _domain(reference)
        duplicate_penalty = 0.75 if domain in selected_domains else 0.0
        if score(index) - duplicate_penalty > 0:
            selected.append(index)
            selected_domains.add(domain)

    # If the diversity penalty prevented filling the list, add the next
    # highest-scoring candidates without changing the candidate set.
    if len(selected) < min(len(candidate_indices), max_displayed):
        for index in ordered:
            if index in selected:
                continue
            selected.append(index)
            if len(selected) >= min(len(candidate_indices), max_displayed):
                break

    return [ref_by_index[index] for index in selected]


def attach_displayed_references(
    response: dict,
    key_findings: list[dict],
    references: list[dict],
) -> dict:
    """Attach a display-only subset without altering the full references."""
    response["displayed_references"] = select_displayed_references(
        references,
        key_findings,
    )
    return response
