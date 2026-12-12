import hashlib

from ingestion.extractors.claim_schema import validate_claim
from ingestion.persistence.relationship.relationship_mapper import resolve_entity


def generate_claim_id(subject_id, predicate, object_id, description):
    fin_string=f"{subject_id}_{predicate}_{object_id}_{description.strip().casefold()}"
    digest = hashlib.sha256(fin_string.encode("utf-8")).hexdigest()[:16]

    return f"claim_{digest}"

def prepare_claim(claim: dict, entities: list) -> dict:
    if not validate_claim(claim):
        raise ValueError("invalid claim")

    try:
        subject_entity = resolve_entity(claim["subject"], entities)
    except ValueError:
        subject_entity = None

    try:
        object_entity = resolve_entity(claim["object"], entities)
    except ValueError:
        object_entity = None
    
    claim_id = generate_claim_id(
        subject_entity["entity_id"] if subject_entity else claim["subject"],
        claim["predicate"],
        object_entity["entity_id"] if object_entity else claim["object"],
        claim["description"]
    )
    return {
        "claim_id":claim_id,
        "subject":subject_entity,
        "object":object_entity,
        "predicate":claim.get("predicate").strip(),
        "description":claim.get("description").strip(),
        "valid_from":claim.get("valid_from"),
        "valid_to":claim.get("valid_to"),
        "subject_text": claim["subject"].strip(),
        "object_text": claim["object"].strip(),
    }