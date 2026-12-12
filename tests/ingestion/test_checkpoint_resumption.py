import hashlib
import json

import scripts.ingest_document as ingest_document


def _hash(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def test_completed_checkpoint_chunk_is_skipped_on_resume(tmp_path, monkeypatch):
    chunk = {
        "document_id": "doc1",
        "chunk_id": "doc1_p1_c0",
        "chunk_index": 0,
        "page_number": 1,
        "text": "A sufficiently detailed factual chunk containing a model investment and company partnership.",
    }
    checkpoint_path = tmp_path / "doc1.json"
    checkpoint_path.write_text(json.dumps({
        "document_id": "doc1",
        "completed_chunks": {
            "doc1_p1_c0": {
                "entities": [],
                "claims": [],
                "relationships": [],
                "metadata": {
                    "document_id": "doc1",
                    "chunk_id": "doc1_p1_c0",
                    "chunk_index": 0,
                    "page_number": 1,
                    "text": chunk["text"],
                },
                "chunk_hash": _hash(chunk["text"]),
            }
        },
        "skipped_chunks": [],
    }))

    document = {
        "document_id": "doc1",
        "chunks": [chunk],
    }

    result = ingest_document.extract_with_checkpoint(document, object(), checkpoint_path)

    assert len(result["extraction"]["results"]) == 1
