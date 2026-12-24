import re
from typing import Any


def generate_citations(answer: str, context: dict) -> list:
    # Find all citation patterns: [evidence_XXX], [E1], [claim_XXX], and URLs
    # Support both old format [E1] and new format [evidence_001]
    evidence_ids = re.findall(r"\[(evidence_[^\]]+)\]", answer)
    # Also match simple evidence IDs like [E1], [E2], etc.
    simple_evidence_ids = re.findall(r"\[(E\d+)\]", answer)
    evidence_ids.extend(simple_evidence_ids)
    claim_ids = re.findall(r"\[(claim_[^\]]+)\]", answer)
    # URL regex that captures full URLs but excludes trailing punctuation
    urls = re.findall(r"(https?://[^\s\])>]+)", answer)
    # Strip trailing punctuation from URLs
    urls = [url.rstrip('.,;:)">') for url in urls]

    final = []
    seen = set()

    # Process evidence citations
    for evidence_id in evidence_ids:
        if evidence_id in seen:
            continue
        seen.add(evidence_id)
        for e in context.get("evidences", []):
            if evidence_id == e.get("evidence_id"):
                expanded_context = e.get("expanded_context", {})
                for s in expanded_context.get("sources", []):
                    ret = {
                        # Backward compatible keys
                        "evidence_id": evidence_id,
                        "source_title": s.get("source_title"),
                        "source_url": s.get("source_url"),
                        # New keys for enhanced functionality
                        "citation_type": "evidence",
                        "citation_id": evidence_id,
                    }
                    final.append(ret)
                break

    # Process claim citations
    for claim_id in claim_ids:
        if claim_id in seen:
            continue
        seen.add(claim_id)
        claims = context.get("claims", {})
        claim = claims.get(claim_id)
        if claim:
            ret = {
                "citation_type": "claim",
                "citation_id": claim_id,
                "source_title": claim.get("source_title"),
                "source_url": claim.get("source_url"),
            }
            final.append(ret)
        else:
            # Check in evidence expanded_context claims
            for e in context.get("evidences", []):
                expanded_context = e.get("expanded_context", {})
                for claim in expanded_context.get("claims", []):
                    if isinstance(claim, dict) and claim.get("claim_id") == claim_id:
                        ret = {
                            "citation_type": "claim",
                            "citation_id": claim_id,
                            "source_title": claim.get("source_title"),
                            "source_url": claim.get("source_url"),
                        }
                        final.append(ret)
                        break

    # Process URL citations (web sources)
    for url in urls:
        if url in seen:
            continue
        seen.add(url)
        # Try to find the source in context
        source_found = False
        for e in context.get("evidences", []):
            expanded_context = e.get("expanded_context", {})
            for s in expanded_context.get("sources", []):
                if s.get("source_url") == url:
                    ret = {
                        "citation_type": "web",
                        "citation_id": url,
                        "source_title": s.get("source_title"),
                        "source_url": url,
                    }
                    final.append(ret)
                    source_found = True
                    break
            if source_found:
                break

        # Also check web results if present in context
        if not source_found:
            for result in context.get("web_results", []):
                if result.get("url") == url:
                    ret = {
                        "citation_type": "web",
                        "citation_id": url,
                        "source_title": result.get("title"),
                        "source_url": url,
                    }
                    final.append(ret)
                    source_found = True
                    break

        # If still not found, include the URL anyway
        if not source_found:
            ret = {
                "citation_type": "web",
                "citation_id": url,
                "source_title": None,
                "source_url": url,
            }
            final.append(ret)

    return final