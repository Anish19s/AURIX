import re
from typing import Any


def validate_answer(answer: str, context: dict) -> dict:
    # Support both old format [E1] and new format [evidence_001]
    evidence_ids = re.findall(r"\[(evidence_[^\]]+)\]", answer)
    simple_evidence_ids = re.findall(r"\[(E\d+)\]", answer)
    evidence_ids.extend(simple_evidence_ids)
    claim_ids = re.findall(r"\[(claim_[^\]]+)\]", answer)
    # URL regex that captures full URLs but excludes trailing punctuation
    urls = re.findall(r"(https?://[^\s\])>]+)", answer)
    # Strip trailing punctuation from URLs
    urls = [url.rstrip('.,;:)">') for url in urls]

    valid_evidence = []
    invalid_evidence = []
    valid_claims = []
    invalid_claims = []
    valid_urls = []
    invalid_urls = []

    # Validate evidence citations
    evidence_lookup = {e.get("evidence_id"): e for e in context.get("evidences", [])}
    for eid in evidence_ids:
        if eid in evidence_lookup:
            valid_evidence.append(eid)
        else:
            invalid_evidence.append(eid)

    # Validate claim citations
    claims = context.get("claims", {})
    claim_lookup = {}
    if isinstance(claims, dict):
        claim_lookup = claims
    else:
        # Also check expanded_context claims
        for e in context.get("evidences", []):
            expanded = e.get("expanded_context", {})
            for claim in expanded.get("claims", []):
                if isinstance(claim, dict) and claim.get("claim_id"):
                    claim_lookup[claim["claim_id"]] = claim

    for cid in claim_ids:
        if cid in claim_lookup:
            valid_claims.append(cid)
        else:
            invalid_claims.append(cid)

    # Validate URL citations
    valid_url_set = set()
    for e in context.get("evidences", []):
        expanded = e.get("expanded_context", {})
        for s in expanded.get("sources", []):
            if s.get("source_url"):
                valid_url_set.add(s["source_url"])
    for result in context.get("web_results", []):
        if result.get("url"):
            valid_url_set.add(result["url"])

    for url in urls:
        if url in valid_url_set:
            valid_urls.append(url)
        else:
            invalid_urls.append(url)

    all_valid = len(invalid_evidence) == 0 and len(invalid_claims) == 0 and len(invalid_urls) == 0

    return {
        "is_valid": all_valid,
        "invalid_citations": invalid_evidence + invalid_claims + invalid_urls,
        "invalid_evidence_ids": invalid_evidence,
        "invalid_claim_ids": invalid_claims,
        "invalid_urls": invalid_urls,
        "valid_evidence_ids": valid_evidence,
        "valid_claim_ids": valid_claims,
        "valid_urls": valid_urls,
        "answer": answer,
    }