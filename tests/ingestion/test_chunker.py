
from ingestion.chunkers.text_chunker import chunk_page_with_metadata


def test_chunk_page_with_metadata():
    text = """NVIDIA announced a partnership.

The agreement focuses on AI infrastructure."""

    result = chunk_page_with_metadata(
        text,
        document_id="DOC001",
        page_number=3,
        max_chars=50
    )

    assert len(result) > 0
    assert result[0]["document_id"] == "DOC001"
    assert result[0]["page_number"] == 3
    assert result[0]["chunk_index"] == 0
    assert result[0]["chunk_id"] == "DOC001_p3_c0"
    assert result[0]["text"] != ""

    # Check every chunk's metadata
    for chunk in result:
        assert chunk["document_id"] == "DOC001"
        assert chunk["page_number"] == 3
        assert chunk["text"] != ""

    # Check sequential indexes
    assert [chunk["chunk_index"] for chunk in result] == list(range(len(result)))

    # Check unique chunk IDs
    chunk_ids = [chunk["chunk_id"] for chunk in result]
    assert len(chunk_ids) == len(set(chunk_ids))

    print("Chunker test passed!")


if __name__ == "__main__":
    test_chunk_page_with_metadata()
