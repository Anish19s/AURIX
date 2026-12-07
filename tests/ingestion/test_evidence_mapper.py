from ingestion.persistence.evidence.evidence_mapper import (
    generate_evidence_id,
    prepare_evidence
)


def test_deterministic_id():
    id1 = generate_evidence_id("doc123", "chunk01", "NVIDIA reported revenue.")
    id2 = generate_evidence_id("doc123", "chunk01", "NVIDIA reported revenue.")

    assert id1 == id2
    print("Deterministic ID test passed!")


def test_different_evidence_ids():
    id1 = generate_evidence_id("doc123", "chunk01", "NVIDIA reported revenue.")
    id2 = generate_evidence_id("doc123", "chunk01", "AMD reported revenue.")

    assert id1 != id2
    print("Different evidence ID test passed!")


def test_prepare_evidence():
    claim = {
        "evidence_text": "NVIDIA reported revenue of $30 billion."
    }

    metadata = {
        "document_id": "doc123",
        "chunk_id": "doc123_p4_c0",
        "page_number": 4
    }

    result = prepare_evidence(claim, metadata)

    assert result["text"] == claim["evidence_text"]
    assert result["document_id"] == "doc123"
    assert result["page_number"] == 4
    assert result["evidence_type"] == "direct_quote"

    print("Prepare evidence test passed!")


def test_missing_evidence():
    claim = {"evidence_text": ""}
    metadata = {
        "document_id": "doc123",
        "chunk_id": "chunk01",
        "page_number": 1
    }

    try:
        prepare_evidence(claim, metadata)
        assert False, "Expected ValueError"
    except ValueError:
        print("Missing evidence test passed!")


if __name__ == "__main__":
    test_deterministic_id()
    test_different_evidence_ids()
    test_prepare_evidence()
    test_missing_evidence()
