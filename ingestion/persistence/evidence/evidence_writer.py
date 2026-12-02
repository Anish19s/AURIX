from ingestion.persistence.evidence.evidence_mapper import prepare_evidence

def save_evidence(tx, prepared_evidence: dict) -> dict:
    query=f"""
        MERGE (evidence:evidence {evidence_id: $evidence_id})
        ON CREATE SET 
            evidence.evidence_id=$evidence_id,
            evidence.text=$evidence_text,
            evidence.document_id=$doc_id,
            evidence.page_number=$page_number,
            evidence.evidence_type=$evidence_type,
            evidence.chunk_id = $chunk_id

        RETURN 
        evidence.evidence_id AS evidence_id,
        evidence.text AS text,
        evidence.document_id AS document_id,
        evidence.page_number AS page_number,
        evidence.evidence_type AS evidence_type,  
        evidence.chunk_id AS chunk_id,
    """

    results=tx.run(query,evidence_id=prepared_evidence["evidence_id"],
    evidence_text=prepared_evidence["text"],doc_id=prepared_evidence["document_id"],
    page_number=prepared_evidence["page_number"],evidence_type=prepared_evidence["evidence_type"],
    chunk_id=prepared_evidence["chunk_id"])

    return results.single().data()


def save_evidence_data(tx,claim:dict,metadata:dict):
    prepared_evidence=prepare_evidence(tx,claim,metadata)
    return save_evidence(tx,prepared_evidence)

def save_evidences(tx,claims:list,metadata:dict):
    if not isinstance(evidences,list):
        raise TypeError("Evidences must be a list")
    
    saved=[]

    for claim in claims:
        ev=save_evidence_data(tx,claim,metadata)
        saved.append(ev)

    return saved