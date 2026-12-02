import hashlib

def generate_evidence_id(document_id: str, chunk_id: str, evidence_text: str) -> str:
    id=f"{document_id}_{chunk_id}_{evidence_text.strip()}"
    digest=hashlib.sha256(id.encode("utf-8")).hexdigest()[:16]

    return f"evidence_{digest}"

def prepare_evidence(claim: dict, metadata: dict) -> dict:
    if not isinstance(claim,dict):
        raise TypeError("Claim must be dictionary")
    if not isinstance(metadata,dict):
        raise TypeError("Metadata must be dictionary")

    evidence_text=claim.get("evidence_text")
    if not isinstance(evidence_text, str) or not evidence_text.strip():
        raise ValueError("Evidence text must be a non-empty string")
    doc_id=metadata["document_id"]
    chunk_id=metadata["chunk_id"]
    page_no=metadata["page_number"]

    if not isinstance(doc_id, str) or not doc_id.strip():
        raise ValueError("Invalid document_id")

    if not isinstance(chunk_id, str) or not chunk_id.strip():
        raise ValueError("Invalid chunk_id")

    if not isinstance(page_no, int) or isinstance(page_no, bool) or page_no < 1:
        raise ValueError("Invalid page_number")
    evidence_id=generate_evidence_id(doc_id,chunk_id,evidence_text)

    return {
        "evidence_id":evidence_id,
        "text":evidence_text,
        "document_id":doc_id,
        "chunk_id":chunk_id,
        "page_number":page_no,
        "evidence_type":"direct_quote"
    }
