from ingestion.persistence.relationship.relationship_writer import save_relationships
from ingestion.persistence.batching import execute_batches


def save_document_relationships(driver, extracted_document: dict) -> list:
    if not isinstance(extracted_document, dict):
        raise TypeError("Extracted document must be a dictionary")

    extraction = extracted_document.get("extraction", {})
    chunk_results = extraction.get("results", [])

    if not isinstance(chunk_results, list):
        raise ValueError("Extraction results must be a list")

    all_entities = []
    all_relationships = []

    for chunk_result in chunk_results:
        if not isinstance(chunk_result, dict):
            raise ValueError("Chunk result must be a dictionary")

        entities = chunk_result.get("entities", [])
        relationships = chunk_result.get("relationships", [])

        if not isinstance(entities, list):
            raise ValueError("Chunk entities must be a list")

        if not isinstance(relationships, list):
            raise ValueError("Chunk relationships must be a list")

        all_entities.extend(entities)
        all_relationships.extend(relationships)

    if not all_relationships:
        return []

    return execute_batches(
        driver,
        save_relationships,
        all_relationships,
        "Relationships",
        extra_args=(all_entities,),
    )
