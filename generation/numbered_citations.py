"""Deterministic numbered-citation normalization and report validation.

The research synthesizer emits inline citations using evidence IDs
(``[evidence_001]``), claim IDs (``[claim_001]``) or raw URLs.  Consumers of
the final report prefer a stable, human-readable numbering that matches a
numbered References section.  This module performs that translation and the
associated deterministic validation **without any LLM calls**.

Key guarantees:
- Inline citations become ``[1]``, ``[2]``, ... where ``N`` is the position in
  the supplied ``references`` list (1-based), so numbering stays consistent
  after deduplication.
- A "References" section is appended with clean, clickable URLs; raw URLs are
  removed from the answer prose (they only appear in the references section).
- Invalid/missing references and malformed citation syntax are reported as
  structured errors/warnings instead of silently mis-numbered.
"""

from __future__ import annotations

import re
from typing import Any

# Inline evidence IDs: [evidence_001] / [evidence-001]
_EVIDENCE_RE = re.compile(r"\[(evidence_[A-Za-z0-9_-]+)\]")
# Claim IDs: [claim_001]
_CLAIM_RE = re.compile(r"\[(claim_[A-Za-z0-9_-]+)\]")
# Legacy simple evidence IDs: [E1]
_SIMPLE_EVIDENCE_RE = re.compile(r"\[(E\d+)\]")
# Any bracketed token that could be a citation but is malformed for our model.
_BRACKET_TOKEN_RE = re.compile(r"\[([^\]]+)\]")
# Raw URLs (also stripped from prose when converted to references).
_URL_RE = re.compile(r"https?://[^\s\])>]+")
# Already-numbered citations [1], [12], etc.
_NUMBERED_RE = re.compile(r"\[(\d{1,3})\]")

REFERENCES_HEADING = "## References"


def _clean_url(url: str) -> str:
    return (url or "").strip().rstrip(".,;:)")
def _build_lookup(
    references: list[dict],
    evidences: list[dict] | None = None,
) -> tuple[dict[str, int], dict[str, dict]]:
    """Build (token->number, token->reference) lookups.

    Combines reference records and evidence records so that citations of the
    form ``[evidence_XXX]``/``[E#]`` resolve to the reference index that
    covers them.  Evidence records carry ``evidence_id`` and ``citation_index``;
    references carry ``index`` plus optional ``evidence_ids``/``evidence_id``.
    """
    lookup: dict[str, int] = {}
    by_identifier: dict[str, dict] = {}

    def _register(token: str, number: int, ref: dict | None = None) -> None:
        key = str(token).lower()
        lookup[key] = int(number)
        if ref is not None:
            by_identifier[key] = ref

    # Evidence records: evidence_id -> citation_index (or sequential).
    if evidences:
        for idx, ev in enumerate(evidences, start=1):
            if not isinstance(ev, dict):
                continue
            number = ev.get("citation_index") or ev.get("index") or idx
            eid = ev.get("evidence_id")
            if eid:
                _register(eid, number, ev)
            # Legacy [E#] tokens derive from the evidence position when present.
            # We do not guess an [E#] == evidence index; only explicit ids map.
            for claim in (ev.get("claims") or []):
                if isinstance(claim, dict) and claim.get("claim_id"):
                    _register(claim["claim_id"], number, ev)

    # References: index + identifiers + covered evidence_ids.
    for idx, ref in enumerate(references, start=1):
        if not isinstance(ref, dict):
            continue
        number = int(ref.get("index") or idx)
        for key in ("evidence_id", "claim_id", "source_id", "id"):
            value = ref.get(key)
            if value:
                _register(value, number, ref)
        for key in ("url", "source_url"):
            value = ref.get(key)
            if value:
                _register(value, number, ref)
        title = ref.get("title")
        if title:
            _register(title, number, ref)
        for key in ("evidence_ids", "claim_ids"):
            for eid in (ref.get(key) or []):
                if eid:
                    _register(eid, number, ref)

    return lookup, by_identifier


def _number_for(
    token: str,
    lookup: dict[str, int],
    by_identifier: dict[str, dict],
) -> int | None:
    """Resolve a citation token to a reference number, or None if unknown."""
    key = token.lower()
    if key in lookup:
        return lookup[key]
    # Fall back to the richer identifier map.
    if key in by_identifier:
        ref = by_identifier[key]
        number = ref.get("index")
        if number:
            return int(number)
    return None


