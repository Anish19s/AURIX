import json

from ingestion.pipelines.chunk_extraction import make_batches
from ingestion.selectors.chunk_selector import select_chunks


def test_make_batches_honors_count_and_character_budget():
    chunks = [
        {"chunk_id": "a", "text": "x" * 1800},
        {"chunk_id": "b", "text": "y" * 1800},
        {"chunk_id": "c", "text": "z" * 1800},
    ]

    batches = make_batches(chunks, max_chunks=8, max_chars=2500)

    assert [len(batch) for batch in batches] == [1, 1, 1]


def test_make_batches_groups_small_chunks():
    chunks = [{"chunk_id": str(i), "text": "small text"} for i in range(9)]

    batches = make_batches(chunks, max_chunks=8, max_chars=24000)

    assert [len(batch) for batch in batches] == [8, 1]


def test_duplicate_normalization_is_detectable():
    from ingestion.selectors.chunk_selector import normalize_text

    first = "The same factual paragraph " * 5
    second = " " + first

    assert normalize_text(first) == normalize_text(second)
