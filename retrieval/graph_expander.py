def expand_evidence_context(tx, evidence_id: str) -> dict:
        query=''' 
            MATCH (e:evidence)
            WHERE e.evidence_id = $evidence_id

            OPTIONAL MATCH (claim:claim)<-[:SUPPORTS]-(e)
            OPTIONAL MATCH (subject)-[:SUBJECT_OF]->(claim)
            OPTIONAL MATCH (claim)-[:OBJECT_OF]->(object)
            OPTIONAL MATCH (e)-[:EXTRACTED_FROM]->(source)

            OPTIONAL MATCH (related_evidence:evidence)-[:SUPPORTS]->(claim)
            WHERE related_evidence.evidence_id <> $evidence_id

            RETURN
                e.evidence_id AS evidence_id,
                e.text AS evidence_text,
                collect(DISTINCT CASE
                    WHEN related_evidence IS NOT NULL THEN {
                        evidence_id: related_evidence.evidence_id,
                        evidence_text: related_evidence.text
                    }
                END) AS related_evidence,
                collect(DISTINCT CASE WHEN claim IS NOT NULL THEN  {
                claim_id: claim.claim_id,
                claim_description: claim.description,
                predicate: claim.predicate,
                subject: coalesce(subject.name, claim.subject_text),
                object: coalesce(object.name, claim.object_text)
            }END) AS claims,

            collect(DISTINCT CASE WHEN source IS NOT NULL THEN {
                source_title: source.title,
                source_url: source.url
            }END) AS sources
        '''

        result=tx.run(query,evidence_id=evidence_id)

        records = result.data()

        if not records:
            return {}

        return records[0]


def expand_evidence_contexts_batch(tx, evidence_ids: list[str]) -> dict[str, dict]:
    """Expand context for multiple evidence IDs in a single Neo4j query.

    Uses UNWIND to avoid N separate round-trips.  Returns {evidence_id: record}
    so callers can merge results back into the evidence list.
    """
    if not evidence_ids:
        return {}

    query = '''
    UNWIND $evidence_ids AS evidence_id
    MATCH (e:evidence)
    WHERE e.evidence_id = evidence_id

    OPTIONAL MATCH (claim:claim)<-[:SUPPORTS]-(e)
    OPTIONAL MATCH (subject)-[:SUBJECT_OF]->(claim)
    OPTIONAL MATCH (claim)-[:OBJECT_OF]->(object)
    OPTIONAL MATCH (e)-[:EXTRACTED_FROM]->(source)

    OPTIONAL MATCH (related_evidence:evidence)-[:SUPPORTS]->(claim)
    WHERE related_evidence.evidence_id <> evidence_id

    RETURN
        e.evidence_id AS evidence_id,
        e.text AS evidence_text,
        collect(DISTINCT CASE
            WHEN related_evidence IS NOT NULL THEN {
                evidence_id: related_evidence.evidence_id,
                evidence_text: related_evidence.text
            }
        END) AS related_evidence,
        collect(DISTINCT CASE WHEN claim IS NOT NULL THEN  {
        claim_id: claim.claim_id,
        claim_description: claim.description,
        predicate: claim.predicate,
        subject: coalesce(subject.name, claim.subject_text),
        object: coalesce(object.name, claim.object_text)
    }END) AS claims,

    collect(DISTINCT CASE WHEN source IS NOT NULL THEN {
        source_title: source.title,
        source_url: source.url
    }END) AS sources
    '''

    result = tx.run(query, evidence_ids=evidence_ids)
    records = result.data()

    out: dict[str, dict] = {}
    for rec in records:
        out[rec["evidence_id"]] = rec
    return out