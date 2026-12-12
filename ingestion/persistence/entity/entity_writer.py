from ingestion.persistence.entity.entity_mapper import (
    ENTITY_CONFIG,
    prepare_entity,
)


def save_entity(tx, prepared_entity: dict) -> dict:
    entity_type = prepared_entity["type"]
    config = ENTITY_CONFIG[entity_type]

    label = config["label"]
    id_property = config["id_property"]

    query = f"""
    MERGE (entity:{label} {{{id_property}: $entity_id}})
    ON CREATE SET
        entity.name = $name,
        entity.description = $description,
        entity.{id_property} = $entity_id
    ON MATCH SET
        entity.name = $name
    RETURN entity.name AS name,
           entity.{id_property} AS entity_id
    """

    result = tx.run(
        query,
        entity_id=prepared_entity["entity_id"],
        name=prepared_entity["name"],
        description=prepared_entity["description"],
    )

    return result.single().data()


def save_entity_data(tx, entity: dict) -> dict:
    prepared_entity = prepare_entity(entity)
    config = ENTITY_CONFIG[prepared_entity["type"]]

    prepared_entity[config["id_property"]] = prepared_entity["entity_id"]

    result = save_entity(tx, prepared_entity)
    return result


def save_entities(tx, entities: list) -> list:
    if not isinstance(entities, list):
        raise TypeError("Entities must be a list")

    grouped = {}
    for entity in entities:
        prepared = prepare_entity(entity)
        grouped.setdefault(prepared["type"], []).append({
            "entity_id": prepared["entity_id"],
            "name": prepared["name"],
            "description": prepared["description"],
        })

    saved_entities = []
    for entity_type, records in grouped.items():
        config = ENTITY_CONFIG[entity_type]
        label = config["label"]
        id_property = config["id_property"]
        query = f"""
        UNWIND $records AS record
        MERGE (entity:{label} {{{id_property}: record.entity_id}})
        ON CREATE SET
            entity.name=record.name,
            entity.description=record.description,
            entity.{id_property}=record.entity_id
        ON MATCH SET entity.name=record.name
        RETURN entity.name AS name,
               entity.{id_property} AS entity_id
        """
        result = tx.run(query, records=records)
        if hasattr(result, "__iter__"):
            saved_entities.extend(record.data() for record in result)
        elif hasattr(result, "single"):
            record = result.single()
            if record is not None:
                saved_entities.append(record.data())

    return saved_entities
