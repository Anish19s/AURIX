
import hashlib
import re


ENTITY_CONFIG = {
    "Company": {
        "label": "company",
        "id_property": "company_id",
    },
    "Person": {
        "label": "person",
        "id_property": "person_id",
    },
    "Product": {
        "label": "product",
        "id_property": "product_id",
    },
    "Location": {
        "label": "location",
        "id_property": "location_id",
    },
    "Investment": {
        "label": "investment",
        "id_property": "investment_id",
    },
}


def normalize_name(name: str) -> str:
    name = name.strip()
    name = re.sub(r"\s+", " ", name)
    return name.casefold()


def generate_entity_id(entity_type: str, name: str) -> str:
    normalized = normalize_name(name)

    identity = f"{entity_type}:{normalized}"
    digest = hashlib.sha256(identity.encode("utf-8")).hexdigest()[:16]

    prefix = entity_type.lower()
    return f"{prefix}_{digest}"


def prepare_entity(entity: dict) -> dict:
    if not isinstance(entity, dict):
        raise TypeError("Entity must be a dictionary")

    name = entity.get("name")
    entity_type = entity.get("type")
    description = entity.get("description", "")

    if not isinstance(name, str) or not name.strip():
        raise ValueError("Entity name must be a non-empty string")

    if entity_type not in ENTITY_CONFIG:
        raise ValueError(f"Unsupported entity type: {entity_type}")

    if not isinstance(description, str):
        raise ValueError("Entity description must be a string")

    config = ENTITY_CONFIG[entity_type]

    return {
        "name": name.strip(),
        "type": entity_type,
        "description": description.strip(),
        "label": config["label"],
        "id_property": config["id_property"],
        "entity_id": generate_entity_id(entity_type, name),
    }
