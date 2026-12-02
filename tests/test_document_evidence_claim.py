from unittest.mock import MagicMock, patch

from ingestion.persistence.evidence_claim.document_evidence_claim import (
    save_document_evidence_claim_tx,
    save_document_evidence_claim_links
)


def test_save_document_evidence_claim_tx():
    tx = MagicMock()

    chunk_results = [
        {
            "claims": [{"description": "Claim A"}, {"description": "Claim B"}],
            "metadata": {"chunk_id": "chunk1"}
        },
        {
            "claims": [{"description": "Claim C"}],
            "metadata": {"chunk_id": "chunk2"}
        }
    ]

    entities = [{"name": "NVIDIA", "type": "Company"}]

    expected_1 = [
        {"evidence_id": "e1", "claim_id": "c1"},
        {"evidence_id": "e2", "claim_id": "c2"}
    ]

    expected_2 = [
        {"evidence_id": "e3", "claim_id": "c3"}
    ]

    with patch(
        "ingestion.persistence.evidence_claim.document_evidence_claim.save_evidence_claim_links",
        side_effect=[expected_1, expected_2]
    ) as mock_links:

        result = save_document_evidence_claim_tx(
            tx, chunk_results, entities
        )

    assert result == expected_1 + expected_2
    assert mock_links.call_count == 2

    print("Document evidence-claim transaction test passed!")


def test_save_document_evidence_claim_links():
    driver = MagicMock()
    session = MagicMock()
    driver.session.return_value.__enter__.return_value = session

    expected = [
        {"evidence_id": "e1", "claim_id": "c1"}
    ]

    session.execute_write.return_value = expected

    extracted_document = {
        "extraction": {
            "results": [
                {
                    "claims": [{"description": "Claim A"}],
                    "entities": [{"name": "NVIDIA", "type": "Company"}],
                    "metadata": {"chunk_id": "chunk1"}
                },
                {
                    "claims": [{"description": "Claim B"}],
                    "entities": [{"name": "GPU", "type": "Product"}],
                    "metadata": {"chunk_id": "chunk2"}
                }
            ]
        }
    }

    result = save_document_evidence_claim_links(
        driver, extracted_document
    )

    assert result == expected
    session.execute_write.assert_called_once()

    args = session.execute_write.call_args.args

    assert args[0] == save_document_evidence_claim_tx
    assert args[1] == extracted_document["extraction"]["results"]
    assert args[2] == [
        {"name": "NVIDIA", "type": "Company"},
        {"name": "GPU", "type": "Product"}
    ]

    print("Document evidence-claim writer test passed!")


if __name__ == "__main__":
    test_save_document_evidence_claim_tx()
    test_save_document_evidence_claim_links()
