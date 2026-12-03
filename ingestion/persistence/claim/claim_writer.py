from ingestion.persistence.claim.claim_mapper import prepare_claim

def save_claim(tx, prepared_claim):
    subject_entity = prepared_claim.get("subject")
    object_entity = prepared_claim.get("object")

    claim_id = prepared_claim.get("claim_id")
    predicate = prepared_claim.get("predicate")
    description = prepared_claim.get("description")

    subject_clause = (
        f"OPTIONAL MATCH (subject:{subject_entity['label']} "
        f"{{{subject_entity['id_property']}: $subject_id}})"
        if subject_entity else
        "WITH claim, null AS subject"
    )

    object_clause = (
        f"OPTIONAL MATCH (object:{object_entity['label']} "
        f"{{{object_entity['id_property']}: $object_id}})"
        if object_entity else
        "WITH claim, subject, null AS object"
    )

    query = f"""
        MERGE (claim:claim {{claim_id: $claim_id}})
        ON CREATE SET
            claim.predicate = $predicate,
            claim.description = $description,
            claim.subject_text = $subject_text,
            claim.object_text = $object_text,
            claim.valid_from = $valid_from,
            claim.valid_to = $valid_to,
            claim.status = "pending_verification"

        WITH claim
        {subject_clause}

        WITH claim, subject
        {object_clause}

        FOREACH (_ IN CASE WHEN subject IS NOT NULL THEN [1] ELSE [] END |
            MERGE (subject)-[:SUBJECT_OF]->(claim)
        )

        FOREACH (_ IN CASE WHEN object IS NOT NULL THEN [1] ELSE [] END |
            MERGE (claim)-[:OBJECT_OF]->(object)
        )

        RETURN claim.claim_id AS claim_id,
               claim.predicate AS predicate,
               claim.description AS description,
               claim.status AS status,
               coalesce(subject.name, claim.subject_text) AS subject,
               coalesce(object.name, claim.object_text) AS object
    """

    result = tx.run(
        query,
        subject_id=subject_entity["entity_id"] if subject_entity else None,
        object_id=object_entity["entity_id"] if object_entity else None,
        subject_text=prepared_claim["subject_text"],
        object_text=prepared_claim["object_text"],
        claim_id=claim_id,
        predicate=predicate,
        description=description,
        valid_from=prepared_claim.get("valid_from"),
        valid_to=prepared_claim.get("valid_to")
    )

    record = result.single()

    if record is None:
        raise ValueError("Could not create claim")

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


