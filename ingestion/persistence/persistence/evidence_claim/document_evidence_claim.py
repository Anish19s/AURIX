from ingestion.persistence.evidence_claim.evidence_claim_writer import save_evidence_claim_links
from ingestion.persistence.batching import execute_batches


def save_document_evidence_claim_tx(tx, chunk_results, entities):
    saved = []

    for chunk in chunk_results:
        claims = chunk["claims"]
        metadata = chunk["metadata"]

        saved.extend(
            save_evidence_claim_links(tx, claims, metadata, entities)
        )

    return saved


def save_document_evidence_claim_links(driver, extracted_document: dict) -> list:
    if not isinstance(extracted_document,dict):
        raise TypeError("Extracted doc must be a dict")

    extraction=extracted_document.get("extraction")

    if not isinstance(extraction,dict):
        raise ValueError("Extraction results must be a dictionary")
        
    chunk_res=extraction.get("results")
    if not isinstance(chunk_res,list):
        raise ValueError("chunks  must be a list")
    
    all_entities = []

    for chunk in chunk_res:
        all_entities.extend(chunk["entities"])


    if not all_entities:
        return []
        
    return execute_batches(
        driver,
        save_document_evidence_claim_tx,
        chunk_res,
        "Evidence-claim links",
        extra_args=(all_entities,),
    )