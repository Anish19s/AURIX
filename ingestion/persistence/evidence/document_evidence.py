from ingestion.persistence.evidence.evidence_writer import save_evidences

def save_document_evidence_tx(tx, chunk_results):
    saved = []

    for chunk in chunk_results:
        claims = chunk["claims"]
        metadata = chunk["metadata"]

        saved.extend(save_evidences(tx, claims, metadata))

    return saved

def save_document_evidences(driver, extracted_document: dict) -> list:
    if not isinstance(extracted_document,dict):
        raise TypeError("Extracted doc must be dictionary")

    extraction=extracted_document.get("extraction")

    if not isinstance(extraction,dict):
        raise ValueError("Extraction results must be a dictionary")
        
    chunk_res=extraction.get("results")
    if not isinstance(chunk_res,list):
        raise ValueError("chunks  must be a list")

   
    with driver.session() as session:
        saved_evidence=session.execute_write(save_document_evidence_tx,chunk_res)


    return saved_evidence