def _build_references_markdown(references: list[dict]) -> str:
    """Render a numbered References section with clean clickable URLs."""
    lines = [REFERENCES_HEADING, ""]
    seen_numbers: set[int] = set()
    for idx, ref in enumerate(references, start=1):
        if not isinstance(ref, dict):
            continue
        number = ref.get("index") or idx
        if number in seen_numbers:
            continue
        seen_numbers.add(int(number))

        title = (ref.get("title") or "").strip()
        if not title and ref.get("url"):
            title = _clean_url(ref["url"])
        if not title:
            title = f"Source {number}"

        publisher = (ref.get("publisher") or "").strip()
        published = (ref.get("published_at") or "").strip()
        url = _clean_url(ref.get("url") or ref.get("source_url") or "")

        meta_parts = [p for p in (publisher, published) if p]
        meta = f" — {', '.join(meta_parts)}" if meta_parts else ""

        if url:
            # Clean clickable source link in the references section only.
            lines.append(f"[{number}] {title}{meta} — <{url}>")
        else:
            # Missing/invalid URL: still list the reference, flagged safely.
            lines.append(f"[{number}] {title}{meta} — (no source URL)")
    return "\n".join(lines)


def _replace_inline_citations(
    report: str,
    lookup: dict[str, int],
    by_identifier: dict[str, dict],
    references_by_number: dict[int, str],
) -> tuple[str, list[str], list[str]]:
    """Rewrite inline citations to ``[N]`` and strip raw URLs from prose.

    Returns (new_report, unknown_citations, malformed_citations).
    """
    unknown: list[str] = []
    malformed: list[str] = []
    reference_numbers = set(references_by_number)

    def _replace_evidence(match: re.Match) -> str:
        token = match.group(1)
        number = _number_for(token, lookup, by_identifier)
        if number is None:
            if token not in unknown:
                unknown.append(token)
            return match.group(0)  # leave the citation as-is (reported below)
        return f"[{number}]"

    def _replace_claim(match: re.Match) -> str:
        token = match.group(1)
        number = _number_for(token, lookup, by_identifier)
        if number is None:
            if token not in unknown:
                unknown.append(token)
            return match.group(0)
        return f"[{number}]"

    def _replace_simple(match: re.Match) -> str:
        token = match.group(1)
        number = _number_for(token, lookup, by_identifier)
        if number is None:
            if token not in unknown:
                unknown.append(token)
            return match.group(0)
        return f"[{number}]"

    # Order matters: evidence/claim IDs first, then legacy [E#].
    new_report = _EVIDENCE_RE.sub(_replace_evidence, report)
    new_report = _CLAIM_RE.sub(_replace_claim, new_report)
    new_report = _SIMPLE_EVIDENCE_RE.sub(_replace_simple, new_report)

    # Detect malformed bracket tokens that look like citations but do not
    # resolve to any reference (and are not already-numbered or prose brackets).
    def _check_malformed(match: re.Match) -> str:
        token = match.group(1)
        lowered = token.lower()
        # Skip already-numbered citations and common non-citation brackets.
        if _NUMBERED_RE.fullmatch(match.group(0)):
            return match.group(0)
        if lowered.startswith("evidence_") or lowered.startswith("claim_") or re.fullmatch(r"e\d+", lowered):
            if _number_for(token, lookup, by_identifier) is None:
                if token not in malformed:
                    malformed.append(token)
        return match.group(0)

    new_report = _BRACKET_TOKEN_RE.sub(_check_malformed, new_report)

    # Remove raw URLs from prose; they are represented in the References section.
    # A URL already followed by a numbered citation is fine; we just drop the URL.
    def _replace_url(_match: re.Match) -> str:
        return ""

    new_report = _URL_RE.sub(_replace_url, new_report)
    # Collapse the double spaces left behind by URL removal.
    new_report = re.sub(r"  +", " ", new_report)

    return new_report, unknown, malformed


