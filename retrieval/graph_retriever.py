def retrieve_claims_for_entity(tx, entity_name: str) -> list:
    query='''
        MATCH (entity)
        WHERE entity.name is NOT NULL and toLower(entity.name)=toLower($entity_name)

        MATCH (entity)-[:SUBJECT_OF|OBJECT_OF]-(claim)
        OPTIONAL MATCH (subject)-[:SUBJECT_OF]->(claim)
        OPTIONAL MATCH (object)<-[:OBJECT_OF]-(claim)
        OPTIONAL MATCH (evidence)-[:SUPPORTS]->(claim)
        OPTIONAL MATCH (source)<-[:EXTRACTED_FROM]-(evidence)

        WHERE evidence is not NULL

        RETURN
            claim.predicate as predicate,claim.description as description,coalesce(subject.name, claim.subject_text) AS subject,
        coalesce(object.name, claim.object_text) AS object,evidence.text as evidence_text,evidence.page_number as page_number,
            source.title as source_title,source.url as source_url,claim.claim_id as claim_id,evidence.evidence_id as evidence_id,
            source.publisher as publisher,source.published_at as published_date
    '''

    res=tx.run(query,entity_name=entity_name)

    return res.data()


def retrieve_claims_by_keyword(tx, keyword: str) -> list:
    query='''
        MATCH (claim)
        OPTIONAL MATCH (subject)-[:SUBJECT_OF]->(claim)
        OPTIONAL MATCH (object)<-[:OBJECT_OF]-(claim)
        OPTIONAL MATCH (evidence)-[:SUPPORTS]->(claim)
        OPTIONAL MATCH (evidence)-[:EXTRACTED_FROM]->(source)
        
        WITH claim,subject,object,evidence,source

        WHERE  evidence IS NOT NULL and (toLower(claim.description) CONTAINS toLower($keyword) or toLower(claim.predicate) CONTAINS toLower($keyword) 
        or toLower(evidence.text) CONTAINS toLower($keyword))
 
        RETURN
            source.title as source_title,
            source.url as source_url,
            claim.claim_id as claim_id,
            claim.description as description,
            coalesce(subject.name, claim.subject_text) AS subject,
            coalesce(object.name, claim.object_text) AS object,
            evidence.text as evidence_text,evidence.page_number as page_number,
            claim.predicate as predicate,
            evidence.evidence_id AS evidence_id
    '''

    res=tx.run(query,keyword=keyword)

    return res.data()


def retrieve_claims_by_source(tx, source_title: str) -> list:
    
    query="""
        MATCH (source)
        where toLower(source.title) CONTAINS toLower($source_title)

        OPTIONAL MATCH (evidence)-[:EXTRACTED_FROM]->(source)
        OPTIONAL MATCH (claim)<-[:SUPPORTS]-(evidence)
        OPTIONAL MATCH (subject)-[:SUBJECT_OF]->(claim)
        OPTIONAL MATCH (object)<-[:OBJECT_OF]-(claim)

        RETURN 
            source.title as source_title,
            source.url as source_url,
            source.publisher as publisher,
            source.published_at as published_at,
            claim.claim_id as claim_id,
            claim.predicate as predicate,
            claim.description as description,
            coalesce(subject.name, claim.subject_text) AS subject,
            coalesce(object.name, claim.object_text) AS object,
            evidence.text as evidence_text,evidence.page_number as page_number,
            evidence.evidence_id AS evidence_id
    """

    res=tx.run(query,source_title=source_title)

    return res.data()
