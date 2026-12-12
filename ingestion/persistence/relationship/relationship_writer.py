from ingestion.extractors.relationship_schema import RELATIONSHIP_TYPES
from ingestion.persistence.entity.entity_mapper import ENTITY_CONFIG
from ingestion.persistence.relationship.relationship_mapper import prepare_relationship
import logging

logger = logging.getLogger(__name__)


def save_relationship(tx, prepared_relationship: dict) -> dict:
    subject = prepared_relationship["subject"]
    object_entity = prepared_relationship["object"]
    predicate = prepared_relationship["predicate"]

    if predicate not in RELATIONSHIP_TYPES:
        raise ValueError(f"Unsupported relationship: {predicate}")

    subject_config = ENTITY_CONFIG[subject["type"]]
    object_config = ENTITY_CONFIG[object_entity["type"]]

    subject_label = subject_config["label"]
    subject_id_property = subject_config["id_property"]

    object_label = object_config["label"]
    object_id_property = object_config["id_property"]

    query = f"""
    MATCH (subject:{subject_label} {{{subject_id_property}: $subject_id}})
    MATCH (object:{object_label} {{{object_id_property}: $object_id}})
    MERGE (subject)-[relation:{predicate}]->(object)
    RETURN type(relation) AS predicate,
           subject.name AS subject,
           object.name AS object
    """

    result = tx.run(
        query,
        subject_id=subject["entity_id"],
        object_id=object_entity["entity_id"],
    )

    record = result.single()

    if record is None:
        raise ValueError(
            "Could not create relationship: subject or object not found"
        )

    return record.data()


def save_relationship_data(tx, relationship: dict, entities: list) -> dict:
    prepared = prepare_relationship(relationship, entities)
    return save_relationship(tx, prepared)


def save_relationships(tx, relationships: list, entities: list) -> list:
    if not isinstance(relationships, list):
        raise TypeError("Relationships must be a list")

    grouped = {}
    skipped = []
    for relationship in relationships:
        try:
            prepared = prepare_relationship(relationship, entities)
        except ValueError as exc:
            message = str(exc)
            if "Ambiguous entity type" in message or "Entity not found in chunk" in message:
                skipped.append(message)
                logger.warning("[Neo4j] Relationships: skipped unresolved relationship %s", exc)
                continue
            raise

        subject = prepared["subject"]
        object_entity = prepared["object"]
        predicate = prepared["predicate"]
        if predicate not in RELATIONSHIP_TYPES:
            raise ValueError(f"Unsupported relationship: {predicate}")
        key = (
            subject["label"], subject["id_property"],
            object_entity["label"], object_entity["id_property"],
            predicate,
        )
        grouped.setdefault(key, []).append(prepared)

    saved_relationships=[]
    for key, prepared_items in grouped.items():
        subject_label, subject_id_property, object_label, object_id_property, predicate = key
        records=[{
            "subject_id": item["subject"]["entity_id"],
            "object_id": item["object"]["entity_id"],
        } for item in prepared_items]

        query=f"""
            UNWIND $records AS record
            MATCH (subject:{subject_label} {{{subject_id_property}: record.subject_id}})
            MATCH (object:{object_label} {{{object_id_property}: record.object_id}})
            MERGE (subject)-[relation:{predicate}]->(object)
            RETURN type(relation) AS predicate,
                   subject.name AS subject,
                   object.name AS object
        """
        saved_relationships.extend(
            record.data() for record in tx.run(query, records=records)
        )

    return saved_relationships
