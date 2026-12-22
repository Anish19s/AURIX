from backend.core.source_selection import (
    attach_displayed_references,
    select_displayed_references,
)


def _reference(index: int, domain: str, evidence_id: str, source_type: str = "Technical Report") -> dict:
    return {
        "index": index,
        "id": f"src-{index:02d}",
        "title": f"Source {index}",
        "publisher": domain,
        "author": domain,
        "source_type": source_type,
        "published_at": "2025-01-01",
        "url": f"https://{domain}.example.com/{index}",
        "excerpt": "",
        "domain": domain,
        "evidence_ids": [evidence_id],
    }


def _finding(indices: list[int], evidence_ids: list[str] | None = None) -> dict:
    return {
        "id": "F1",
        "title": "Finding",
        "detail": "Detail",
        "evidence_ids": evidence_ids or [],
        "citation_indices": indices,
    }


def test_selects_up_to_five_supported_references():
    references = [_reference(i, f"dom{i}", f"E{i}") for i in range(1, 11)]
    key_findings = [
        _finding([1, 2, 3, 4, 5, 6], ["E1", "E2", "E3"]),
        _finding([7], ["E7"]),
    ]

    displayed = select_displayed_references(references, key_findings)

    assert len(displayed) == 5
    assert {ref["index"] for ref in displayed} <= {1, 2, 3, 4, 5, 6, 7}
    assert all(ref["index"] <= 7 for ref in displayed)
    assert all(ref["index"] not in {8, 9, 10} for ref in displayed)


def test_returns_fewer_when_only_fewer_support_findings():
    references = [_reference(i, f"dom{i}", f"E{i}") for i in range(1, 11)]
    key_findings = [_finding([2, 4], ["E2", "E4"])]

    displayed = select_displayed_references(references, key_findings)

    assert len(displayed) == 2
    assert {ref["index"] for ref in displayed} == {2, 4}


def test_returns_empty_when_no_reference_supports_findings():
    references = [_reference(i, f"dom{i}", f"E{i}") for i in range(1, 11)]
    key_findings = [_finding([99], ["E99"])]

    assert select_displayed_references(references, key_findings) == []


def test_attach_does_not_modify_full_references():
    references = [_reference(i, f"dom{i}", f"E{i}") for i in range(1, 11)]
    key_findings = [_finding([1, 2, 3, 4, 5, 6], ["E1", "E2"])]
    response = {"references": references, "key_findings": key_findings}

    result = attach_displayed_references(response, key_findings, references)

    assert len(result["references"]) == 10
    assert 1 <= len(result["displayed_references"]) <= 5
    assert all(
        displayed["index"] in {1, 2, 3, 4, 5, 6}
        for displayed in result["displayed_references"]
    )


def test_excludes_dead_urls_from_displayed_references():
    references = [_reference(i, f"dom{i}", f"E{i}") for i in range(1, 6)]
    # Mark source 3's URL as dead.
    dead_urls = {references[2]["url"]}
    key_findings = [_finding([1, 2, 3, 4, 5], ["E1", "E2", "E3", "E4", "E5"])]

    displayed = select_displayed_references(
        references, key_findings, dead_urls=dead_urls
    )

    assert 3 not in {ref["index"] for ref in displayed}
    assert all(ref["index"] != 3 for ref in displayed)
    # The full reference list is unchanged; only the displayed set excludes it.
    assert len(references) == 5

