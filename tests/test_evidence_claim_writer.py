from unittest.mock import MagicMock, patch

from ingestion.persistence.evidence_claim.evidence_claim_writer import (
    save_evidence_claim_link,
    save_evidence_claim_links
)


def test_save_evidence_claim_link():
    tx = MagicMock()

    record = MagicMock()
    record.data.return_value = {
        "evidence_id": "evidence_1",
        "claim_id": "claim_1"
    }

    tx.run.return_value.single.return_value = record

    result = save_evidence_claim_link(tx, "evidence_1", "claim_1")

    assert result["evidence_id"] == "evidence_1"
    assert result["claim_id"] == "claim_1"
    tx.run.assert_called_once()

    print("Single evidence-claim link test passed!")


def test_save_evidence_claim_links():
    tx = MagicMock()

    claims = [
        {"subject": "NVIDIA", "predicate": "REPORTED_REVENUE",
         "object": "Revenue", "description": "Revenue increased.",
         "evidence_text": "NVIDIA reported revenue increased."},

        {"subject": "NVIDIA", "predicate": "LAUNCHED",
         "object": "GPU", "description": "NVIDIA launched a GPU.",
         "evidence_text": "NVIDIA launched a GPU."}
    ]

    metadata = {
        "document_id": "doc1",
        "chunk_id": "chunk1",
        "page_number": 1
    }

    entities = [
        {"name": "NVIDIA", "type": "Company", "description": "Technology company"},
        {"name": "Revenue", "type": "Product", "description": "Revenue"},
        {"name": "GPU", "type": "Product", "description": "Graphics processor"}
    ]

    expected = [
        {"evidence_id": "evidence_1", "claim_id": "claim_1"},
        {"evidence_id": "evidence_2", "claim_id": "claim_2"}
    ]

    with patch(
        "ingestion.persistence.evidence_claim.evidence_claim_writer.save_evidence_claim_link",
        side_effect=expected
    ) as mock_link:

        result = save_evidence_claim_links(tx, claims, metadata, entities)

    assert result == expected
    assert mock_link.call_count == 2

    print("Batch evidence-claim link test passed!")


if __name__ == "__main__":
    test_save_evidence_claim_link()
    test_save_evidence_claim_links()