def save_claim(tx, prepared_claim):
    subject_entity=prepared_claim.get("subject")
    object_entity=prepared_claim.get("object")
    claim_id=prepared_claim.get("claim_id")
    predicate=prepared_claim.get("predicate")

    subject_label=subject_entity["label"]
    subject_id_property=subject_entity["id_property"]

    object_label=object_entity["label"]
    object_id_property=object_entity["id_property"]
    query=f"""
    
        MATCH (subject:{subject_label} {{{subject_id_property}:$subject_id}})
        MATCH (object:{object_label} {{{object_id_property}:$object_id}})

        MERGE (claim:claim {claim_id: $claim_id})

        MERGE (subject)-(:SUBJECT_OF)->(claim)
        MERGE (claim)-(:OBJECT_OF)->(object)
    """