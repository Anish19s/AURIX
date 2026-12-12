from ingestion.persistence.evidence_source.evidence_source_writer import save_evidence_source_link, save_evidence_source_links
from ingestion.persistence.evidence.evidence_mapper import prepare_evidence
from ingestion.persistence.batching import execute_batches


def save_document_evidence_source_tx(tx, chunk_results: list, source_id: str) -> list:
    fin=[]

    for c in chunk_results:
        claims=c.get("claims")
        metadata=c.get("metadata")
        if not isinstance(claims, list):
            raise ValueError("claims must be a list")
        if not isinstance(metadata, dict):
            raise ValueError("metadata must be a dictionary")
        for cl in claims:
            prepared_evidence=prepare_evidence(cl,metadata)
            fin.append(save_evidence_source_link(
                tx,
                prepared_evidence["evidence_id"],
                source_id,
            ))

    return fin

def save_document_evidence_source_links(driver, extracted_document: dict) -> list:
    if not isinstance(extracted_document,dict):
        raise TypeError("extracted document must be a dict")

    extraction=extracted_document.get("extraction")
    if not isinstance(extraction,dict):
        raise ValueError("extraction must be a dict")

    chunk_res=extraction.get("results")
    if not isinstance(chunk_res,list):
        raise ValueError("chunk results must be a list")

    source_id=extracted_document.get("document_id")

    if not isinstance(source_id,str) or not source_id.strip():
        raise ValueError("source id must be a string")

    return execute_batches(
        driver,
        save_document_evidence_source_tx,
        chunk_res,
        "Evidence-source links",
        extra_args=(source_id,),
    )


