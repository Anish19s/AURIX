from ingestion.persistence.claim.claim_mapper import prepare_claim
from ingestion.persistence.evidence.evidence_mapper import prepare_evidence



def save_evidence_claim_link(tx, evidence_id: str, claim_id: str) -> dict:

    query="""
        MATCH (evidence:evidence {evidence_id:$evidence_id})
        MATCH (claim:claim {claim_id:$claim_id})

        MERGE (evidence)-[:SUPPORTS]->(claim)


        RETURN evidence.evidence_id as evidence_id,claim.claim_id as claim_id
    """

    result=tx.run(query,evidence_id=evidence_id,claim_id=claim_id)

    record = result.single()

    if record is None:
        raise ValueError("Evidence or claim node not found")

    return record.data()

def save_evidence_claim_links(tx, claims: list, metadata: dict, entities: list) -> list:
    if not isinstance(claims,list):
        raise TypeError("Claims must be a list")

    if not isinstance(metadata,dict):
        raise TypeError("Metadata must be a dict")
    
    if not isinstance(entities,list):
        raise TypeError("Entities must be a list")

    fin=[]
    for c in claims:
        prepared_claim=prepare_claim(c,entities)
        prepared_evidence=prepare_evidence(c,metadata)

        ev_id=prepared_evidence.get("evidence_id")
        claim_id=prepared_claim.get("claim_id")

        fin.append(save_evidence_claim_link(tx,ev_id,claim_id))

    if not fin:
        return []


    return fin


