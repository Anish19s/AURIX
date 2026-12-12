def save_evidence_source_link(tx, evidence_id: str, source_id: str) -> dict:
    query="""
        MATCH (evidence:evidence {evidence_id:$evidence_id})
        MATCH (source:source {source_id:$source_id})


        MERGE (evidence)-[:EXTRACTED_FROM]->(source)

        RETURN
            evidence.evidence_id as evidence_id,
            source.source_id as source_id

    """

    res=tx.run(query,evidence_id=evidence_id,source_id=source_id)

    record=res.single()

    if record is None:
        raise ValueError("Evidence-source link could not be created")

    return record.data()

def save_evidence_source_links(tx, records: list, source_id: str) -> list:
    if not isinstance(records, list):
        raise TypeError("Evidence records must be a list")
    if not records:
        return []

    query="""
        UNWIND $records AS record
        MATCH (evidence:evidence {evidence_id: record.evidence_id})
        MATCH (source:source {source_id: $source_id})
        MERGE (evidence)-[:EXTRACTED_FROM]->(source)
        RETURN evidence.evidence_id AS evidence_id,
               source.source_id AS source_id
    """
    return [record.data() for record in tx.run(query, records=records, source_id=source_id)]


