from ingestion.persistence.claim.document_claim import save_document_claims
from ingestion.persistence.entity.document_entity import save_document_entities
from ingestion.persistence.relationship.document_relationship_writer import save_document_relationships
from ingestion.persistence.source.document_source import save_document_source
from ingestion.persistence.evidence.document_evidence import save_document_evidences
from ingestion.persistence.evidence_claim.document_evidence_claim import save_document_evidence_claim_links
from ingestion.persistence.evidence_source.document_evidence_source import save_document_evidence_source_links

def persist_document(driver, extracted_document: dict) -> dict:
    sources=save_document_source(driver,extracted_document)
    entities=save_document_entities(driver,extracted_document)
    relationships=save_document_relationships(driver,extracted_document)
    claims=save_document_claims(driver,extracted_document)
    ev=save_document_evidences(driver,extracted_document)
    ev_claim=save_document_evidence_claim_links(driver,extracted_document)
    ev_source=save_document_evidence_source_links(driver,extracted_document)


    return {
        "sources":sources,
        "entities":entities,
        "relationships":relationships,
        "claims":claims,
        "evidences":ev,
        "evidence_claims":ev_claim,
        "evidence_sources":ev_source
    }