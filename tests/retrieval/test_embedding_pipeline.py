from unittest.mock import MagicMock
import pytest

from retrieval.embedding_pipeline import (
    fetch_unembedded_evidence,
    save_evidence_embedding,
    embed_all_evidence,
    generate_embedding_with_retry,
    validate_embedding,
)


def test_fetch_unembedded_evidence():
    tx = MagicMock()
    tx.run.return_value.data.return_value = [
        {"evidence_id": "ev_1", "text": "NVIDIA compute remains fully utilized."}
    ]

    result = fetch_unembedded_evidence(tx)

    assert len(result) == 1
    assert result[0]["evidence_id"] == "ev_1"
    tx.run.assert_called_once()


def test_save_evidence_embedding():
    tx = MagicMock()
    tx.run.return_value.single.return_value = {"evidence_id": "ev_1"}
    embedding = [0.1] * 768

    written = save_evidence_embedding(tx, "ev_1", embedding)

    assert written is True
    tx.run.assert_called_once()
    args, kwargs = tx.run.call_args

    assert kwargs["evidence_id"] == "ev_1"
    assert kwargs["embedding"] == embedding


def test_existing_embedding_cannot_be_overwritten():
    tx = MagicMock()
    tx.run.return_value.single.return_value = None

    written = save_evidence_embedding(tx, "ev_existing", [0.2] * 768)

    assert written is False
    query = tx.run.call_args.args[0]
    assert "evidence.embedding IS NULL" in query


def test_embed_all_evidence():
    driver = MagicMock()
    session = MagicMock()
    driver.session.return_value.__enter__.return_value = session

    evidence = [
        {"evidence_id": "ev_1", "text": "NVIDIA compute remains fully utilized."},
        {"evidence_id": "ev_2", "text": "Vera Rubin delivers improved performance."}
    ]

    session.execute_read.return_value = evidence
    session.execute_write.return_value = None

    client = MagicMock()

    from unittest.mock import patch

    with patch(
        "retrieval.embedding_pipeline.generate_embedding",
        return_value=[0.1] * 768
    ):
        embed_all_evidence(driver, client)


def test_fetch_unembedded_evidence_with_document_filter():
    tx = MagicMock()
    tx.run.return_value.data.return_value = [{"evidence_id": "ev_1", "text": "Stanford evidence"}]

    result = fetch_unembedded_evidence(tx, "stanford-doc")

    assert result[0]["evidence_id"] == "ev_1"
    args, kwargs = tx.run.call_args
    assert kwargs["document_id"] == "stanford-doc"


class _TransientEmbeddingError(Exception):
    code = 503


def test_generate_embedding_retries_503(monkeypatch):
    from retrieval import embedding_pipeline

    monkeypatch.setattr(embedding_pipeline, "EMBEDDING_MAX_RETRIES", 3)
    monkeypatch.setattr(embedding_pipeline.time, "sleep", lambda _: None)
    monkeypatch.setattr(embedding_pipeline, "_wait_for_request_spacing", lambda: None)

    import retrieval.embedding_pipeline as pipeline

    outcomes = iter([_TransientEmbeddingError("HTTP 503 unavailable"), [0.1] * 768])

    def fake_generate(client, text, task_type="RETRIEVAL_DOCUMENT"):
        outcome = next(outcomes)
        if isinstance(outcome, Exception):
            raise outcome
        return outcome

    monkeypatch.setattr(pipeline, "generate_embedding", fake_generate)

    result = generate_embedding_with_retry(object(), "Stanford evidence", max_retries=3)

    assert len(result) == 768


class _Transient429Error(Exception):
    code = 429


def test_generate_embedding_retries_429(monkeypatch):
    import retrieval.embedding_pipeline as pipeline

    monkeypatch.setattr(pipeline, "EMBEDDING_MAX_RETRIES", 3)
    monkeypatch.setattr(pipeline.time, "sleep", lambda _: None)
    monkeypatch.setattr(pipeline, "_wait_for_request_spacing", lambda: None)

    outcomes = iter([_Transient429Error("HTTP 429 retry in 1s"), [0.2] * 768])

    def fake_generate(client, text, task_type="RETRIEVAL_DOCUMENT"):
        outcome = next(outcomes)
        if isinstance(outcome, Exception):
            raise outcome
        return outcome

    monkeypatch.setattr(pipeline, "generate_embedding", fake_generate)

    result = generate_embedding_with_retry(object(), "Retry this text", max_retries=3)
    assert len(result) == 768


def test_validate_embedding_rejects_wrong_dimension():
    with pytest.raises(ValueError, match="dimension mismatch"):
        validate_embedding([0.1] * 767)


def test_embed_all_evidence_is_resumed_when_first_run_saves(monkeypatch):
    driver = MagicMock()
    session = MagicMock()
    driver.session.return_value.__enter__.return_value = session

    first_fetch = [{"evidence_id": "ev_1", "text": "Stanford evidence"}]
    second_fetch = []

    session.execute_read.side_effect = [first_fetch, {"embedded": 0, "remaining": 1}, second_fetch, {"embedded": 1, "remaining": 0}]

    monkeypatch.setattr(
        "retrieval.embedding_pipeline.generate_embedding_with_retry",
        lambda client, text: [0.1] * 768,
    )

    first = embed_all_evidence(driver, object(), document_id="stanford-doc")
    second = embed_all_evidence(driver, object(), document_id="stanford-doc")

    assert first["processed"] == 1
    assert first["failed"] == 0
    assert first["remaining"] == 0
    assert second["processed"] == 0
    assert second["skipped"] == 1
    assert second["remaining"] == 0


def test_invalid_dimension_is_not_persisted(monkeypatch):
    driver = MagicMock()
    session = MagicMock()
    driver.session.return_value.__enter__.return_value = session
    session.execute_read.side_effect = [
        [{"evidence_id": "ev_1", "text": "Bad vector"}],
        {"embedded": 0, "remaining": 1},
    ]

    monkeypatch.setattr(
        "retrieval.embedding_pipeline.generate_embedding_with_retry",
        lambda client, text: [0.1] * 767,
    )

    result = embed_all_evidence(driver, object(), document_id="doc-1")

    assert result["failed"] == 1
    assert result["embedded"] == 0
    assert session.execute_write.call_count == 0
