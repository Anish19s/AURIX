import re
from typing import Any


def collect_valid_citations(initial_results: dict, followup_results: dict) -> dict:
    evidence_ids = set()
    claim_ids = set()
    urls = set()

    for task in initial_results.get("completed_tasks", []):
        result = task.get("result", {})

        for evidence in result.get("evidences", []):
            evidence_id = evidence.get("evidence_id")
            if evidence_id:
                evidence_ids.add(evidence_id)

        claims = result.get("claims", {})
        for claim_id in claims:
            claim_ids.add(claim_id)

        # Collect URLs when initial results come from web search.
        for source in result.get("results", []):
            url = source.get("url")
            if url:
                urls.add(url)

    for item in followup_results.get("final_results", []):
        result = item.get("result", {})

        for source in result.get("results", []):
            url = source.get("url")
            if url:
                urls.add(url)

    return {
        "evidence_ids": evidence_ids,
        "claim_ids": claim_ids,
        "urls": urls
    }


def find_uncited_sentences(report: str) -> list:
    sentences = re.split(r"(?<=[.!?])\s+", report.strip())

    uncited = []

    for sentence in sentences:
        sentence = sentence.strip()

        if not sentence:
            continue

        if not re.search(
            r"\[(evidence_[A-Za-z0-9_-]+|claim_[A-Za-z0-9_-]+)\]|https?://",
            sentence
        ):
            uncited.append(sentence)

    return uncited


def validate_citations(report: str, valid_citations: dict) -> dict:
    cited_ids = set(re.findall(r"\[(evidence_[A-Za-z0-9_-]+|claim_[A-Za-z0-9_-]+)\]", report))
    cited_urls = set(re.findall(r"https?://[^\s\])>]+", report))

    valid_ids = valid_citations["evidence_ids"] | valid_citations["claim_ids"]
    invalid_evidence_ids = cited_ids.intersection(
        {item for item in cited_ids if item.startswith("evidence_")}
    ) - valid_citations["evidence_ids"]

    invalid_claim_ids = cited_ids.intersection(
        {item for item in cited_ids if item.startswith("claim_")}
    ) - valid_citations["claim_ids"]
    invalid_urls = cited_urls - valid_citations["urls"]
    uncited_sentences = find_uncited_sentences(report)

    return {
        "valid": (
            not invalid_evidence_ids
            and not invalid_claim_ids
            and not invalid_urls
            and not uncited_sentences
        ),        
        "invalid_evidence_ids": sorted(invalid_evidence_ids),
        "invalid_claim_ids": sorted(invalid_claim_ids),
        "invalid_urls": sorted(invalid_urls),
        "uncited_sentences": uncited_sentences,
        "citation_coverage_valid": len(uncited_sentences) == 0
    }


# Metric synonym normalization map - explicit, limited set
METRIC_SYNONYMS = {
    "token cost": ["token cost", "cost per token", "cost/token"],
    "inference performance": ["inference performance", "inference throughput", "inference speed", "generation throughput", "mlperf inference"],
    "training performance": ["training performance", "training throughput", "training speed", "mlperf training"],
    "revenue": ["revenue", "sales", "turnover"],
    "market cap": ["market cap", "market capitalization", "market value", "valuation"],
    "market share": ["market share", "marketshare", "share of market"],
    "throughput": ["throughput", "tokens per second", "tokens/sec", "tps"],
    "latency": ["latency", "response time", "time to first token", "ttft"],
}


def _normalize_metric(metric: str) -> str:
    """Normalize metric to canonical form using explicit synonym map."""
    if not metric:
        return ""
    metric_lower = metric.lower().strip()
    for canonical, synonyms in METRIC_SYNONYMS.items():
        if any(syn.lower() in metric_lower for syn in synonyms):
            return canonical
    return metric_lower


def _extract_entities(text: str) -> list[str]:
    """Extract capitalized entity names from text."""
    if not text:
        return []
    # Match capitalized words and common product patterns
    # Use a regex that captures multi-word entities (including single capital letters like "A" in "Product A")
    entities = re.findall(r'\b([A-Z][a-zA-Z0-9]*(?:\s+[A-Z][a-zA-Z0-9]*)*)\b', text)
    # Also extract individual capitalized words from multi-word entities
    all_entities = []
    for e in entities:
        all_entities.append(e)
        # Split multi-word entities
        words = e.split()
        for w in words:
            if len(w) > 1 and w not in all_entities:
                all_entities.append(w)
    # Also capture single capital letters that are part of multi-word entities
    single_caps = re.findall(r'\b([A-Z])\b', text)
    for c in single_caps:
        if len(c) > 1 and c not in all_entities:
            all_entities.append(c)
    # Filter out common words
    stopwords = {"The", "This", "That", "These", "Those", "A", "An", "And", "Or", "But", "In", "On", "At", "To", "For", "Of", "With", "By", "From", "As", "Is", "Are", "Was", "Were", "Has", "Have", "Had", "Will", "Would", "Could", "Should", "May", "Might", "Up", "Down", "Over", "Under", "Out", "Into", "Upon", "Introduced", "Including", "Built", "Co", "Designed", "Deliver"}
    return [e for e in all_entities if e not in stopwords and len(e) > 1]


def _extract_numerical_claims(text: str) -> list[dict]:
    """Extract numerical claims with context: value, unit, qualifier, surrounding text."""
    if not text:
        return []
    
    claims = []
    # Patterns: "10x", "30x", "10 times", "30 times", "10%", "30 percent", "up to 10x", "approximately 30x", "projected 10x"
    # Pattern 1: with qualifier - "up to 10x", "approximately 30x", "projected 10x" - 3 groups: qualifier, number, unit
    pattern1 = r'(up to|approximately|approx\.?|roughly|about|more than|over|at least|at most|projected|estimated|forecast|guidance|expected|target)\s+(\d+(?:\.\d+)?)\s*(x|times|percent|%)'
    # Pattern 2: without qualifier - "10x", "30x", "30x performance", "30x increase" - 2 groups: number, unit
    pattern2 = r'(\d+(?:\.\d+)?)\s*(x|times|percent|%)'
    # Pattern 3: currency - 2 groups: number, unit
    pattern3 = r'(\d+(?:\.\d+)?)\s*(billion|million|trillion)'
    
    for pattern, claim_type, expected_groups in [
        (pattern1, 'multiplier', 3),
        (pattern2, 'multiplier', 2),
        (pattern3, 'currency', 2)
    ]:
        for match in re.finditer(pattern, text, re.IGNORECASE):
            groups = match.groups()
            if claim_type == 'multiplier' and len(groups) >= expected_groups:
                if expected_groups == 3:
                    qualifier = groups[0].lower() if groups[0] else ""
                    try:
                        value = float(groups[1])
                        unit = groups[2].lower()
                        claims.append({
                            "type": "multiplier",
                            "value": value,
                            "unit": unit,
                            "qualifier": qualifier,
                            "span": match.span(),
                            "text": match.group(0)
                        })
                    except (ValueError, IndexError):
                        pass
                elif expected_groups == 2:
                    qualifier = ""
                    try:
                        value = float(groups[0])
                        unit = groups[1].lower()
                        claims.append({
                            "type": "multiplier",
                            "value": value,
                            "unit": unit,
                            "qualifier": qualifier,
                            "span": match.span(),
                            "text": match.group(0)
                        })
                    except (ValueError, IndexError):
                        pass
            elif claim_type == 'currency' and len(groups) >= 2:
                try:
                    value = float(groups[0])
                    unit = groups[1].lower()
                    claims.append({
                        "type": "currency",
                        "value": value,
                        "unit": unit,
                        "qualifier": "",
                        "span": match.span(),
                        "text": match.group(0)
                    })
                except (ValueError, IndexError):
                    pass
    
    # Deduplicate claims by (value, unit) - keep the one with qualifier if available
    # This handles cases where pattern1 (with qualifier) and pattern2 (without) match the same number
    seen = {}
    for c in claims:
        key = (c["value"], c["unit"])
        if key not in seen:
            seen[key] = c
        else:
            # Prefer the one with qualifier (more informative)
            if c.get("qualifier") and not seen[key].get("qualifier"):
                seen[key] = c
    return list(seen.values())


