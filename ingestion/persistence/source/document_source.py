from ingestion.persistence.source.source_mapper import prepare_source
from ingestion.persistence.source.source_writer import save_source


def save_document_source(driver, extracted_document: dict) -> dict:
    if not isinstance(extracted_document,dict):
        raise TypeError("extracted document must be a dict")

    prepared_source=prepare_source(extracted_document)

    with driver.session() as session:
        saved_source=session.execute_write(save_source,prepared_source)

    return saved_source