def convert_report_to_numbered(
    report: str,
    references: list[dict],
    append_references: bool = True,
    evidences: list[dict] | None = None,
) -> dict:
    """Convert an LLM report's citations to numbered ``[N]`` and append a
    References section.

    ``references`` is the numbered reference list; ``evidences`` (optional)
    supplies ``evidence_id``/``citation_index`` so ``[evidence_XXX]`` citations
    resolve to the right reference even when the reference list itself does not
    repeat each evidence ID.

    Returns a dict with:
      - ``report``: the transformed report (citations -> [N], URLs stripped,
        optional References section appended).
      - ``unknown_citations``: citation tokens with no matching reference.
      - ``malformed_citations``: bracket tokens that look like citations but
        are invalid/unresolvable.
      - ``references_section``: the rendered References section (empty string
        when there are no references).
      - ``citation_map``: mapping citation token -> reference number.
    """
    if not isinstance(report, str):
        report = ""

    if not references:
        # No references: nothing to number.  Return the report unchanged and
        # flag any inline citation as unknown (it cannot be supported).
        lookup: dict[str, int] = {}
        by_identifier: dict[str, dict] = {}
        unknown = []
        for match in list(_EVIDENCE_RE.finditer(report)) + list(_CLAIM_RE.finditer(report)) + list(_SIMPLE_EVIDENCE_RE.finditer(report)):
            token = match.group(1)
            if token not in unknown:
                unknown.append(token)
        return {
            "report": report,
            "unknown_citations": unknown,
            "malformed_citations": [],
            "references_section": "",
            "citation_map": {},
        }

    lookup, by_identifier = _build_lookup(references, evidences)
    references_by_number: dict[int, str] = {}
    for idx, ref in enumerate(references, start=1):
        number = ref.get("index") or idx if isinstance(ref, dict) else idx
        references_by_number[int(number)] = idx

    # Determine whether the report body contains any citation that resolves to
    # a reference.  If citations exist but none resolve, leave the report
    # unchanged rather than appending a References section that supports
    # nothing.  Already-numbered citations count as resolvable when their
    # number exists in the references (so re-running is idempotent).
    body_for_scan = report.split(REFERENCES_HEADING, 1)[0] if REFERENCES_HEADING in report else report
    citation_tokens: list[str] = []
    for pattern in (_EVIDENCE_RE, _CLAIM_RE, _SIMPLE_EVIDENCE_RE):
        for match in pattern.finditer(body_for_scan):
            citation_tokens.append(match.group(1))
    known_numbers = {
        int(ref.get("index") or i)
        for i, ref in enumerate(references, start=1)
        if isinstance(ref, dict)
    }
    resolvable = [
        t for t in citation_tokens
        if _number_for(t, lookup, by_identifier) is not None
    ]
    # Already-numbered citations in the body that match a known reference.
    numbered_in_body = [int(m.group(1)) for m in _NUMBERED_RE.finditer(body_for_scan)]
    resolvable_numbers = [n for n in numbered_in_body if n in known_numbers]
    if citation_tokens and not resolvable and not resolvable_numbers:
        # Citations exist but none are supported by the provided references.
        # Return the report unchanged and flag every token as unknown.
        return {
            "report": report,
            "unknown_citations": sorted(set(citation_tokens)),
            "malformed_citations": [],
            "references_section": "",
            "citation_map": {},
        }

    # Split any existing References section so we only renumber/prose-clean the
    # answer BODY and never mangle the references block (idempotency).
    if REFERENCES_HEADING in report:
        body, _, existing_section = report.partition(REFERENCES_HEADING)
        # Rebuild the section below from the canonical references; drop the
        # stale one.
        body = body.rstrip()
    else:
        body = report

    new_body, unknown, malformed = _replace_inline_citations(
        body, lookup, by_identifier, references_by_number
    )

    # Build citation map for reporting (token -> number) for the tokens that
    # were resolvable, against the original body citations.
    citation_map: dict[str, int] = {}
    for token, number in lookup.items():
        if re.search(rf"\[{re.escape(token)}\]", body, re.IGNORECASE):
            citation_map[token] = number

    references_section = ""
    # Only append a References section when the report actually cites at least
    # one resolvable reference (evidence token or valid numbered citation); a
    # citation-free report should not gain one.  This keeps re-runs idempotent.
    if append_references and (resolvable or resolvable_numbers):
        references_section = _build_references_markdown(references)

    new_report = new_body.rstrip()
    if references_section:
        new_report = new_report + "\n\n" + references_section

    return {
        "report": new_report,
        "unknown_citations": unknown,
        "malformed_citations": malformed,
        "references_section": references_section,
        "citation_map": citation_map,
    }