# ---------------------------------------------------------------------------
# Date / period extraction
# ---------------------------------------------------------------------------

_DATE_PATTERNS = [
    # ISO date: 2024-12-31
    (r"\b(\d{4})-(\d{1,2})-(\d{1,2})\b", "iso"),
    # Month DD, YYYY: December 31, 2024
    (r"\b(January|February|March|April|May|June|July|August|September|October|November|December)\s+(\d{1,2}),?\s+(\d{4})\b", "month_day_year"),
    # DD Month YYYY: 31 December 2024
    (r"\b(\d{1,2})\s+(January|February|March|April|May|June|July|August|September|October|November|December)\s+(\d{4})\b", "day_month_year"),
    # Quarter: Q1 2024, Q2 2025
    (r"\bQ([1-4])\s+(\d{4})\b", "quarter"),
    # Calendar/fiscal year: FY2024, FY 2024, calendar 2024, in 2024
    (r"\b(?:FY|Fiscal\s+Year|Calendar\s+Year)?\s*(\d{4})\b", "year"),
]


def _extract_dates_periods(text: str) -> list[dict]:
    """Extract dates and reporting periods from text.

    Returns a list of dicts with keys: ``kind`` ("iso", "month_day_year",
    "day_month_year", "quarter", "year"), ``raw`` (matched text), ``value``
    (normalized string), ``start``/``end`` (match span).
    """
    if not text:
        return []
    results: list[dict] = []
    for pattern, kind in _DATE_PATTERNS:
        for match in re.finditer(pattern, text, re.IGNORECASE):
            raw = match.group(0)
            if kind == "iso":
                value = f"{match.group(1)}-{int(match.group(2)):02d}-{int(match.group(3)):02d}"
            elif kind == "month_day_year":
                months = {
                    "january": 1, "february": 2, "march": 3, "april": 4,
                    "may": 5, "june": 6, "july": 7, "august": 8,
                    "september": 9, "october": 10, "november": 11, "december": 12,
                }
                m = months.get(match.group(1).lower())
                value = f"{match.group(3)}-{m:02d}-{int(match.group(2)):02d}" if m else raw
            elif kind == "day_month_year":
                months = {
                    "january": 1, "february": 2, "march": 3, "april": 4,
                    "may": 5, "june": 6, "july": 7, "august": 8,
                    "september": 9, "october": 10, "november": 11, "december": 12,
                }
                m = months.get(match.group(2).lower())
                value = f"{match.group(3)}-{m:02d}-{int(match.group(1)):02d}" if m else raw
            elif kind == "quarter":
                value = f"Q{match.group(1)} {match.group(2)}"
            elif kind == "year":
                value = match.group(1)
            else:
                value = raw
            results.append({
                "kind": kind,
                "raw": raw,
                "value": value,
                "start": match.start(),
                "end": match.end(),
            })
    return results


def _dates_overlap(claim_dates: list[dict], ev_dates: list[dict]) -> bool:
    """Return True if any claim date/period is compatible with any evidence date.

    Compatible means exact match (same normalized value) or a claim year that
    contains an evidence quarter/date.  Returns False when both sides have dates
    but none match — evidence from a different period does not support a
    claim about a specific date.
    """
    if not claim_dates or not ev_dates:
        return True  # No dates to compare — cannot assert a date mismatch.

    claim_values = {d["value"] for d in claim_dates}
    ev_values = {d["value"] for d in ev_dates}

    # Direct exact match.
    if claim_values & ev_values:
        return True

    # Claim year contains evidence quarter/date: claim "2024" vs evidence "Q2 2024".
    for cv in claim_values:
        for ev in ev_dates:
            if ev["kind"] == "quarter" and cv in ev["value"]:
                return True
            if ev["kind"] == "iso" and ev["value"].startswith(cv + "-"):
                return True
            if ev["kind"] in ("month_day_year", "day_month_year") and ev["value"].startswith(cv + "-"):
                return True

    # Both have years but they differ.
    claim_years = {d["value"] for d in claim_dates if d["kind"] == "year"}
    ev_years = {d["value"] for d in ev_dates if d["kind"] == "year"}
    if claim_years and ev_years and not (claim_years & ev_years):
        return False

    return False


# ---------------------------------------------------------------------------
# Relationship keyword extraction
# ---------------------------------------------------------------------------

_RELATIONSHIP_CATEGORIES = {
    "partnership": ["partner", "partnership", "strategic", "alliance", "collaborat", "joint venture", "cooperat"],
    "supply": ["supply", "manufactur", "produce", "vendor", "supplier", "supply agreement"],
    "investment": ["invest", "funding", "capital", "convertible note", "equity", "stake"],
    "acquisition": ["acquir", "acquisition", "buy", "purchase", "merger", "takeover"],
}


def _extract_relationship_types(text: str) -> set[str]:
    """Extract relationship categories mentioned in text.

    Returns a set of canonical relationship type names found in the text.
    """
    if not text:
        return set()
    text_lower = text.lower()
    found: set[str] = set()
    for category, keywords in _RELATIONSHIP_CATEGORIES.items():
        for kw in keywords:
            if kw in text_lower:
                found.add(category)
                break
    return found


def _relationships_compatible(claim_rels: set[str], ev_rels: set[str]) -> bool:
    """Return True if claim relationship types are compatible with evidence.

    If either side has no relationship types, returns True (cannot assert mismatch).
    If both have types and they overlap, returns True.
    If both have types and they don't overlap, returns False.
    """
    if not claim_rels or not ev_rels:
        return True
    return bool(claim_rels & ev_rels)


# ---------------------------------------------------------------------------
# Benchmark extraction
# ---------------------------------------------------------------------------

