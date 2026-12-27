# Relationship types safe to traverse for bounded multi-hop retrieval.
# Excludes MADE and INTO (malformed/incorrect directions), the misspelled
# HEADQUATERED_IN, WORKS_FOR (person-centric, not company/product paths),
# and SUBJECT_OF/OBJECT_OF (those are claim links, not entity hops).
VALID_MULTI_HOP_RELS = (
    "DEVELOPS",
    "OUTPERFORMS",
    "COMPETES_WITH",
    "PARTNERS_WITH",
    "INVESTS_IN",
    "PART_OF",
)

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

        WITH claim, subject, object, evidence, source, collect(DISTINCT entity.name) AS entity_names

        RETURN
            claim.predicate as predicate,claim.description as description,coalesce(subject.name, claim.subject_text) AS subject,
        coalesce(object.name, claim.object_text) AS object,evidence.text as evidence_text,evidence.page_number as page_number,
            source.title as source_title,source.url as source_url,claim.claim_id as claim_id,evidence.evidence_id as evidence_id,
            source.publisher as publisher,source.published_at as published_date,
            entity_names
        ORDER BY evidence.evidence_id ASC
    '''

    res=tx.run(query,entity_name=entity_name)

    return res.data()


def retrieve_claims_for_entities(tx, entity_names: list[str]) -> list:
    """Retrieve claims/evidence linked to any of several entities in one query.

    This replaces the previous single-entity call so tasks with multiple
    entities retrieve evidence for every entity instead of only ``entities[0]``.
    Results are deduplicated by (claim_id, evidence_id) and carry the set of
    entities that led to each row, so downstream selection can preserve entity
    diversity and avoid over-representing one entity.
    """
    if not entity_names:
        return []

    query = '''
        MATCH (entity)
        WHERE entity.name IS NOT NULL
          AND toLower(entity.name) IN $entity_names_lower

        MATCH (entity)-[:SUBJECT_OF|OBJECT_OF]-(claim)
        OPTIONAL MATCH (subject)-[:SUBJECT_OF]->(claim)
        OPTIONAL MATCH (object)<-[:OBJECT_OF]-(claim)
        OPTIONAL MATCH (evidence)-[:SUPPORTS]->(claim)
        OPTIONAL MATCH (source)<-[:EXTRACTED_FROM]-(evidence)

        WITH claim, subject, object, evidence, source,
             collect(DISTINCT entity.name) AS entity_names

        WHERE evidence IS NOT NULL

        RETURN
            claim.predicate AS predicate,
            claim.description AS description,
            coalesce(subject.name, claim.subject_text) AS subject,
            coalesce(object.name, claim.object_text) AS object,
            evidence.text AS evidence_text,
            evidence.page_number AS page_number,
            source.title AS source_title,
            source.url AS source_url,
            claim.claim_id AS claim_id,
            evidence.evidence_id AS evidence_id,
            source.publisher AS publisher,
            source.published_at AS published_date,
            entity_names
        ORDER BY evidence.evidence_id ASC
    '''

    lowered = [name.strip().lower() for name in entity_names if name and name.strip()]
    res = tx.run(query, entity_names_lower=lowered)
    rows = res.data()

    # Deduplicate by (claim_id, evidence_id): a single claim/evidence can be
    # reachable via multiple entity paths in a multi-entity match. Merge entity
    # attribution so no information is lost, while dropping exact duplicate
    # rows. (Distinct claims sharing one evidence are intentionally kept here;
    # the retrieval pipeline dedups by evidence_id downstream.)
    seen: dict = {}
    order: list = []
    for row in rows:
        key = (row.get("claim_id"), row.get("evidence_id"))
        if key not in seen:
            seen[key] = dict(row)
            seen[key]["entity_names"] = list(row.get("entity_names") or [])
            order.append(key)
        else:
            existing = seen[key]
            existing["entity_names"] = list(dict.fromkeys(
                (existing.get("entity_names") or []) + (row.get("entity_names") or [])
            ))
    return [seen[k] for k in order]


def retrieve_claims_via_multi_hop(
    tx,
    entity_names: list[str],
    max_hops: int = 2,
    max_results: int = 50,
) -> list:
    """Bounded multi-hop retrieval from one or more entities to claims/evidence.

    Traverses up to ``max_hops`` entity-to-entity hops using only semantically
    valid relationship types, then reaches a claim via SUBJECT_OF/OBJECT_OF and
    its supporting evidence via SUPPORTS. Traversal is directional, requires
    the intermediate node to be a company or product, and stops before any
    malformed or unreliable relationship type (MADE, INTO, HEADQUATERED_IN,
    WORKS_FOR, SUBJ/OBJ_OF used as entity hops). Cycles are prevented by
    keeping paths simple (Neo4j variable-length paths are simple by default)
    and results are deduplicated by evidence_id by the caller.
    """
    if not entity_names:
        return []

    rels = "|".join(VALID_MULTI_HOP_RELS)
    hop_pattern = f"-[:{rels}*1..{max_hops}]->"

    query = f'''
        MATCH (entity)
        WHERE entity.name IS NOT NULL
          AND toLower(entity.name) IN $entity_names_lower

        MATCH (entity){hop_pattern}(intermediate)
        WHERE intermediate:company OR intermediate:product

        MATCH (intermediate)-[:SUBJECT_OF|OBJECT_OF]->(claim)
        OPTIONAL MATCH (subject)-[:SUBJECT_OF]->(claim)
        OPTIONAL MATCH (object)<-[:OBJECT_OF]-(claim)
        OPTIONAL MATCH (evidence)-[:SUPPORTS]->(claim)
        OPTIONAL MATCH (source)<-[:EXTRACTED_FROM]-(evidence)

        WITH claim, subject, object, evidence, source,
             collect(DISTINCT entity.name) AS entity_names

        WHERE evidence IS NOT NULL

        RETURN
            claim.predicate AS predicate,
            claim.description AS description,
            coalesce(subject.name, claim.subject_text) AS subject,
            coalesce(object.name, claim.object_text) AS object,
            evidence.text AS evidence_text,
            evidence.page_number AS page_number,
            source.title AS source_title,
            source.url AS source_url,
            claim.claim_id AS claim_id,
            evidence.evidence_id AS evidence_id,
            source.publisher AS publisher,
            source.published_at AS published_date,
            entity_names
        ORDER BY evidence.evidence_id ASC
        LIMIT $max_results
    '''

    lowered = [name.strip().lower() for name in entity_names if name and name.strip()]
    res = tx.run(query, entity_names_lower=lowered, max_results=max_results)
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
        ORDER BY evidence.evidence_id ASC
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
        ORDER BY coalesce(evidence.evidence_id, claim.claim_id) ASC
    """

    res=tx.run(query,source_title=source_title)

    return res.data()
