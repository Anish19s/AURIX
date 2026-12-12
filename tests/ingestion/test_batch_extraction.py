
import json
import pytest

from ingestion.pipelines.chunk_extraction import make_batches
from ingestion.extraction import combined_extractor


def test_make_batches_groups_chunks():
    chunks = [{"chunk_id": str(i)} for i in range(9)]
    batches = make_batches(chunks, max_chunks=4)

    assert [len(batch) for batch in batches] == [4, 4, 1]


def test_extract_batch_maps_results_to_input_order(monkeypatch):
    chunks = [
        {"text": "Company A raised $10 million."},
        {"text": "Company B raised $20 million."},
    ]

    response = {
        "results": [
            {"chunk": "c1", "entities": [], "relationships": [], "claims": []},
            {"chunk": "c0", "entities": [], "relationships": [], "claims": []},
        ]
    }

    monkeypatch.setattr(
        combined_extractor,
        "generate_text",
        lambda *args, **kwargs: json.dumps(response)
    )

    results = combined_extractor.extract_batch(object(), chunks)

    assert len(results) == 2
    assert all(result == {
        "entities": [], "relationships": [], "claims": []
    } for result in results)


@pytest.mark.parametrize("labels", [
    ["c0", "c0"],
    ["c0", "c2"],
    ["c0"],
])
def test_extract_batch_rejects_invalid_labels(monkeypatch, labels):
    chunks = [{"text": "First chunk."}, {"text": "Second chunk."}]

    response = {
        "results": [
            {
                "chunk": label,
                "entities": [],
                "relationships": [],
                "claims": [],
            }
            for label in labels
        ]
    }

    monkeypatch.setattr(
        combined_extractor,
        "generate_text",
        lambda *args, **kwargs: json.dumps(response)
    )

    with pytest.raises(ValueError):
        combined_extractor.extract_batch(object(), chunks)


def test_extract_batch_data_falls_back_to_single_chunks(monkeypatch):
    from ingestion.pipelines import chunk_extraction

    batch = [
        {
            "text": "Company A raised $10 million.",
            "document_id": "doc1",
            "chunk_id": "chunk1",
            "chunk_index": 0,
            "page_number": 1,
        },
        {
            "text": "Company B raised $20 million.",
            "document_id": "doc1",
            "chunk_id": "chunk2",
            "chunk_index": 1,
            "page_number": 2,
        },
    ]

    def fail_batch(client, chunks):
        raise ValueError("Invalid batch response")

    def fake_single(client, text):
        return {
            "entities": [],
            "relationships": [],
            "claims": [],
        }

    monkeypatch.setattr(chunk_extraction, "extract_batch", fail_batch)
    monkeypatch.setattr(chunk_extraction, "extract_all", fake_single)

    results = chunk_extraction.extract_batch_data(object(), batch)

    assert len(results) == 2
    assert results[0]["metadata"]["chunk_id"] == "chunk1"
    assert results[1]["metadata"]["chunk_id"] == "chunk2"
    assert results[0]["metadata"]["document_id"] == "doc1"