_BENCHMARK_PATTERNS = [
    r"\bMLPerf\s+(?:Inference|Training|Cloud|Edge|Client)\b",
    r"\bMLPerf\b",
    r"\bSPEC\s+(?:CPU|Int|FP|Rate|Speed)\b",
    r"\bSPEC\b",
    r"\bTPC\s+(?:C|H|DS|E|W)\b",
    r"\bTPC\b",
    r"\b(?:industry\s+)?benchmark\b",
]


def _extract_benchmarks(text: str) -> set[str]:
    """Extract benchmark names mentioned in text.

    Prefers longer, more specific matches (e.g. ``MLPerf Inference`` over bare
    ``MLPerf``) so that different benchmark suites are distinguished.
    """
    if not text:
        return set()
    matches: list[str] = []
    for pattern in _BENCHMARK_PATTERNS:
        for match in re.finditer(pattern, text, re.IGNORECASE):
            matches.append(match.group(0).strip())
    # Deduplicate: if a shorter match is contained within a longer one, drop it.
    matches.sort(key=len, reverse=True)
    kept: list[str] = []
    for m in matches:
        if not any(m in k for k in kept):
            kept.append(m)
    return set(kept)


def _benchmarks_compatible(claim_bms: set[str], ev_bms: set[str]) -> bool:
    """Return True if claim benchmarks are compatible with evidence benchmarks.

    If either side has no benchmarks, returns True. If both have benchmarks
    and they don't overlap, returns False (different benchmarks).
    """
    if not claim_bms or not ev_bms:
        return True
    return bool(claim_bms & ev_bms)


# ---------------------------------------------------------------------------
# Currency amount comparison
# ---------------------------------------------------------------------------

def _currency_claims(numerical_claims: list[dict]) -> list[dict]:
    """Return only currency-typed numerical claims."""
    return [c for c in numerical_claims if c.get("type") == "currency"]


def _amounts_compatible(claim_amounts: list[dict], ev_amounts: list[dict]) -> bool:
    """Return True if any claim currency amount is approximately matched by
    any evidence currency amount (within 2x tolerance for order-of-magnitude
    differences, exact for close values).

    Returns False when both sides have amounts but none are compatible —
    evidence about a different amount does not support a claim about a
    specific figure.
    """
    if not claim_amounts or not ev_amounts:
        return True  # No amounts to compare — cannot assert an amount mismatch.

    for ca in claim_amounts:
        for ea in ev_amounts:
            if ca["unit"] != ea["unit"]:
                continue
            # Exact match.
            if ca["value"] == ea["value"]:
                return True
            # Within 2x tolerance (order-of-magnitude sanity, not equality).
            if ea["value"] > 0 and 0.5 <= ca["value"] / ea["value"] <= 2.0:
                return True
    return False


def _get_evidence_claims(evidence: dict) -> list[dict]:
    """Extract all claims from an evidence record."""
    claims = []
    expanded = evidence.get("expanded_context") or {}
    
    # Claims from expanded_context.claims
    for claim in expanded.get("claims", []):
        if isinstance(claim, dict):
            claims.append({
                "claim_id": claim.get("claim_id"),
                "subject": claim.get("subject") or claim.get("subject_text"),
                "predicate": claim.get("predicate"),
                "object": claim.get("object") or claim.get("object_text"),
                "description": claim.get("description"),
                "evidence_text": claim.get("evidence_text"),
            })
    
    # Also include evidence-level text as a claim-like structure
    evidence_text = evidence.get("text") or evidence.get("evidence_text") or expanded.get("evidence_text") or ""
    if evidence_text:
        claims.append({
            "claim_id": None,
            "subject": None,
            "predicate": None,
            "object": None,
            "description": evidence_text,
            "evidence_text": evidence_text,
        })
    
    return claims


def _extract_comparison_info_from_claim(claim: dict) -> dict:
    """Extract comparison direction and targets from a structured claim."""
    result = {"direction": None, "targets": [], "subject": None}
    
    subject = claim.get("subject")
    predicate = claim.get("predicate")
    object_text = claim.get("object")
    
    if subject:
        result["subject"] = subject.strip()
    
    if object_text:
        # Extract targets from object - look for explicit comparison targets
        # First try to find "versus X" or "beats X" or "lower than X" in the object
        obj_lower = object_text.lower()
        # Look for explicit comparison targets in the object
        for pattern in [r'versus\s+(\w+(?:\s+\w+)*)', r'beats\s+(\w+(?:\s+\w+)*)', r'lower than\s+(\w+(?:\s+\w+)*)', r'outperforms\s+(\w+(?:\s+\w+)*)']:
            match = re.search(pattern, obj_lower, re.IGNORECASE)
            if match:
                result["targets"].append(match.group(1).strip())
        # Also try to extract all capitalized word sequences from the object
        # Use a regex that captures multi-word entities (including single capital letters like "B" in "Product B")
        entities = re.findall(r'\b([A-Z][a-zA-Z0-9]*(?:\s+[A-Z][a-zA-Z0-9]*)*)\b', object_text)
        # Also capture single capitalized words
        single_words = re.findall(r'\b([A-Z][a-zA-Z0-9]+)\b', object_text)
        # Also capture single capital letters that are part of multi-word entities
        single_caps = re.findall(r'\b([A-Z])\b', object_text)
        all_entities = list(dict.fromkeys(entities + single_words + single_caps))  # preserve order, remove duplicates
        for e in all_entities:
            if e not in result["targets"] and e != result["subject"]:
                result["targets"].append(e)
    
    # Determine direction from predicate
    if predicate:
        pred_lower = predicate.lower()
        if any(w in pred_lower for w in ["outperform", "exceed", "surpass", "beat", "better", "superior", "higher", "greater", "faster", "stronger"]):
            result["direction"] = "better"
        elif any(w in pred_lower for w in ["lower", "less", "below", "under", "slower", "weaker"]):
            result["direction"] = "lower"
        elif any(w in pred_lower for w in ["versus", "vs", "compared"]):
            result["direction"] = "vs"
    
    return result


