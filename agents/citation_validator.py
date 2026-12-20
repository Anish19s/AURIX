import re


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