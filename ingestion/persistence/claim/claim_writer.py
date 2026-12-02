from ingestion.persistence.claim.claim_mapper import prepare_claim

def save_claim(tx, prepared_claim):
    subject_entity=prepared_claim.get("subject")
    object_entity=prepared_claim.get("object")
    claim_id=prepared_claim.get("claim_id")
    predicate=prepared_claim.get("predicate")
    description=prepared_claim.get("description")

    subject_label=subject_entity["label"]
    subject_id_property=subject_entity["id_property"]

    object_label=object_entity["label"]
    object_id_property=object_entity["id_property"]

    valid_from=prepared_claim.get("valid_from")
    valid_to=prepared_claim.get("valid_to")
    query=f"""
    
        MATCH (subject:{subject_label} {{{subject_id_property}:$subject_id}})
        MATCH (object:{object_label} {{{object_id_property}:$object_id}})

        MERGE (claim:claim {{claim_id: $claim_id}})
        ON CREATE SET
            claim.predicate=$predicate,
            claim.description=$description,
            claim.valid_from=$valid_from,
            claim.valid_to=$valid_to,
            claim.status="pending_verification"


        MERGE (subject)-[:SUBJECT_OF]->(claim)
        MERGE (claim)-[:OBJECT_OF]->(object)

        RETURN claim.claim_id AS claim_id,
        claim.predicate AS predicate,
        claim.description AS description,
        claim.status AS status,
        subject.name AS subject,
        object.name AS object
        
    """

    result=tx.run(query,subject_id=subject_entity["entity_id"],
    object_id=object_entity["entity_id"],claim_id=claim_id,predicate=predicate,description=description,
    valid_from=valid_from,valid_to=valid_to
    )

    record = result.single()

    if record is None:
        raise ValueError(
            "Could not create claim: subject or object entity not found"
        )

    return record.data()



def save_claim_data(tx,claim,entities):
    prepared_claim=prepare_claim(claim,entities)
    return save_claim(tx,prepared_claim)


def save_claims(tx,claims,entities)->list:
    if not isinstance(claims,list):
        raise TypeError("claims must be a list")

    fin=[]
    for c in claims:
        saved_claim=save_claim_data(tx,c,entities)
        fin.append(saved_claim)

    return fin


