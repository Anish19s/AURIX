from datetime import datetime, timezone


def prepare_source(extracted_document: dict) -> dict:
    if not isinstance(extracted_document,dict):
        raise TypeError("Extracted doc must be a dictionary")
    doc_id=extracted_document.get("document_id")
    source_url=extracted_document.get("source_url")

    if not isinstance(doc_id,str) or not doc_id.strip():
        raise ValueError("doc id must be a string")
    if not isinstance(source_url,str) or not source_url.strip():
        raise ValueError("source url must be a string")

    metadata = extracted_document.get("metadata")
    file_name = extracted_document.get("file_name")
    if not isinstance(metadata,dict):
        raise ValueError("metadata must be a dict")
    if not isinstance(file_name,str) or not file_name.strip():
        raise ValueError("doc id must be a string")
    curated = extracted_document.get("source_metadata", {})

    return {
        "source_id": doc_id,
        "url": source_url,
        "title": curated.get("title") or metadata.get("title") or file_name,
        "source_type": curated.get("source_type") or "pdf",
        "publisher": curated.get("publisher") or metadata.get("author"),
        "published_at": curated.get("published_at"),
        "accessed_at": datetime.now(timezone.utc).isoformat()
    }