def _extract_comparison_info(text: str) -> dict:
    """Extract comparison direction and targets from text (fallback for unstructured text)."""
    if not text:
        return {"direction": None, "targets": [], "subject": None}
    
    result = {"direction": None, "targets": [], "subject": None}
    
    # First, extract all entities from the text
    entities = _extract_entities(text)
    
    # Look for comparison patterns between entities
    # Pattern: Entity1 beats/outperforms/lower than Entity2
    # Try to find the comparison verb and capture the nearest entities on each side
    
    # Sort entities by length (longest first) to prefer specific matches over partial ones
    sorted_entities = sorted(entities, key=lambda e: len(e), reverse=True)
    
    comparison_verb = r'(?:beats|outperforms|exceeds|surpasses|better than|superior to|lower than|less than|lower cost than|less cost than|above|higher than|greater than|versus|vs)'
    
    # Try to find a comparison between two entities
    # Use a pattern that captures the nearest entities around the comparison verb
    for entity in sorted_entities:
        # Check if this entity is followed by a comparison verb and another entity
        for other_entity in sorted_entities:
            if entity == other_entity:
                continue
            # Build a regex to match: entity comparison_verb other_entity
            # Escape special characters
            esc_entity = re.escape(entity)
            esc_other = re.escape(other_entity)
            pattern = rf'{esc_entity}\s+{comparison_verb}\s+{esc_other}'
            match = re.search(pattern, text, re.IGNORECASE)
            if match:
                # Determine direction
                verb_match = re.search(comparison_verb, text, re.IGNORECASE)
                verb = verb_match.group(0).lower() if verb_match else ""
                
                if any(w in verb for w in ["beats", "outperforms", "exceeds", "surpasses", "better", "superior", "higher", "greater"]):
                    direction = "better"
                elif any(w in verb for w in ["lower", "less", "below", "under"]):
                    direction = "lower"
                else:
                    direction = "vs"
                
                result["subject"] = entity
                result["targets"] = [other_entity]
                result["direction"] = direction
                return result
    
    # If no entity-to-entity comparison found, fall back to text-based patterns
    # "A vs B", "A versus B", "A compared to B"
    vs_match = re.search(r'(.+?)\s+(?:vs|versus|compared to|compared with)\s+(.+?)(?:\s+(?:in|for|on|during)\s+\w+.*)?$', text, re.IGNORECASE)
    if vs_match:
        subject = vs_match.group(1).strip()
        target = vs_match.group(2).strip()
        # Clean up the target - remove trailing punctuation and whitespace
        target = re.sub(r'\s+(?:in|for|on|during)\s+.*$', '', target, flags=re.IGNORECASE).strip()
        target = target.rstrip('.,;:!?').strip()
        
        # If the subject is too long (more than 4 words), try to extract just the first entity
        if len(subject.split()) > 4:
            entities = _extract_entities(text)
            if entities:
                # Check if any entity is a prefix of the subject
                for e in entities:
                    if subject.startswith(e):
                        subject = e
                        break
        
        result["subject"] = subject
        result["targets"] = [target]
        result["direction"] = "vs"
        return result
    
    # If no comparison pattern matched but entities exist, use first entity as subject
    if not result["subject"]:
        if entities:
            result["subject"] = entities[0]
            # Add other entities as potential targets
            for e in entities[1:]:
                if e not in result["targets"]:
                    result["targets"].append(e)
    
    # Extract all entities as potential targets if targets not set
    if not result["targets"]:
        entities = _extract_entities(text)
        for e in entities:
            if e != result["subject"] and e not in result["targets"]:
                result["targets"].append(e)
    
    return result


def _extract_clause_around_citation(report: str, citation_id: str) -> dict:
    """Split the sentence containing ``citation_id`` into clauses and attribute
    the citation to the clause it directly modifies.

    Returns a dict with:
      - ``clause``: the text of the clause the citation belongs to (citation
        ID removed), or ``None`` if it cannot be attributed reliably.
      - ``num_clauses_with_citation``: how many clauses contain the citation.
      - ``ambiguous``: True when the citation shares a sentence with other
        citations but its clause cannot be isolated reliably.

    A citation is clause-scoped when:
      * the sentence contains only this citation (single-citation sentence), or
      * the citation appears within the same clause as the clause boundary that
        separates it from other citations (e.g. a comma/semicolon/while/and/but
        conjunction that precedes the other citations), so that everything from
        the previous boundary up to this citation is its clause.
    """
    if not report or not citation_id:
        return {"clause": None, "num_clauses_with_citation": 0, "ambiguous": True}

    sentences = re.split(r"(?<=[.!?])\s+", report.strip())
    sentence = ""
    for candidate in sentences:
        if citation_id in candidate:
            sentence = candidate
            break
    if not sentence:
        return {"clause": None, "num_clauses_with_citation": 0, "ambiguous": True}

    # All citations in the sentence.
    all_citations_in_sentence = re.findall(
        r"\[(evidence_[A-Za-z0-9_-]+|claim_[A-Za-z0-9_-]+)\]", sentence
    )
    num_citations = len(all_citations_in_sentence)

    if num_citations == 1:
        # Single citation: the whole sentence is the claim, minus this citation.
        clause = re.sub(rf"\[{re.escape(citation_id)}\]", "", sentence).strip()
        return {
            "clause": clause,
            "num_clauses_with_citation": 1,
            "ambiguous": False,
        }

    # Multiple citations in one sentence. Split into clauses on strong boundaries
    # (semicolons, conjunctions, or commas) that separate independent claims.
    # Keep the boundaries so we can attribute the citation to its own clause.
    clause_pattern = re.compile(
        r"\s*(?:;|,\s*(?=(?:while|whereas|but|and|although|though)\b)"
        r"|\s+(?:while|whereas|but|and|although|though)\s+)",
        re.IGNORECASE,
    )
    # Split preserving separators so we can locate the citation's segment.
    segments = []
    last = 0
    for m in clause_pattern.finditer(sentence):
        segments.append(sentence[last:m.start()])
        segments.append(m.group(0))
        last = m.end()
    segments.append(sentence[last:])

    # Find the segment(s) that contain the citation.
    containing = [s for s in segments if citation_id in s]
    if not containing:
        return {"clause": None, "num_clauses_with_citation": 0, "ambiguous": True}

    # If the citation sits in a segment by itself (after stripping other
    # citations that live in other segments), attribute that clause.
    # Rebuild: a clause is the text from the previous boundary to the next
    # boundary, with other citations' own clauses removed only if they are in
    # different segments. Here we simply take the segment containing the cite.
    raw_clause = containing[0]
    clause = re.sub(rf"\[{re.escape(citation_id)}\]", "", raw_clause).strip()

    # Ambiguity signal: if the sentence has other citations in *different*
    # segments, the citation's clause is isolated -> not ambiguous. If all
    # citations collapsed into a single segment (no boundary found), we cannot
    # attribute reliably.
    other_segments = [s for s in segments if citation_id not in s and s.strip()]
    if len(segments) == 1 or not any(citation_id not in s for s in segments):
        # No clause boundary separated the citations -> cannot attribute.
        return {"clause": None, "num_clauses_with_citation": num_citations, "ambiguous": True}

    return {
        "clause": clause,
        "num_clauses_with_citation": 1,
        "ambiguous": False,
        "other_citations_in_sentence": [
            c for c in all_citations_in_sentence if c != citation_id
        ],
    }


