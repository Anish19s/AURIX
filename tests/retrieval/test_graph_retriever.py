from unittest.mock import Mock

from retrieval.graph_retriever import (
    retrieve_claims_for_entity,
    retrieve_claims_by_keyword,
    retrieve_claims_by_source,
)


def test_retrieve_claims_for_entity():
    tx = Mock()
    expected = [
        {
            "claim_id": "claim_123",
            "predicate": "PARTNERS_WITH",
            "subject": "NVIDIA",
            "object": "Microsoft",
        }
    ]
    tx.run.return_value.data.return_value = expected

    result = retrieve_claims_for_entity(tx, "NVIDIA")

    assert result == expected
    tx.run.assert_called_once()


def test_retrieve_claims_by_keyword():
    tx = Mock()
    expected = [
        {
            "claim_id": "claim_456",
            "description": "NVIDIA increased revenue.",
            "evidence_text": "Revenue increased significantly.",
        }
    ]
    tx.run.return_value.data.return_value = expected

    result = retrieve_claims_by_keyword(tx, "revenue")

    assert result == expected
    tx.run.assert_called_once()


def test_retrieve_claims_by_source():
    tx = Mock()
    expected = [
        {
            "source_title": "PowerPoint Presentation",
            "claim_id": "claim_789",
            "evidence_text": "Vera Rubin added nearly $20B.",
            "page_number": 3,
        }
    ]
    tx.run.return_value.data.return_value = expected

    result = retrieve_claims_by_source(tx, "PowerPoint")

    assert result == expected
    tx.run.assert_called_once()


def test_retrieve_claims_by_source_without_evidence():
    tx = Mock()
    expected = [
        {
            "source_title": "Unprocessed Document",
            "source_url": "https://example.com/document.pdf",
            "claim_id": None,
            "evidence_text": None,
            "evidence_id": None,
        }
    ]
    tx.run.return_value.data.return_value = expected

    result = retrieve_claims_by_source(tx, "Unprocessed")

    assert result == expected
    tx.run.assert_called_once()


def test_retrieval_returns_empty_list_when_no_results():
    tx = Mock()
    tx.run.return_value.data.return_value = []

    assert retrieve_claims_for_entity(tx, "Unknown") == []
    assert retrieve_claims_by_keyword(tx, "Unknown") == []
    assert retrieve_claims_by_source(tx, "Unknown") == []
    assert tx.run.call_count == 3
