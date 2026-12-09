from ingestion.extraction.entity_extractor import extract_entities
from ingestion.extraction.reln_extractor import extract_reln
from ingestion.extraction.claim_extractor import extract_claims
from ingestion.extraction.llm_client import GeminiDailyQuotaExceeded

def validate_chunk(chunk_data: dict) -> None:
    required_fields = [
        "text",
        "document_id",
        "chunk_id",
        "chunk_index",
        "page_number"
    ]

    for field in required_fields:
        if field not in chunk_data:
            raise ValueError(f"Missing required field: {field}")

    if not isinstance(chunk_data["text"], str):
        raise ValueError("Chunk text must be a string")

    if not chunk_data["text"].strip():
        raise ValueError("Chunk text cannot be empty")

def extract_chunk_data(client,chunk_data)->dict:
    validate_chunk(chunk_data)
    chunk_text = chunk_data["text"]
    entities=extract_entities(client,chunk_text)
    relns=extract_reln(client,chunk_text)
    claims=extract_claims(client,chunk_text)
    metadata = {
        "document_id": chunk_data["document_id"],
        "chunk_id": chunk_data["chunk_id"],
        "chunk_index": chunk_data["chunk_index"],
        "page_number": chunk_data["page_number"],
        "text":chunk_text
    }
    fin={
        "entities":entities,
        "claims":claims,
        "relationships":relns,
        "metadata":metadata
    }
    return fin


def extract_document_chunks(client,chunks)->dict:
    fin=[]
    errors=[]

    for chunk_index,c in enumerate(chunks):
        try:
            fin.append(extract_chunk_data(client,c))
            
        except GeminiDailyQuotaExceeded:
            raise
        except Exception as e:
            d={
                "chunk_index": chunk_index,
                "error_type": type(e).__name__,
                "error": str(e)
            }
            errors.append(d)

    res={
        "results":fin,
        "errors":errors
    }

    return res



def extract_ingested_document(client, document: dict) -> dict:
    if not isinstance(document, dict):
        raise TypeError("Document must be a dictionary")

    chunks = document.get("chunks")

    if not isinstance(chunks, list):
        raise ValueError("Document must contain a list of chunks")

    extraction= extract_document_chunks(client, chunks)

    return {
        **{key: value for key, value in document.items() if key != "chunks"},
        "extraction": extraction
    }
