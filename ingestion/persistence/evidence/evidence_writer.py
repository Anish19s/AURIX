from ingestion.persistence.evidence.evidence_mapper import prepare_evidence

def save_evidence(tx, prepared_evidence: dict) -> dict:
    query="""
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
        evidence.chunk_id AS chunk_id
    """

    results=tx.run(query,evidence_id=prepared_evidence["evidence_id"],
    evidence_text=prepared_evidence["text"],doc_id=prepared_evidence["document_id"],
    page_number=prepared_evidence["page_number"],evidence_type=prepared_evidence["evidence_type"],
    chunk_id=prepared_evidence["chunk_id"])

    return results.single().data()


def save_evidence_data(tx,claim:dict,metadata:dict):
    prepared_evidence=prepare_evidence(claim,metadata)
    return save_evidence(tx,prepared_evidence)

def save_evidences(tx,claims:list,metadata:dict):
    if not isinstance(claims,list):
        raise TypeError("claims must be a list")

    if not claims:
        return []

    records=[]
    for claim in claims:
        prepared=prepare_evidence(claim,metadata)
        records.append({
            "evidence_id": prepared["evidence_id"],
            "evidence_text": prepared["text"],
            "doc_id": prepared["document_id"],
            "page_number": prepared["page_number"],
            "evidence_type": prepared["evidence_type"],
            "chunk_id": prepared["chunk_id"],
        })

    query="""
        UNWIND $records AS record
        MERGE (evidence:evidence {evidence_id: record.evidence_id})
        ON CREATE SET
            evidence.evidence_id=record.evidence_id,
            evidence.text=record.evidence_text,
            evidence.document_id=record.doc_id,
            evidence.page_number=record.page_number,
            evidence.evidence_type=record.evidence_type,
            evidence.chunk_id=record.chunk_id
        RETURN evidence.evidence_id AS evidence_id,
               evidence.text AS text,
               evidence.document_id AS document_id,
               evidence.page_number AS page_number,
               evidence.evidence_type AS evidence_type,
               evidence.chunk_id AS chunk_id
    """
    return [record.data() for record in tx.run(query, records=records)]