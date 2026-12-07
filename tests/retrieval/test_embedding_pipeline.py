
from unittest.mock import MagicMock

from retrieval.embedding_pipeline import (
    fetch_unembedded_evidence,
    save_evidence_embedding,
    embed_all_evidence,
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
    embedding = [0.1] * 768

    save_evidence_embedding(tx, "ev_1", embedding)

    tx.run.assert_called_once()
    args, kwargs = tx.run.call_args

    assert kwargs["evidence_id"] == "ev_1"
    assert kwargs["embedding"] == embedding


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
        result = embed_all_evidence(driver, client)

    assert result == {"processed": 2, "failed": 0}
    assert session.execute_write.call_count == 2
