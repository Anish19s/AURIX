from ingestion.persistence.claim.document_claim import save_document_claims
from ingestion.persistence.entity.document_entity import save_document_entities
from ingestion.persistence.relationship.document_relationship_writer import save_document_relationships
from ingestion.persistence.source.document_source import save_document_source
from ingestion.persistence.evidence.document_evidence import save_document_evidences
from ingestion.persistence.evidence_claim.document_evidence_claim import save_document_evidence_claim_links
from ingestion.persistence.evidence_source.document_evidence_source import save_document_evidence_source_links
import logging
import time

logger = logging.getLogger(__name__)

def persist_document(driver, extracted_document: dict) -> dict:
    started = time.monotonic()
    document_id = extracted_document.get("document_id")
    logger.info("[Neo4j] Starting document persistence (document_id=%s)", document_id)

    stages = [
        ("Sources", save_document_source),
        ("Entities", save_document_entities),
        ("Relationships", save_document_relationships),
        ("Claims", save_document_claims),
        ("Evidence", save_document_evidences),
        ("Evidence-claim links", save_document_evidence_claim_links),
        ("Evidence-source links", save_document_evidence_source_links),
    ]

    results = {}
    result_keys = ["sources", "entities", "relationships", "claims", "evidences", "evidence_claims", "evidence_sources"]

    for (stage_name, writer), result_key in zip(stages, result_keys):
        stage_started = time.monotonic()
        logger.info("[Neo4j] %s: starting", stage_name)
        try:
            results[result_key] = writer(driver, extracted_document)
        except Exception as exc:
            logger.exception("[Neo4j] %s: failed after %.3fs", stage_name,
                             time.monotonic() - stage_started)
            raise
        logger.info("[Neo4j] %s: completed (%.3fs)", stage_name,
                    time.monotonic() - stage_started)

    logger.info("[Neo4j] Document persistence completed (%.3fs)",
                time.monotonic() - started)
    return results