def _is_product_variant(a: str, b: str) -> bool:
    """Return True if two product/target names refer to the same product family.

    Deliberately narrow: only treats one name as a variant of the other when
    one is a strict superset of the other by a trailing qualifier/descriptor
    (e.g. "Blackwell" vs "Blackwell Ultra", "Blackwell Ultra" vs "Blackwell")
    or when they share a distinctive leading token and the shorter is a proper
    prefix that is NOT a stopword/generic term.

    This is NOT broad substring matching: "Blackwell" must be a whole leading
    token segment of the longer name, and the longer name must add at least one
    meaningful token. Unrelated products (e.g. "Vera Rubin" vs "Blackwell") do
    not match.
    """
    if not a or not b:
        return False
    a_l = a.lower().strip()
    b_l = b.lower().strip()
    if a_l == b_l:
        return True

    def _tokens(name: str) -> list[str]:
        return [t for t in re.split(r"[\s\-_/]+", name.lower()) if t]

    ta, tb = _tokens(a), _tokens(b)
    if not ta or not tb:
        return False

    # One must be a token-prefix of the other (whole tokens, not arbitrary substring).
    shorter, longer = (ta, tb) if len(ta) <= len(tb) else (tb, ta)
    if len(shorter) == 0 or len(longer) == len(shorter):
        return False
    if longer[: len(shorter)] != shorter:
        return False

    # The longer must add at least one meaningful token beyond the shorter.
    extra = longer[len(shorter) :]
    # Tokens that merely restate the product class (gpu, chip, platform, ...)
    # do not by themselves make a distinct variant, but discriminative SKU
    # tokens (ultra, ti, lx, sp, pro, max, mini, nano, plus, etc.) DO count.
    class_only = {
        "gpu", "chip", "platform", "rack", "system", "series", "accelerator",
        "processor", "core", "module", "card", "node", "server",
    }
    if all(t in class_only for t in extra):
        return False
    return True


def _targets_overlap(claim_targets: list, ev_targets: list) -> bool:
    """Return True if any claim target matches an evidence target exactly or as
    a recognized product variant. Narrow: no arbitrary substring."""
    for ct in claim_targets:
        for et in ev_targets:
            if ct == et:
                return True
            if _is_product_variant(ct, et):
                return True
    return False


def _find_claim_sentence(report: str, citation_id: str) -> str:
    """Find the sentence in the report that contains the given citation."""
    if not report or not citation_id:
        return ""
    
    sentences = re.split(r"(?<=[.!?])\s+", report.strip())
    for sentence in sentences:
        if citation_id in sentence:
            # Remove the citation ID from the sentence for analysis
            # This prevents the citation ID from being included in extracted targets/subjects
            clean_sentence = re.sub(rf'\[{re.escape(citation_id)}\]', '', sentence).strip()
            return clean_sentence
    return ""


def _get_evidence_claims(evidence: dict) -> list[dict]:
    """Extract all claims from an evidence record."""
    claims = []
    expanded = evidence.get("expanded_context") or {}
    
    # Claims from expanded_context.claims
    for claim in expanded.get("claims", []):
        if isinstance(claim, dict):
            claims.append({
                "claim_id": claim.get("claim_id"),
                "subject": claim.get("subject") or claim.get("subject_text"),
                "predicate": claim.get("predicate"),
                "object": claim.get("object") or claim.get("object_text"),
                "description": claim.get("description"),
                "evidence_text": claim.get("evidence_text"),
            })
    
    # Also include evidence-level text as a claim-like structure
    evidence_text = evidence.get("text") or evidence.get("evidence_text") or expanded.get("evidence_text") or ""
    if evidence_text:
        claims.append({
            "claim_id": None,
            "subject": None,
            "predicate": None,
            "object": None,
            "description": evidence_text,
            "evidence_text": evidence_text,
        })
    
    return claims


