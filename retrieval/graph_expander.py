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