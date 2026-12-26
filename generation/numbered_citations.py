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

import logging
import re
from typing import Any
from urllib.parse import urlparse

logger = logging.getLogger(__name__)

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

    Reference records are authoritative: an evidence_id always resolves to the
    reference whose ``index`` matches the evidence's ``citation_index``.  If an
    evidence record's ``citation_index`` is missing or does not match any
    reference index, the evidence is matched to a reference by source title/URL
    instead.  This prevents a stale or wrong ``citation_index`` from pointing a
    citation at the wrong source.
    """
    lookup: dict[str, int] = {}
    by_identifier: dict[str, dict] = {}

    # Index of references by their reference number (authoritative).
    ref_by_number: dict[int, dict] = {}
    for ref in references:
        if not isinstance(ref, dict):
            continue
        try:
            num = int(ref.get("index") or 0)
        except (TypeError, ValueError):
            continue
        if num > 0:
            ref_by_number[num] = ref

    def _register(token: str, number: int, ref: dict | None = None) -> None:
        key = str(token).lower()
        lookup[key] = int(number)
        if ref is not None:
            by_identifier[key] = ref

    def _ref_for_evidence(ev: dict) -> int | None:
        """Find the correct reference number for an evidence record.

        Prefers the evidence's ``citation_index`` when it matches an existing
        reference.  Otherwise matches by source title/URL against references.
        Returns None when no matching reference exists.
        """
        if not isinstance(ev, dict):
            return None
        citation_index = ev.get("citation_index")
        if citation_index is not None:
            try:
                ci = int(citation_index)
            except (TypeError, ValueError):
                ci = None
            if ci is not None and ci > 0 and ci in ref_by_number:
                return ci
        # Fall back to matching by source title or URL.
        source_title = (ev.get("source_title") or "").strip()
        source_url = (ev.get("source_url") or "").strip()
        for num, ref in ref_by_number.items():
            if source_title and ref.get("title") and str(ref.get("title")).strip() == source_title:
                return num
            if source_url and (ref.get("url") or ref.get("source_url") or "") == source_url:
                return num
        return None

    # Evidence records: evidence_id -> reference number (authoritative match).
    if evidences:
        for idx, ev in enumerate(evidences, start=1):
            if not isinstance(ev, dict):
                continue
            number = _ref_for_evidence(ev)
            if number is None:
                # No reference to map this evidence to: do not register it.
                # Its citations cannot be resolved to a reference number.
                continue
            eid = ev.get("evidence_id")
            if eid:
                _register(eid, number, ev)
            for claim in (ev.get("claims") or []):
                if isinstance(claim, dict) and claim.get("claim_id"):
                    _register(claim["claim_id"], number, ev)

    # References: index + identifiers + covered evidence_ids.
    # References are registered after evidences so they take precedence on any
    # token overlap (a reference's own identifiers always win).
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
                # Register the domain too so "web: domain.com" tokens resolve.
                try:
                    host = urlparse(str(value)).netloc.lower()
                    if host:
                        _register(host, number, ref)
                except Exception:
                    pass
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


def _extract_domain_from_token(token: str) -> str:
    """Extract the domain/host from a citation token that may be a bare
    domain, a domain with path, or a full URL.

    Returns the lowercased host (e.g. ``www.cdomagazine.tech``) or the
    original token stripped of whitespace if no host can be parsed.
    """
    token = token.strip()
    if not token:
        return token
    # If it has a scheme, use urlparse.
    if token.lower().startswith(("http://", "https://")):
        try:
            return urlparse(token).netloc.lower()
        except Exception:
            return token.lower()
    # Otherwise take the part before the first "/" (domain with optional port).
    host = token.split("/", 1)[0].strip().lower()
    return host or token.lower()


def _looks_like_citation_token(token: str) -> bool:
    """True if a bracketed token resembles a citation identifier/URL.

    Recognises evidence_/claim_/tavily_/E# prefixed ids and URLs so unresolved
    such tokens are reported rather than silently kept raw.
    """
    t = token.strip()
    if not t:
        return False
    low = t.lower()
    if low.startswith(("evidence_", "claim_", "tavily_")):
        return True
    if re.fullmatch(r"e\d+", low):
        return True
    if low.startswith(("http://", "https://")) or "." in low and "/" in low:
        return True
    # source_id / product-ish ids that the pipeline may cite by id
    if low.startswith(("src-", "src_", "inv-", "doc-", "web-", "web:")):
        return True
    # "web: <domain>" style citation tokens produced by some synthesis paths.
    if low.startswith("web:") or "web:" in low:
        return True
    return False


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

    # Generic replacement: any bracketed token that resolves to a reference
    # (evidence/claim/tavily/source id, title, or URL) becomes [N].  This
    # handles tavily_<hash> and other identifier formats produced by web
    # evidence, not just evidence_/claim_/E#.
    def _replace_bracketed_token(match: re.Match) -> str:
        token = match.group(1)
        number = _number_for(token, lookup, by_identifier)
        if number is not None:
            return f"[{number}]"
        # Bracketed URL that isn't a known reference: leave for URL handling /
        # flag as malformed if it looks like a URL.
        if _URL_RE.fullmatch(token.strip()) or token.strip().lower().startswith(("http://", "https://")):
            if token not in malformed:
                malformed.append(token)
            return match.group(0)
        low = token.strip().lower()
        # Handle comma-separated web: citations inside one bracket, e.g.
        # [web: domain1.com, web: https://domain2.com/path, web: domain3.com]
        if "web:" in low:
            parts = [p.strip() for p in token.split(",")]
            resolved_numbers: list[int] = []
            unresolved: list[str] = []
            for part in parts:
                plow = part.strip().lower()
                if not plow.startswith("web:"):
                    # Not a web citation; keep it as-is if it looks like a
                    # regular bracketed token, otherwise drop.
                    if _looks_like_citation_token(part.strip()):
                        unresolved.append(part.strip())
                    continue
                rest = part.strip()[4:].strip()
                # Try embedded full URL first.
                url_match = _URL_RE.search(rest)
                part_number = None
                if url_match:
                    part_number = _number_for(url_match.group(0), lookup, by_identifier)
                # Fall back to domain-only match.
                if part_number is None:
                    domain_key = _extract_domain_from_token(rest)
                    part_number = _number_for(domain_key, lookup, by_identifier)
                if part_number is not None:
                    resolved_numbers.append(part_number)
                else:
                    unresolved.append(part.strip())
            # Replace the whole bracket with resolved numbered citations.
            if resolved_numbers:
                replacement = "".join(f"[{n}]" for n in resolved_numbers)
                if unresolved:
                    for u in unresolved:
                        if u not in unknown:
                            unknown.append(u)
                return replacement
            # Nothing resolved: strip the token and report unknowns.
            for u in unresolved:
                if u not in unknown:
                    unknown.append(u)
            return ""
        # "web: <url>" or "web: <domain>" single token: try to extract an
        # embedded URL and resolve it to a reference; otherwise treat as an
        # unknown citation token and strip it.
        if low.startswith("web:"):
            rest = token.strip()[4:].strip()
            url_match = _URL_RE.search(rest)
            if url_match:
                embedded_url = url_match.group(0)
                embedded_number = _number_for(embedded_url, lookup, by_identifier)
                if embedded_number is not None:
                    return f"[{embedded_number}]"
            domain_key = _extract_domain_from_token(rest)
            domain_number = _number_for(domain_key, lookup, by_identifier)
            if domain_number is not None:
                return f"[{domain_number}]"
            if token not in unknown:
                unknown.append(token)
            return ""
        # Unresolvable citation token: replace with a qualification so the
        # claim text is preserved but flagged as lacking verifiable support.
        # Internal IDs such as [evidence_999] never leak to the user.
        if _looks_like_citation_token(token):
            if token not in unknown:
                unknown.append(token)
            return " (unverified)"
        # Unresolvable numbered citation [N] with no matching reference.
        if token.isdigit() and int(token) not in references_by_number:
            return " (unverified)"
        return match.group(0)

    new_report = _BRACKET_TOKEN_RE.sub(_replace_bracketed_token, report)

    # Bracketed URLs that did NOT resolve to a reference: convert to the
    # matching reference number if possible, else drop the URL (not leave []).
    def _replace_bracketed_url(match: re.Match) -> str:
        token = match.group(1).strip()
        if token.lower().startswith(("http://", "https://")):
            number = _number_for(token, lookup, by_identifier)
            if number is not None:
                return f"[{number}]"
            # Unresolved URL: qualify rather than stripping, so the claim is
            # flagged as lacking verifiable support instead of appearing as a
            # bare assertion.
            return " (unverified)"
        return match.group(0)

    new_report = _BRACKET_TOKEN_RE.sub(_replace_bracketed_url, new_report)

    # Bare (unbracketed) URLs in prose: remove; they are represented in the
    # References section.  Do not leave stray punctuation/brackets behind.
    new_report = _URL_RE.sub("", new_report)
    # Clean up leftover empty brackets / doubled spaces from removals.
    new_report = re.sub(r"\[\s*\]", "", new_report)
    new_report = re.sub(r"  +", " ", new_report)

    return new_report, unknown, malformed


_UNRESOLVED_HEADING_RE = re.compile(
    r"^\s*#{1,4}\s*(?:unresolved\s+questions|open\s+questions|unresolved\s+items|"
    r"questions\s+for\s+follow[- ]?up|outstanding\s+questions)\s*.*$",
    re.IGNORECASE | re.MULTILINE,
)


def strip_unresolved_questions_section(report: str) -> str:
    """Remove a trailing standalone "Unresolved/Open Questions" section.

    The synthesis prompt must not emit one (limitations belong in the relevant
    section), but if the model still does, deterministically drop that section
    rather than leaving a generic unanswered-question list at the end.  Other
    limitation/uncertainty prose is preserved.
    """
    if not report:
        return report
    lines = report.splitlines()
    # Find the last heading matching an unresolved-questions pattern.
    cut_at: int | None = None
    for i, line in enumerate(lines):
        if _UNRESOLVED_HEADING_RE.match(line):
            cut_at = i
    if cut_at is None:
        return report
    # Keep everything before the heading; drop the section (and any trailing
    # blank lines).  If the heading was the very first content, return the
    # preamble before it if any, else an empty string (caller handles).
    kept = "\n".join(lines[:cut_at]).rstrip()
    return kept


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
        # No references: nothing to number.  Strip any inline citation
        # identifiers so internal IDs (evidence_*, claim_*, E*) never leak
        # into user-facing output when there are no references to resolve
        # them against.
        lookup: dict[str, int] = {}
        by_identifier: dict[str, dict] = {}
        unknown = []
        for match in list(_EVIDENCE_RE.finditer(report)) + list(_CLAIM_RE.finditer(report)) + list(_SIMPLE_EVIDENCE_RE.finditer(report)):
            token = match.group(1)
            if token not in unknown:
                unknown.append(token)
        # Strip all citation tokens from the report body.
        stripped = report
        for pattern in (_EVIDENCE_RE, _CLAIM_RE, _SIMPLE_EVIDENCE_RE):
            stripped = pattern.sub("", stripped)
        stripped = re.sub(r"\s{2,}", " ", stripped)
        return {
            "report": stripped,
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
        # Strip unresolved citation tokens from the report so internal IDs
        # such as [evidence_999] do not leak to the user.
        stripped = report
        for pattern in (_EVIDENCE_RE, _CLAIM_RE, _SIMPLE_EVIDENCE_RE, _NUMBERED_RE):
            stripped = pattern.sub("", stripped)
        # Clean up double spaces from removals.
        stripped = re.sub(r"  +", " ", stripped)
        return {
            "report": stripped,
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
    # citation_map covers evidence/claim/URL tokens that were converted; unknown
    # covers unresolvable citation tokens; resolvable_numbers covers already-
    # numbered [N] citations that match references.
    if append_references and (citation_map or unknown or resolvable_numbers):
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


def cited_references_from_report(
    report: str,
    references: list[dict],
    evidences: list[dict] | None = None,
) -> list[dict] | None:
    """Return the references actually cited in ``report``, in citation order,
    preserving their original ``index`` values (so they match inline [N]).

    Returns None when no numbered citations are present (caller should keep its
    own displayed list) or when a referenced index has no matching object.
    Only genuinely cited sources are included; unused/retrieved-but-uncited
    sources are excluded.
    """
    if not isinstance(report, str) or not references:
        return None
    body = report.split("## References", 1)[0] if "## References" in report else report
    # Which numbers are cited in the body (the References section itself is not
    # a citation).
    cited_numbers: list[int] = []
    seen: set[int] = set()
    for match in _NUMBERED_RE.finditer(body):
        n = int(match.group(1))
        if n not in seen:
            seen.add(n)
            cited_numbers.append(n)
    if not cited_numbers:
        return None
    ref_by_index = {
        int(r.get("index")): r
        for r in references
        if isinstance(r, dict) and r.get("index") is not None
    }
    ordered: list[dict] = []
    for n in cited_numbers:
        ref = ref_by_index.get(n)
        if ref is not None:
            ordered.append(ref)
    return ordered or None


# Generic, non-specific absence statements the synthesizer tends to repeat
# once per requirement/section.  These are collapsed to a single concise
# disclosure so the report does not flood the reader with the same filler.
_GENERIC_ABSENCE_PATTERN = re.compile(
    r"(?i)\b(?:"
    r"evidence\s+not\s+retrieved"
    r"|evidence\s+(?:was|is)\s+not\s+(?:retrieved|available|found)"
    r"|information\s+not\s+(?:available|in\s+the\s+retrieved\s+evidence)"
    r"|no\s+evidence\s+(?:was|is)\s+retrieved"
    r"|(?:no|insufficient)\s+(?:relevant\s+)?evidence\b"
    r"|could\s+not\s+be\s+retrieved|could\s+not\s+be\s+verified"
    r"|not\s+available\s+in\s+the\s+retrieved\s+evidence"
    r"|data\s+not\s+available"
    r"|evidence\s+unavailable"
    r")\b",
)

# Named entities that, when paired with a generic absence line, indicate the
# statement is actually a specific (per-entity) limitation and should be kept.
_SPECIFIC_ENTITY_WORDS = re.compile(
    r"\b(?:NVIDIA|AMD|Intel|Anthropic|Microsoft|Amazon|Google|Meta|Apple|"
    r"Tesla|Broadcom|Qualcomm|CUDA|Blackwell|Rubin|Hopper|GPU|TPU|server|"
    r"datacenter|data\s+centre)\b",
    re.IGNORECASE,
)


def _is_generic_absence_line(line: str) -> bool:
    """True when a line is a generic absence statement with no specific
    figure/metric/entity qualifier that would make it a real limitation."""
    if not _GENERIC_ABSENCE_PATTERN.search(line or ""):
        return False
    # Keep lines that carry a specific qualifier (a number or a named entity).
    if re.search(r"\d", line):
        return False
    if _SPECIFIC_ENTITY_WORDS.search(line or ""):
        return False
    return True


def consolidate_generic_limitation_fillers(report: str) -> str:
    """Collapse repeated generic 'evidence not retrieved' filler into one
    concise disclosure, preserving specific limitations.  Deterministic and
    non-fabricating: only generic absence sentences (no number/entity) are
    removed/merged; specific limitations are kept (exact duplicates removed)."""
    if not report:
        return report
    lines = report.splitlines()
    out: list[str] = []
    generic_pending = 0
    specific_seen: set[str] = set()
    note_emitted = False
    changed = False

    for line in lines:
        if _is_generic_absence_line(line):
            generic_pending += 1
            changed = True
            continue
        # Flush any pending generic filler as a single note (emitted once).
        if generic_pending:
            if not note_emitted:
                out.append(
                    "_Note: Some requested information was not available in "
                    "the retrieved sources and could not be independently "
                    "verified._"
                )
                note_emitted = True
            generic_pending = 0
            changed = True
        # Remove exact duplicates of specific limitation lines (keep first).
        stripped = line.strip()
        if stripped and _looks_like_limitation_line(stripped):
            if stripped in specific_seen:
                changed = True
                continue
            specific_seen.add(stripped)
        out.append(line)
    if generic_pending and not note_emitted:
        out.append(
            "_Note: Some requested information was not available in the "
            "retrieved sources and could not be independently verified._"
        )
        changed = True
    if not changed:
        return report
    consolidated = "\n".join(out)
    logger.info(
        "Consolidated generic limitation filler in report (%d line(s) collapsed).",
        len(lines) - len(out),
    )
    return consolidated


def _looks_like_limitation_line(line: str) -> bool:
    return bool(
        _GENERIC_ABSENCE_PATTERN.search(line)
        or re.search(r"\b(?:not|no|could not|unable to|unavailable)\b", line, re.IGNORECASE)
    )


def rebuild_references_section(report: str, cited_references: list[dict]) -> str:
    """Replace any existing '## References' section in ``report`` with one
    built from ``cited_references`` (preserving each entry's original index),
    so the in-report bibliography contains exactly the cited sources."""
    if not cited_references:
        return report
    section = _build_references_markdown(cited_references)
    if "## References" in report:
        before = report.split("## References", 1)[0].rstrip()
        return before + "\n\n" + section
    return report.rstrip() + "\n\n" + section


_DENIAL_PHRASE_RE = re.compile(
    r"(?:"
    r"\bno\s+(?:evidence|data|information|details|disclosure|partnerships?|investments?|deal|deals|stake|stakes|terms)\b"
    r"|\bwithout\s+(?:any\s+)?(?:evidence|data|information|details|disclosure)\b"
    r"|\b(?:not|never)\s+(?:retrieved|available|found|obtained|verified|able\s+to\s+retrieve|able\s+to\s+verify)\b"
    r"|\bcould\s+not\s+(?:be\s+)?(?:retrieved|verified|obtained|found|verif(?:y|ied)|confirm(?:ed)?)\b"
    r"|\bunable\s+to\s+(?:retrieve|verify|obtain|find)\b"
    r")",
    re.IGNORECASE,
)


def _entity_keys_in_text(text: str) -> set[str]:
    """Lowercase entity-ish tokens mentioned in a text (crude but sufficient for
    denial cross-checking): multiword capitalized phrases and known company-ish
    words.  Used to match a denial sentence against entities with evidence."""
    keys: set[str] = set()
    # Explicit Camel/MultiCapitalized phrases (e.g. "NVIDIA", "Amazon", "Microsoft",
    # "Anthropic", "NVIDIA Corporation")
    for m in re.finditer(r"\b([A-Z][A-Za-z&]*(?:\s+[A-Z][A-Za-z&]*){0,3})\b", text):
        candidate = m.group(1).strip(" ,.;:()")
        if len(candidate) < 2:
            continue
        # Skip common sentence starters/words that are not entities.
        if candidate.lower() in (
            "the", "this", "that", "these", "those", "it", "its", "i", "a", "an",
            "in", "on", "for", "to", "and", "or", "but", "is", "are", "was", "were",
            "not", "no", "never", "retrieved", "available", "evidence", "data",
            "information", "details", "disclosure", "partnership", "partnerships",
            "investment", "investments", "deal", "deals", "stake", "stakes",
            "terms", "however", "because", "although", "while", "with", "from",
            "as", "at", "by", "of", "he", "she", "they", "we", "you",
        ):
            continue
        keys.add(candidate.lower())
    return keys


def _entity_from_title_loose(title: str) -> str:
    """Crude entity key from a source title (first capitalized word(s) before a
    corporate suffix or a known company keyword). Lowercased for matching."""
    m = re.match(
        r"^([A-Z][A-Za-z&]*(?:\s+[A-Z][A-Za-z&]*){0,2}?)\s+"
        r"(?:Inc\.?|Corporation|Corp\.?|Ltd\.?|LLC|plc|SA|NV|AG|Group|Holdings|"
        r"Technologies|Labs?|Bio|Systems?|AI|Research)\b",
        title,
    )
    if m:
        return m.group(1).lower()
    # Fallback: first capitalized word.
    m2 = re.match(r"^([A-Z][A-Za-z&]+)", title)
    return m2.group(1).lower() if m2 else ""


def validate_report_entity_denials(
    report: str, evidence: list[dict]
) -> list[dict]:
    """Flag sentences in ``report`` that deny evidence for an entity which
    actually has retrieved evidence (e.g. 'Amazon evidence was not retrieved'
    while Amazon evidence is present).  Returns warnings; never rewrites the
    report (the LLM narrative is left intact but surfaced for review)."""
    if not isinstance(report, str) or not evidence:
        return []

    # Lowercase entity keys that have evidence (subjects, objects, entity_names,
    # and source-title entities).
    entities_with_evidence: set[str] = set()
    for ev in evidence:
        if not isinstance(ev, dict):
            continue
        expanded = ev.get("expanded_context") or {}
        names = ev.get("entity_names")
        if isinstance(names, str):
            names = [names]
        for n in (names or []):
            if n:
                entities_with_evidence.add(str(n).lower())
        for claim in expanded.get("claims") or []:
            if isinstance(claim, dict):
                for key in ("subject", "object"):
                    v = claim.get(key)
                    if v:
                        entities_with_evidence.add(str(v).lower())
        for src in expanded.get("sources") or []:
            if isinstance(src, dict):
                title = src.get("source_title") or src.get("title")
                if title:
                    entities_with_evidence.add(_entity_from_title_loose(str(title)))
        # Top-level fields on the evidence record (adapter shape).
        top_title = ev.get("source_title") or ev.get("source")
        if isinstance(top_title, dict):
            top_title = top_title.get("title") or top_title.get("source_title")
        if top_title:
            entities_with_evidence.add(_entity_from_title_loose(str(top_title)))
        # Claims may live at the top level too.
        top_claims = ev.get("claims")
        if isinstance(top_claims, dict):
            top_claims = list(top_claims.values())
        for claim in top_claims or []:
            if isinstance(claim, dict):
                for key in ("subject", "object"):
                    v = claim.get(key)
                    if v:
                        entities_with_evidence.add(str(v).lower())

    if not entities_with_evidence:
        return []

    warnings: list[dict] = []
    # Split into sentences to match denials to the same sentence's entities.
    for sentence in re.split(r"(?<=[.!?])\s+", report):
        if not _DENIAL_PHRASE_RE.search(sentence):
            continue
        mentioned = _entity_keys_in_text(sentence)
        # An entity with evidence is mentioned in this denying sentence.
        for ev_entity in entities_with_evidence:
            if not ev_entity:
                continue
            # Match multiword entities as substrings, or single-word equality.
            if ev_entity in mentioned or any(
                ev_entity == m or ev_entity in m or m in ev_entity
                for m in mentioned
                if len(m) >= 3
            ):
                warnings.append({
                    "code": "evidence_denied_but_present",
                    "message": (
                        f"Report denies evidence for '{ev_entity}' but retrieved "
                        f"evidence exists for that entity; verify the narrative."
                    ),
                    "entity": ev_entity,
                })
                break
    return warnings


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
