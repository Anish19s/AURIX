
from unittest.mock import MagicMock, patch

from ingestion.persistence.document_persistence import persist_document


def test_persist_document():
    driver = MagicMock()
    extracted_document = {"document_id": "doc123"}

    with patch(
        "ingestion.persistence.document_persistence.save_document_source",
        return_value={"source_id": "doc123"}
    ) as source, patch(
        "ingestion.persistence.document_persistence.save_document_entities",
        return_value=[{"entity_id": "company123"}]
    ) as entities, patch(
        "ingestion.persistence.document_persistence.save_document_relationships",
        return_value=[{"relationship": "DEVELOPS"}]
    ) as relationships, patch(
        "ingestion.persistence.document_persistence.save_document_claims",
        return_value=[{"claim_id": "claim123"}]
    ) as claims, patch(
        "ingestion.persistence.document_persistence.save_document_evidences",
        return_value=[{"evidence_id": "evidence123"}]
    ) as evidences, patch(
        "ingestion.persistence.document_persistence.save_document_evidence_claim_links",
        return_value=[{"evidence_id": "evidence123", "claim_id": "claim123"}]
    ) as evidence_claims, patch(
        "ingestion.persistence.document_persistence.save_document_evidence_source_links",
        return_value=[{"evidence_id": "evidence123", "source_id": "doc123"}]
    ) as evidence_sources:

        result = persist_document(driver, extracted_document)

        assert result["sources"] == {"source_id": "doc123"}
        assert result["entities"] == [{"entity_id": "company123"}]
        assert result["relationships"] == [{"relationship": "DEVELOPS"}]
        assert result["claims"] == [{"claim_id": "claim123"}]
        assert result["evidences"] == [{"evidence_id": "evidence123"}]
        assert result["evidence_claims"] == [
            {"evidence_id": "evidence123", "claim_id": "claim123"}
        ]
        assert result["evidence_sources"] == [
            {"evidence_id": "evidence123", "source_id": "doc123"}
        ]

        expected_order = [
            source, entities, relationships, claims,
            evidences, evidence_claims, evidence_sources
        ]

        for writer in expected_order:
            writer.assert_called_once_with(driver, extracted_document)

        print("Document persistence orchestration test passed!")


if __name__ == "__main__":
    test_persist_document()
