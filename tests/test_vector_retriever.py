
from unittest.mock import MagicMock

from retrieval.vector_retriever import retrieve_similar_evidence


def test_retrieve_similar_evidence():
    tx = MagicMock()

    expected = [
        {
            "evidence_id": "ev_1",
            "text": "NVIDIA compute remains fully utilized.",
            "score": 0.89
        },
        {
            "evidence_id": "ev_2",
            "text": "Vera Rubin is off to an extraordinary start.",
            "score": 0.84
        }
    ]

    tx.run.return_value.data.return_value = expected

    result = retrieve_similar_evidence(tx, [0.1] * 768)

    assert result == expected
    tx.run.assert_called_once()


def test_retrieve_similar_evidence_custom_limit():
    tx = MagicMock()
    tx.run.return_value.data.return_value = []

    retrieve_similar_evidence(tx, [0.1] * 768, limit=10)

    _, kwargs = tx.run.call_args

    assert kwargs["limit"] == 10


def test_retrieve_similar_evidence_no_results():
    tx = MagicMock()
    tx.run.return_value.data.return_value = []

    result = retrieve_similar_evidence(tx, [0.1] * 768)

    assert result == []
