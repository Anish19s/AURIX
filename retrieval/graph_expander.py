def expand_evidence_context(tx, evidence_id: str) -> dict:
        query=''' 
        MATCH (e:evidence)
        WHERE e.evidence_id = $evidence_id

        OPTIONAL MATCH (claim:claim)<-[:SUPPORTS]-(e)
        OPTIONAL MATCH (subject)-[:SUBJECT_OF]->(claim)
        OPTIONAL MATCH (claim)-[:OBJECT_OF]->(object)
        OPTIONAL MATCH (e)-[:EXTRACTED_FROM]->(source)

        RETURN
            e.evidence_id AS evidence_id,
            e.text AS evidence_text,
            collect(DISTINCT CASE WHEN claim IS NOT NULL THEN  {
            claim_id: claim.claim_id,
            claim_description: claim.description,
            predicate: claim.predicate,
            subject: subject.name,
            object: object.name
        }END) AS claims,

        collect(DISTINCT CASE WHEN claim IS NOT NULL THEN {
            source_title: source.title,
            source_url: source.url
        }END) AS sources
    '''

    result=tx.run(query,evidence_id=evidence_id)

    records = result.data()

    if not records:
        return {}

    return records[0]