def deterministic_claim_evidence_check(
    report: str,
    evidence_records: list[dict],
    claim_records: dict[str, Any],
) -> list[dict]:
    """
    Run deterministic checks between report claims and their cited evidence.
    
    Returns a list of structured findings for each citation checked.
    """
    findings = []
    
    # Build evidence lookup
    evidence_lookup = {e.get("evidence_id"): e for e in evidence_records if e.get("evidence_id")}
    
    # Find all citations in the report
    cited_evidence = set(re.findall(r"\[(evidence_[A-Za-z0-9_-]+)\]", report))
    cited_claims = set(re.findall(r"\[(claim_[A-Za-z0-9_-]+)\]", report))
    
    all_citations = cited_evidence | cited_claims
    # Sort citations by their first appearance in the report (not alphabetically)
    # to preserve report order for deterministic output
    citation_positions = {}
    for m in re.finditer(r"\[(evidence_[A-Za-z0-9_-]+|claim_[A-Za-z0-9_-]+)\]", report):
        citation_positions[m.group(1)] = m.start()
    all_citations = sorted(all_citations, key=lambda x: citation_positions.get(x, float('inf')))
    
    for citation_id in all_citations:
        # Clause-scoped claim for this citation. When the sentence contains
        # other citations in separate clauses, evaluate only this citation's
        # clause; when attribution is not possible, mark the finding ambiguous
        # instead of generating misleading cross-clause HIGH findings.
        clause_info = _extract_clause_around_citation(report, citation_id)
        claim_sentence = clause_info.get("clause") or ""
        is_ambiguous = bool(clause_info.get("ambiguous"))
        if not claim_sentence:
            # Cannot scope to this citation's clause; skip analysis rather than
            # evaluating against unrelated text (caller surfaces via ambiguity).
            # Still emit an ambiguous finding so the citation is accounted for.
            findings.append({
                "citation_id": citation_id,
                "claim_sentence": "",
                "evidence_id": citation_id,
                "mismatches": [],
                "ambiguous": True,
                "status": "ambiguous",
                "evidence_summary": {},
                "claim_summary": {},
                "severity": "low",
            })
            continue
        
        # Get the evidence record
        evidence = evidence_lookup.get(citation_id)
        if not evidence:
            # Check if it's a claim citation
            claim = claim_records.get(citation_id)
            if claim:
                # Claim citations don't have direct evidence text - skip for now
                continue
            continue
        
        # Get all claims from this evidence
        evidence_claims = _get_evidence_claims(evidence)
        
        # Extract information from claim sentence
        claim_entities = _extract_entities(claim_sentence)
        claim_numerical = _extract_numerical_claims(claim_sentence)
        claim_comparison = _extract_comparison_info(claim_sentence)
        # Collect ALL metrics mentioned in the claim (not just the first match).
        _metric_words = re.findall(
            r'(token cost|inference performance|training performance|revenue|market share|market cap|market capitalization|valuation|throughput|latency|cost per token|inference throughput|inference speed|generation throughput|tokens per second|tokens/sec|tps|response time|time to first token|ttft|performance)',
            claim_sentence, re.IGNORECASE,
        )
        claim_metrics = {_normalize_metric(mw) for mw in _metric_words if _normalize_metric(mw)}
        claim_metric = sorted(claim_metrics)[0] if claim_metrics else ""
        
        # Extract information from evidence claims
        evidence_entities = set()
        evidence_numerical = []
        evidence_metrics = set()
        evidence_comparisons = []
        
        for ec in evidence_claims:
            ec_text = ec.get("description") or ec.get("evidence_text") or ""
            evidence_entities.update(_extract_entities(ec_text))
            evidence_numerical.extend(_extract_numerical_claims(ec_text))
            evidence_metrics.add(_normalize_metric(" ".join(re.findall(r'(token cost|inference performance|training performance|revenue|market share|throughput|latency|cost per token|inference throughput|inference speed|generation throughput|tokens per second|tokens/sec|tps|latency|response time|time to first token|ttft|performance)', ec_text, re.IGNORECASE))))
            # Use structured claim comparison when available
            if ec.get("subject") or ec.get("predicate") or ec.get("object"):
                evidence_comparisons.append(_extract_comparison_info_from_claim(ec))
            else:
                evidence_comparisons.append(_extract_comparison_info(ec_text))
        
        # Also check evidence text directly
        evidence_text = evidence.get("text") or evidence.get("evidence_text") or ""
        if evidence_text:
            evidence_entities.update(_extract_entities(evidence_text))
            evidence_numerical.extend(_extract_numerical_claims(evidence_text))
            evidence_metrics.add(_normalize_metric(" ".join(re.findall(r'(token cost|inference performance|training performance|revenue|market share|throughput|latency|cost per token|inference throughput|inference speed|generation throughput|tokens per second|tokens/sec|tps|latency|response time|time to first token|ttft|performance)', evidence_text, re.IGNORECASE))))
        
        # Deduplicate evidence_numerical by (value, unit) - keep one with qualifier
        seen_ev_num = {}
        for en in evidence_numerical:
            key = (en["value"], en["unit"])
            if key not in seen_ev_num:
                seen_ev_num[key] = en
            else:
                if en.get("qualifier") and not seen_ev_num[key].get("qualifier"):
                    seen_ev_num[key] = en
        evidence_numerical = list(seen_ev_num.values())

        # Extract dates / periods from claim sentence and evidence text.
        claim_dates = _extract_dates_periods(claim_sentence)
        evidence_dates = _extract_dates_periods(evidence_text)
        # Also extract dates from evidence claim descriptions.
        for ec in evidence_claims:
            ec_desc = ec.get("description") or ec.get("evidence_text") or ""
            evidence_dates.extend(_extract_dates_periods(ec_desc))
        # Deduplicate dates by (kind, value).
        seen_dates = {}
        for d in evidence_dates:
            key = (d["kind"], d["value"])
            if key not in seen_dates:
                seen_dates[key] = d
        evidence_dates = list(seen_dates.values())

        # Extract currency amounts from claim and evidence.
        claim_amounts = _currency_claims(claim_numerical)
        evidence_amounts = _currency_claims(evidence_numerical)

        # Build finding
        finding = {
            "citation_id": citation_id,
            "claim_sentence": claim_sentence,
            "evidence_id": citation_id,
            "mismatches": [],
            "evidence_summary": {
                "entities": list(evidence_entities),
                "numerical_claims": evidence_numerical[:5],  # limit
                "metrics": list(evidence_metrics),
                "comparisons": evidence_comparisons[:3],
                "dates": evidence_dates[:5],
                "amounts": evidence_amounts[:5],
            },
            "claim_summary": {
                "entities": claim_entities,
                "numerical_claims": claim_numerical,
                "metric": claim_metric,
                "comparison": claim_comparison,
                "dates": claim_dates,
                "amounts": claim_amounts,
            },
            "severity": "low",
        }
        
        # CHECK 1: Entity/Product Identity Mismatch
        # Get the main subject from claim (first entity or comparison subject)
        claim_subject = claim_comparison.get("subject") or (claim_entities[0] if claim_entities else None)
        evidence_subjects = list(evidence_entities)
        
        # Get the main subjects from evidence comparisons (structured claims)
        evidence_main_subjects = []
        for ec in evidence_comparisons:
            if isinstance(ec, dict) and ec.get("subject"):
                evidence_main_subjects.append(ec["subject"])
        
        # Check if claim subject appears as the MAIN subject in evidence
        # (not just as a target or mentioned entity). Guard against a None
        # claim subject (claims with no comparison subject and no entities)
        # because ``None in <string>`` raises TypeError.
        claim_is_main_subject = bool(claim_subject) and any(
            claim_subject == es or claim_subject in es or es in claim_subject
            for es in evidence_main_subjects
        )
        
        # Also check if claim subject is exactly an evidence entity
        claim_is_evidence_entity = bool(claim_subject) and any(
            claim_subject == es or claim_subject in es or es in claim_subject
            for es in evidence_subjects
        )
        
        # Entity mismatch if claim subject is NOT the main subject of the evidence
        # (even if it's mentioned as a target in the evidence text)
        if claim_subject and not claim_is_main_subject:
            # Check if it's just a product variant (substring match) with the MAIN subjects
            is_variant = any(claim_subject in es or es in claim_subject for es in evidence_main_subjects)
            
            if not is_variant:
                finding["mismatches"].append({
                    "category": "entity_mismatch",
                    "claim_side": claim_subject,
                    "evidence_side": evidence_subjects[:3],
                    "explanation": f"Claim subject '{claim_subject}' not found as main subject in evidence. Evidence focuses on: {', '.join(evidence_subjects[:3])}",
                    "severity": "high",
                })

        # CHECK 1B: Relationship Type Mismatch
        # If entities match but the relationship type differs (e.g. claim says
        # "partners" while evidence says "supply agreement"), the evidence does
        # not substantively support the claim's relationship assertion.
        claim_rels = _extract_relationship_types(claim_sentence)
        evidence_rels: set[str] = set()
        for ec in evidence_claims:
            ec_text = ec.get("description") or ec.get("predicate") or ec.get("object") or ""
            evidence_rels.update(_extract_relationship_types(ec_text))
        if evidence_text:
            evidence_rels.update(_extract_relationship_types(evidence_text))
        if claim_rels and evidence_rels and not _relationships_compatible(claim_rels, evidence_rels):
            finding["mismatches"].append({
                "category": "relationship_mismatch",
                "claim_side": ", ".join(sorted(claim_rels)),
                "evidence_side": ", ".join(sorted(evidence_rels)),
                "explanation": f"Claim asserts relationship type(s) {', '.join(sorted(claim_rels))} but evidence describes {', '.join(sorted(evidence_rels))}; these are different commercial relationships.",
                "severity": "high",
            })

        # CHECK 1C: Benchmark Mismatch
        # Evidence from a different benchmark does not support a claim about
        # a specific benchmark result.
        claim_bms = _extract_benchmarks(claim_sentence)
        evidence_bms: set[str] = set()
        for ec in evidence_claims:
            ec_text = ec.get("description") or ec.get("evidence_text") or ""
            evidence_bms.update(_extract_benchmarks(ec_text))
        if evidence_text:
            evidence_bms.update(_extract_benchmarks(evidence_text))
        if claim_bms and evidence_bms and not _benchmarks_compatible(claim_bms, evidence_bms):
            finding["mismatches"].append({
                "category": "benchmark_mismatch",
                "claim_side": ", ".join(sorted(claim_bms)),
                "evidence_side": ", ".join(sorted(evidence_bms)),
                "explanation": f"Claim references benchmark(s) {', '.join(sorted(claim_bms))} but evidence references benchmark(s) {', '.join(sorted(evidence_bms))}; evidence from a different benchmark does not support the claim.",
                "severity": "high",
            })

        # CHECK 2: Metric Mismatch
        # Check every metric mentioned in the claim against evidence metrics.
        claim_metric_list = sorted(claim_metrics)
        unmatched_metrics = [m for m in claim_metric_list if m not in evidence_metrics]
        if unmatched_metrics:
            finding["mismatches"].append({
                "category": "metric_mismatch",
                "claim_side": ", ".join(unmatched_metrics),
                "evidence_side": list(evidence_metrics),
                "explanation": f"Claim metric(s) {', '.join(unmatched_metrics)} not found in evidence metrics: {', '.join(evidence_metrics)}",
                "severity": "high",
            })
        
        # CHECK 3: Numerical Mismatch
        # Numerical comparison is meaningful only when the claim metric and the
        # evidence metric are compatible (same normalized metric). We no longer
        # skip numerical analysis solely because a metric mismatch was reported
        # elsewhere; instead we check compatibility explicitly. When the claim
        # metric is absent from evidence but evidence carries a single metric,
        # we cannot compare numbers -> report ambiguity, not a contradiction.
        # Cross-metric comparisons are never asserted.
        evidence_metric_list = list(evidence_metrics)
        numerical_checked = False
        for cn in claim_numerical:
            if cn["type"] != "multiplier":
                continue
            # Only compare against evidence multipliers that share the unit.
            comparable_evidence = [
                en for en in evidence_numerical
                if en["type"] == "multiplier" and en["unit"] == cn["unit"]
            ]
            if not comparable_evidence:
                continue
            numerical_checked = True
            for en in comparable_evidence:
                # Determine whether the claim metric and this evidence number are
                # comparable. They are comparable when the claim metric is present
                # in evidence metrics OR the evidence metric list is a single
                # metric that matches the claim's context; otherwise ambiguous.
                if claim_metric and claim_metric not in evidence_metric_list:
                    # Metric mismatch but a numeric claim exists: cannot assert a
                    # numerical contradiction across incompatible metrics.
                    finding["mismatches"].append({
                        "category": "numerical_ambiguity",
                        "claim_side": cn["text"],
                        "evidence_side": en["text"],
                        "explanation": (
                            f"Claim '{cn['text']}' (metric '{claim_metric}') cannot be "
                            f"numerically compared to evidence '{en['text']}' because the "
                            f"claim metric is not present in evidence metrics "
                            f"{evidence_metric_list}. Reported as ambiguous, not a contradiction."
                        ),
                        "severity": "low",
                        "ambiguous": True,
                    })
                    continue
                # Metrics compatible (claim_metric in evidence metrics).
                if cn["value"] > en["value"] * 3:
                    # Very large gap: clearly unsupported regardless of qualifier.
                    finding["mismatches"].append({
                        "category": "numerical_mismatch",
                        "claim_side": cn["text"],
                        "evidence_side": en["text"],
                        "explanation": f"Claim value {cn['value']}{cn['unit']} significantly exceeds evidence value {en['value']}{cn['unit']}",
                        "severity": "high",
                    })
                elif cn["value"] > en["value"] * 1.5:
                    claim_qualifier = cn.get("qualifier", "").lower()
                    evidence_qualifier = en.get("qualifier", "").lower()
                    # If evidence says "up to 10x" and claim says "30x" -> mismatch
                    if "up to" in evidence_qualifier and "up to" not in claim_qualifier:
                        finding["mismatches"].append({
                            "category": "numerical_mismatch",
                            "claim_side": cn["text"],
                            "evidence_side": en["text"],
                            "explanation": f"Claim '{cn['text']}' exceeds evidence '{en['text']}' without matching qualifier. Evidence qualifier: '{evidence_qualifier}', Claim qualifier: '{claim_qualifier}'",
                            "severity": "medium",
                        })
        # If we could not verify any numerical claim against compatible evidence
        # but the claim carries numbers and evidence carries numbers, flag
        # ambiguity so the consumer knows numerical support was not established.
        if not numerical_checked and claim_numerical and evidence_numerical:
            finding["mismatches"].append({
                "category": "numerical_ambiguity",
                "claim_side": "numerals present",
                "evidence_side": "numerals present",
                "explanation": (
                    "Claim and evidence both contain numerals but no compatible "
                    "metric/unit pairing could be established; numerical support "
                    "is ambiguous rather than contradicted."
                ),
                "severity": "low",
                "ambiguous": True,
            })
        
        # CHECK 4: Comparison Direction and Target
        claim_comp = claim_comparison
        for ev_comp in evidence_comparisons:
            if claim_comp.get("subject") and ev_comp.get("subject"):
                # Check for target mismatch (regardless of whether subjects match)
                if claim_comp.get("targets") and ev_comp.get("targets"):
                    # Product-variant-aware: treat Blackwell/Blackwell Ultra as the
                    # same target. No broad substring matching.
                    if not _targets_overlap(claim_comp["targets"], ev_comp["targets"]):
                        # Store raw targets for deduplication
                        claim_targets_raw = list(claim_comp["targets"])
                        ev_targets_raw = list(ev_comp["targets"])
                        finding["mismatches"].append({
                            "category": "comparison_target_mismatch",
                            "claim_side": f"vs {claim_comp['targets']}",
                            "evidence_side": f"vs {ev_comp['targets']}",
                            "claim_targets": claim_targets_raw,
                            "evidence_targets": ev_targets_raw,
                            "explanation": f"Claim compares to '{claim_comp['targets']}' but evidence compares to '{ev_comp['targets']}'",
                            "severity": "high",
                        })
                # Check for direction reversal when subjects differ
                # Check for direction reversal when subjects differ OR directions differ
                # Even if subjects match, a direction reversal is a problem
                if claim_comp.get("direction") == "better" and ev_comp.get("direction") == "lower":
                    finding["mismatches"].append({
                        "category": "direction_reversal",
                        "claim_side": f"{claim_comp['subject']} {claim_comp['direction']} {claim_comp['targets']}",
                        "evidence_side": f"{ev_comp['subject']} {ev_comp['direction']} {ev_comp['targets']}",
                        "explanation": f"Claim states '{claim_comp['subject']}' is better than '{claim_comp['targets']}', but evidence states '{ev_comp['subject']}' is lower than '{ev_comp['targets']}'",
                        "severity": "high",
                    })
        
        # CHECK 5: Qualifier Strengthening
        # Check if claim removes qualifiers present in evidence
        claim_qualifiers = set()
        for cn in claim_numerical:
            if cn.get("qualifier"):
                claim_qualifiers.add(cn["qualifier"])
        
        evidence_qualifiers = set()
        for en in evidence_numerical:
            if en.get("qualifier"):
                evidence_qualifiers.add(en["qualifier"])
        
        # Check for "up to" in evidence but not in claim
        if "up to" in evidence_qualifiers and "up to" not in claim_qualifiers:
            # Check if numerical values are comparable
            claim_multipliers = [cn for cn in claim_numerical if cn["type"] == "multiplier"]
            evidence_multipliers = [en for en in evidence_numerical if en["type"] == "multiplier"]
            if claim_multipliers and evidence_multipliers:
                finding["mismatches"].append({
                    "category": "qualifier_strengthening",
                    "claim_side": "unqualified claim",
                    "evidence_side": "up to",
                    "explanation": f"Evidence uses qualifier 'up to' but claim presents value without qualifier",
                    "severity": "medium",
                })
        
        # Also check for "projected"/"estimated" becoming confirmed
        projected_terms = ["projected", "estimated", "forecast", "target", "expected"]
        for term in projected_terms:
            if term in evidence_qualifiers and term not in claim_qualifiers:
                finding["mismatches"].append({
                    "category": "qualifier_strengthening",
                    "claim_side": "confirmed claim",
                    "evidence_side": term,
                    "explanation": f"Evidence uses qualifier '{term}' but claim presents as confirmed fact",
                    "severity": "medium",
                })

        # CHECK 6: Date / Period Mismatch
        # Evidence from a different reporting period does not support a claim
        # about a specific date.  When both sides have dates but none match,
        # flag a date_period_mismatch.
        claim_date_values = {d["value"] for d in claim_dates}
        evidence_date_values = {d["value"] for d in evidence_dates}
        if claim_date_values and evidence_date_values and not _dates_overlap(claim_dates, evidence_dates):
            claim_dates_str = ", ".join(d["raw"] for d in claim_dates)
            evidence_dates_str = ", ".join(d["raw"] for d in evidence_dates)
            finding["mismatches"].append({
                "category": "date_period_mismatch",
                "claim_side": claim_dates_str,
                "evidence_side": evidence_dates_str,
                "explanation": f"Claim references period(s) {claim_dates_str} but evidence references period(s) {evidence_dates_str}; evidence from a different period does not support the claim's date.",
                "severity": "high",
            })

        # CHECK 7: Currency Amount Mismatch
        # Evidence about a different currency amount does not support a claim
        # about a specific figure.  When both sides have amounts but none are
        # compatible, flag an amount_mismatch.
        if claim_amounts and evidence_amounts and not _amounts_compatible(claim_amounts, evidence_amounts):
            claim_amounts_str = ", ".join(f"{a['value']}{a['unit']}" for a in claim_amounts)
            evidence_amounts_str = ", ".join(f"{a['value']}{a['unit']}" for a in evidence_amounts)
            finding["mismatches"].append({
                "category": "amount_mismatch",
                "claim_side": claim_amounts_str,
                "evidence_side": evidence_amounts_str,
                "explanation": f"Claim references amount(s) {claim_amounts_str} but evidence references amount(s) {evidence_amounts_str}; evidence about a different amount does not support the claim's figure.",
                "severity": "high",
            })

        # Deduplicate mismatches by (category, claim_side, evidence_side)
        dedup = {}
        for m in finding["mismatches"]:
            claim_side = m.get("claim_side")
            evidence_side = m.get("evidence_side")
            # Use raw targets if available for deduplication
            claim_targets = m.get("claim_targets")
            evidence_targets = m.get("evidence_targets")
            if claim_targets is not None and evidence_targets is not None:
                # Use raw targets for deduplication (normalized case-insensitive)
                key = (m.get("category"), 
                       tuple(sorted(str(x).lower() for x in claim_targets)),
                       tuple(sorted(set(str(x).lower() for x in evidence_targets))))
            else:
                # Convert lists to tuples for hashability
                if isinstance(claim_side, list):
                    claim_side = tuple(claim_side)
                if isinstance(evidence_side, list):
                    evidence_side = tuple(evidence_side)
                # Normalize: if claim_side/evidence_side are lists, use sorted case-insensitive tuple with unique elements
                if isinstance(claim_side, tuple):
                    claim_side = tuple(sorted(set(str(x).lower() for x in claim_side)))
                if isinstance(evidence_side, tuple):
                    evidence_side = tuple(sorted(set(str(x).lower() for x in evidence_side)))
                key = (m.get("category"), claim_side, evidence_side)
            if key not in dedup:
                dedup[key] = m
        finding["mismatches"] = list(dedup.values())

        # Derive the finding-level severity as the MAX of its mismatches so
        # existing consumers that read finding["severity"] keep working, while
        # each mismatch carries its own independent severity. A weak/ambiguous
        # mismatch no longer inherits HIGH from another category.
        sev_rank = {"low": 0, "medium": 1, "high": 2}
        finding["severity"] = max(
            (m.get("severity", "low") for m in finding["mismatches"]),
            key=lambda s: sev_rank.get(s, 0),
            default="low",
        )

        # Support level classification:
        #   "direct"    - no mismatches; evidence substantively supports the whole claim.
        #   "partial"   - entities match but some aspect (date, amount, qualifier) differs;
        #                 evidence supports part of the claim, not the whole thing.
        #   "contextual" - same entities/topic but no substantive support for the
        #                 specific assertion (different amounts, dates, metrics).
        #   "unsupported" - entity mismatch or no supporting evidence at all.
        mismatch_categories = {m["category"] for m in finding["mismatches"]}
        has_entity_mismatch = "entity_mismatch" in mismatch_categories
        has_metric_mismatch = "metric_mismatch" in mismatch_categories
        has_date_mismatch = "date_period_mismatch" in mismatch_categories
        has_amount_mismatch = "amount_mismatch" in mismatch_categories
        has_relationship_mismatch = "relationship_mismatch" in mismatch_categories
        has_benchmark_mismatch = "benchmark_mismatch" in mismatch_categories
        has_comparison_issue = {
            "comparison_target_mismatch", "direction_reversal"
        } & mismatch_categories
        has_qualifier_issue = "qualifier_strengthening" in mismatch_categories
        has_numerical_issue = {
            "numerical_mismatch", "numerical_ambiguity"
        } & mismatch_categories

        if has_entity_mismatch or not finding["mismatches"] and claim_subject and not claim_is_main_subject:
            support_level = "unsupported"
        elif not finding["mismatches"]:
            support_level = "direct"
        elif has_date_mismatch or has_amount_mismatch or has_comparison_issue or has_metric_mismatch or has_relationship_mismatch or has_benchmark_mismatch:
            # Core substantive aspects differ: evidence is contextual at best.
            support_level = "contextual"
        elif has_qualifier_issue or has_numerical_issue:
            # Numerical/qualifier differences suggest partial support.
            support_level = "partial"
        else:
            support_level = "partial"

        finding["support_level"] = support_level

        # Ambiguity: flagged when clause attribution failed or any mismatch is
        # explicitly ambiguous (numerical cross-metric etc.).
        finding["ambiguous"] = bool(
            is_ambiguous
            or any(m.get("ambiguous") for m in finding["mismatches"])
        )
        if finding["ambiguous"]:
            finding["status"] = "ambiguous"
        elif finding["mismatches"]:
            finding["status"] = "mismatch"
        else:
            finding["status"] = "clean"

        findings.append(finding)
    
    return findings