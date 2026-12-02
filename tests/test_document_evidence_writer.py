from unittest.mock import MagicMock, patch

from ingestion.persistence.evidence.document_evidence import save_document_evidences
from ingestion.persistence.evidence.document_evidence import save_document_evidence_tx


def test_save_document_evidence_tx():
    tx = MagicMock()

    chunk_results = [
        {
            "claims": [{"evidence_text": "Quote 1"}],
            "metadata": {"chunk_id": "chunk1"}
        },
        {
            "claims": [{"evidence_text": "Quote 2"}],
            "metadata": {"chunk_id": "chunk2"}
        }
    ]

    expected_1 = [{"evidence_id": "evidence_1"}]
    expected_2 = [{"evidence_id": "evidence_2"}]

    with patch(
        "ingestion.persistence.evidence.document_evidence.save_evidences",
        side_effect=[expected_1, expected_2]
    ) as mock_save:

        result = save_document_evidence_tx(tx, chunk_results)

    assert result == expected_1 + expected_2
    assert mock_save.call_count == 2

    mock_save.assert_any_call(
        tx,
        chunk_results[0]["claims"],
        chunk_results[0]["metadata"]
    )

    mock_save.assert_any_call(
        tx,
        chunk_results[1]["claims"],
        chunk_results[1]["metadata"]
    )

    print("Document evidence transaction test passed!")


def test_save_document_evidences():
    driver = MagicMock()
    session = MagicMock()

    driver.session.return_value.__enter__.return_value = session

    expected = [
        {"evidence_id": "evidence_1"},
        {"evidence_id": "evidence_2"}
    ]

    session.execute_write.return_value = expected

    document = {
        "extraction": {
            "results": [
                {
                    "claims": [{"evidence_text": "Quote 1"}],
                    "metadata": {
                        "document_id": "doc1",
                        "chunk_id": "chunk1",
                        "page_number": 1
                    }
                },
                {
                    "claims": [{"evidence_text": "Quote 2"}],
                    "metadata": {
                        "document_id": "doc1",
                        "chunk_id": "chunk2",
                        "page_number": 2
                    }
                }
            ]
        }
    }

    result = save_document_evidences(driver, document)

    assert result == expected
    session.execute_write.assert_called_once()
    print("Document evidence writer test passed!")


if __name__ == "__main__":
    test_save_document_evidence_tx()
    test_save_document_evidences()