def validate_numbered_report(
    report: str,
    references: list[dict],
    evidences: list[dict] | None = None,
) -> dict:
    """Deterministic validation of a (possibly already normalized) report.

    Returns structured ``errors`` and ``warnings``.  Does not make semantic
    judgments about whether a claim is true; only checks citation/reference
    mechanical consistency.
    """
    errors: list[dict] = []
    warnings: list[dict] = []

    if not isinstance(report, str):
        report = ""

    lookup, _ = _build_lookup(references, evidences)
    known_identifiers = set(lookup.keys())

    # 1. Malformed / unresolved inline citations (evidence/claim/legacy IDs).
    unresolved: list[str] = []
    for pattern in (_EVIDENCE_RE, _CLAIM_RE, _SIMPLE_EVIDENCE_RE):
        for match in pattern.finditer(report):
            token = match.group(1)
            if token.lower() not in known_identifiers:
                unresolved.append(token)
    if unresolved:
        errors.append({
            "code": "unresolved_citation",
            "message": "Inline citations reference identifiers with no matching source.",
            "tokens": sorted(set(unresolved)),
        })

    # 2. Numbered citations with no corresponding source.
    # Scan the answer BODY (excluding any appended References section) so the
    # "[1]"/"[2]" entries listed in the references are not mistaken for citations.
    body = report.split("## References", 1)[0] if "## References" in report else report
    known_numbers = {int(ref.get("index") or i) for i, ref in enumerate(references, start=1) if isinstance(ref, dict)}
    numbered_used: list[int] = []
    for match in _NUMBERED_RE.finditer(body):
        number = int(match.group(1))
        if number not in numbered_used:
            numbered_used.append(number)
        if number not in known_numbers:
            errors.append({
                "code": "numbered_citation_without_source",
                "message": f"Citation [{number}] has no corresponding reference.",
                "number": number,
            })

    # 3. References never cited in the answer body.
    uncited = sorted(n for n in known_numbers if n not in numbered_used)
    if uncited:
        warnings.append({
            "code": "uncited_references",
            "message": "Some references are not cited in the answer body.",
            "numbers": uncited,
        })

    # 4. Cited references missing from the references section (covered by 1/2;
    #    additionally flag when references list is empty but citations exist).
    #    Match evidence/claim IDs, legacy [E#], and any [N] citation.
    if not references and re.search(r"\[(?:evidence_[A-Za-z0-9_-]+|claim_[A-Za-z0-9_-]+|E\d+|\d{1,3})\]", body):
        errors.append({
            "code": "citations_without_references",
            "message": "Report contains citations but no references list.",
        })

    # 5. Duplicate reference numbering.
    numbers = [int(ref.get("index") or i) for i, ref in enumerate(references, start=1) if isinstance(ref, dict)]
    duplicates = sorted({n for n in numbers if numbers.count(n) > 1})
    if duplicates:
        errors.append({
            "code": "duplicate_reference_numbering",
            "message": "Duplicate reference numbers detected.",
            "numbers": duplicates,
        })

    # 6. Raw URLs appearing in answer prose (outside the References section).
    prose = report.split("## References", 1)[0] if "## References" in report else report
    raw_urls = set(_URL_RE.findall(prose))
    if raw_urls:
        warnings.append({
            "code": "raw_urls_in_prose",
            "message": "Raw URLs appear in answer prose; prefer references-section links.",
            "urls": sorted(raw_urls),
        })

    # 7. Invalid/missing source URLs in the references themselves.
    for i, ref in enumerate(references, start=1):
        if not isinstance(ref, dict):
            continue
        url = ref.get("url") or ref.get("source_url")
        if url and not str(url).lower().startswith(("http://", "https://")):
            warnings.append({
                "code": "invalid_reference_url",
                "message": f"Reference [{i}] has a non-HTTP(S) URL.",
                "number": i,
                "url": str(url),
            })
        if not url and not (ref.get("title") or "").strip():
            warnings.append({
                "code": "reference_without_title_or_url",
                "message": f"Reference [{i}] has neither a title nor a URL.",
                "number": i,
            })

    # 8. Empty references section when citations are present.
    if references and not any(_NUMBERED_RE.search(report) for _ in [0]) and unresolved:
        pass  # already reported via unresolved_citation

    # 9. Missing requirement coverage when requirement metadata exists is
    #    handled by the caller (requirement metadata, not raw report text).  We
    #    expose a hook here but do not invent coverage.

    return {
        "is_valid": not errors,
        "errors": errors,
        "warnings": warnings,
        "unresolved_citations": sorted(set(unresolved)),
        "numbered_citations_used": sorted(set(numbered_used)),
        "references_count": len(references),
    }
