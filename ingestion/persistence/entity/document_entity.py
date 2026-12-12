from ingestion.persistence.entity.entity_writer import save_entities
from ingestion.persistence.batching import execute_batches


def save_document_entities(driver, extracted_document: dict) -> list:
    if not isinstance(extracted_document, dict):
        raise TypeError("Extracted document must be a dictionary")

    extraction = extracted_document.get("extraction", {})
    chunk_results = extraction.get("results", [])

    if not isinstance(chunk_results, list):
        raise ValueError("Extraction results must be a list")

    all_entities = []

    for chunk_result in chunk_results:
        if not isinstance(chunk_result, dict):
            raise ValueError("Chunk result must be a dictionary")

        entities = chunk_result.get("entities", [])

        if not isinstance(entities, list):
            raise ValueError("Chunk entities must be a list")

        all_entities.extend(entities)

    if not all_entities:
        return []

    return execute_batches(
        driver,
        save_entities,
        all_entities,
        "Entities",
    )
