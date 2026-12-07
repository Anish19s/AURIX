
from unittest.mock import MagicMock, patch

import ingestion.persistence.evidence_source.document_evidence_source as document_evidence_source

from ingestion.persistence.evidence_source.document_evidence_source import (
    save_document_evidence_source_tx,
    save_document_evidence_source_links
)


def test_save_document_evidence_source_tx():
    tx = MagicMock()

    chunk_results = [
        {
            "claims": [
                {"subject": "NVIDIA", "evidence_text": "Quote 1"},
                {"subject": "NVIDIA", "evidence_text": "Quote 2"}
            ],
            "metadata": {
                "document_id": "doc123",
                "chunk_id": "chunk1",
                "page_number": 1
            }
        },
        {
            "claims": [
                {"subject": "NVIDIA", "evidence_text": "Quote 3"}
            ],
            "metadata": {
                "document_id": "doc123",
                "chunk_id": "chunk2",
                "page_number": 2
            }
        }
    ]

    with patch.object(
        document_evidence_source,
        "save_evidence_source_link"
    ) as mock_link:

        mock_link.side_effect = [
            {"evidence_id": "ev1", "source_id": "doc123"},
            {"evidence_id": "ev2", "source_id": "doc123"},
            {"evidence_id": "ev3", "source_id": "doc123"}
        ]

        result = save_document_evidence_source_tx(
            tx, chunk_results, "doc123"
        )

        assert len(result) == 3
        assert mock_link.call_count == 3

    print("Document evidence-source transaction test passed!")


def test_save_document_evidence_source_links():
    driver = MagicMock()
    session = driver.session.return_value.__enter__.return_value

    extracted_document = {
        "document_id": "doc123",
        "extraction": {
            "results": []
        }
    }

    session.execute_write.return_value = []

    result = save_document_evidence_source_links(
        driver, extracted_document
    )

    assert result == []
    session.execute_write.assert_called_once()

    print("Document evidence-source writer test passed!")


def test_invalid_document():
    driver = MagicMock()

    try:
        save_document_evidence_source_links(driver, [])
        assert False, "Expected TypeError"
    except TypeError:
        pass

    print("Invalid document test passed!")


if __name__ == "__main__":
    test_save_document_evidence_source_tx()
    test_save_document_evidence_source_links()
    test_invalid_document()
