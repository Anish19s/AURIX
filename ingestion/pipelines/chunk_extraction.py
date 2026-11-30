from ingestion.extraction.entity_extractor import extract_entities
from ingestion.extraction.reln_extractor import extract_reln
from ingestion.extraction.claim_extractor import extract_claims


def extract_chunk_data(client,chunk_data)->dict:
    chunk_text = chunk_data["text"]
    entities=extract_entities(client,chunk_text)
    relns=extract_reln(client,chunk_text)
    claims=extract_claims(client,chunk_text)
    metadata = {
        "document_id": chunk_data["document_id"],
        "chunk_id": chunk_data["chunk_id"],
        "chunk_index": chunk_data["chunk_index"],
        "page_number": chunk_data["page_number"]
    }
    fin={
        "entities":entities,
        "claims":claims,
        "relationships":relns,
        "metadata":metadata
    }
    return fin


def extract_document_chunks(client,chunks)->list:
    fin=[]

    for c in chunks:
        fin.append(extract_chunk_data(client,c))

    return fin



def extract_ingested_document(client, document: dict) -> list:
    if not isinstance(document, dict):
        raise TypeError("Document must be a dictionary")

    chunks = document.get("chunks")

    if not isinstance(chunks, list):
        raise ValueError("Document must contain a list of chunks")

    return extract_document_chunks(client, chunks)
