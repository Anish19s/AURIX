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

    grouped = {}
    for claim in claims:
        prepared = prepare_claim(claim, entities)
        subject = prepared.get("subject")
        object_entity = prepared.get("object")
        subject_key = (subject["label"], subject["id_property"]) if subject else None
        object_key = (object_entity["label"], object_entity["id_property"]) if object_entity else None
        grouped.setdefault((subject_key, object_key), []).append(prepared)

    saved=[]
    for (subject_key, object_key), prepared_claims in grouped.items():
        records=[]
        for prepared in prepared_claims:
            records.append({
                "claim_id": prepared["claim_id"],
                "predicate": prepared["predicate"],
                "description": prepared["description"],
                "valid_from": prepared.get("valid_from"),
                "valid_to": prepared.get("valid_to"),
                "subject_text": prepared["subject_text"],
                "object_text": prepared["object_text"],
                "subject_id": prepared["subject"]["entity_id"] if prepared["subject"] else None,
                "object_id": prepared["object"]["entity_id"] if prepared["object"] else None,
            })

        subject_clause = "WITH record, claim, null AS subject"
        if subject_key:
            label, id_property = subject_key
            subject_clause = f"OPTIONAL MATCH (subject:{label} {{{id_property}: record.subject_id}})"

        object_clause = "WITH record, claim, subject, null AS object"
        if object_key:
            label, id_property = object_key
            object_clause = f"OPTIONAL MATCH (object:{label} {{{id_property}: record.object_id}})"

        query=f"""
            UNWIND $records AS record
            MERGE (claim:claim {{claim_id: record.claim_id}})
            ON CREATE SET
                claim.predicate=record.predicate,
                claim.description=record.description,
                claim.subject_text=record.subject_text,
                claim.object_text=record.object_text,
                claim.valid_from=record.valid_from,
                claim.valid_to=record.valid_to,
                claim.status="pending_verification"
            WITH record, claim
            {subject_clause}
            WITH record, claim, subject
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
        saved.extend(record.data() for record in tx.run(query, records=records))

    return saved


