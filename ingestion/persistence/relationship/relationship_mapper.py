from ingestion.extractors.relationship_schema import validate_reln
from ingestion.persistence.entity.entity_mapper import (
    ENTITY_CONFIG,
    generate_entity_id,
)


def resolve_entity(name: str, entities: list) -> dict:
    matches = [
        entity
        for entity in entities
        if entity.get("name", "").strip().casefold()
        == name.strip().casefold()
    ]

    if not matches:
        raise ValueError(f"Entity not found in chunk: {name}")

    if len(matches) > 1:
        types = {entity.get("type") for entity in matches}

        if len(types) > 1:
            raise ValueError(
                f"Ambiguous entity type for: {name}"
            )

    entity = matches[0]
    entity_type = entity.get("type")

    if entity_type not in ENTITY_CONFIG:
        raise ValueError(f"Unsupported entity type: {entity_type}")

    config = ENTITY_CONFIG[entity_type]

    return {
        "name": entity["name"].strip(),
        "type": entity_type,
        "label": config["label"],
        "id_property": config["id_property"],
        "entity_id": generate_entity_id(
            entity_type,
            entity["name"],
        ),
    }


def prepare_relationship(relation: dict, entities: list) -> dict:
    if not validate_reln(relation):
        raise ValueError("Invalid relationship")

    subject = resolve_entity(relation["subject"], entities)
    object_entity = resolve_entity(relation["object"], entities)

    return {
        "subject": subject,
        "predicate": relation["predicate"],
        "object": object_entity,
    }
