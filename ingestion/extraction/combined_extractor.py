import json

from ingestion.extractors.prompts import build_combined_prompt
from ingestion.extraction.llm_client import generate_text

from ingestion.extractors.entity_schema import validate_entity
from ingestion.extractors.relationship_schema import validate_reln
from ingestion.extractors.claim_schema import validate_claim


def extract_all(client, chunk_text: str) -> dict:

    prompt = build_combined_prompt(chunk_text)

    response_text = generate_text(client, prompt)

    try:
        data = json.loads(response_text)
    except json.JSONDecodeError:
        return {
            "entities": [],
            "relationships": [],
            "claims": []
        }

    if not isinstance(data, dict):
        return {
            "entities": [],
            "relationships": [],
            "claims": []
        }

    entities = data.get("entities", [])
    relationships = data.get("relationships", [])
    claims = data.get("claims", [])

    if not isinstance(entities, list):
        entities = []

    if not isinstance(relationships, list):
        relationships = []

    if not isinstance(claims, list):
        claims = []

    valid_entities = [
        entity for entity in entities
        if isinstance(entity, dict) and validate_entity(entity)
    ]

    valid_relationships = [
        rel for rel in relationships
        if isinstance(rel, dict) and validate_reln(rel)
    ]

    valid_claims = []

    for claim in claims:
        if not isinstance(claim, dict):
            continue

        if not validate_claim(claim):
            continue

        evidence = claim.get("evidence_text")

        if evidence in chunk_text:
            valid_claims.append(claim)

    return {
        "entities": valid_entities,
        "relationships": valid_relationships,
        "claims": valid_claims
    }

