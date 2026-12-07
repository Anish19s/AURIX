
from unittest.mock import MagicMock

from retrieval.reranker import rerank_evidence


def test_rerank_evidence():
    client = MagicMock()

    client.models.generate_content.return_value.text = """
    {
        "results": [
            {"evidence_id": "E1", "score": 4},
            {"evidence_id": "E2", "score": 9},
            {"evidence_id": "E3", "score": 6}
        ]
    }
    """

    evidences = [
        {"evidence_id": "E1", "text": "Evidence one", "score": 0.8},
        {"evidence_id": "E2", "text": "Evidence two", "score": 0.9},
        {"evidence_id": "E3", "text": "Evidence three", "score": 0.7}
    ]

    result = rerank_evidence(
        client,
        "Test query",
        evidences,
        limit=2
    )

    assert len(result) == 2
    assert result[0]["evidence_id"] == "E2"
    assert result[1]["evidence_id"] == "E3"
    assert result[0]["rerank_score"] == 9
    assert result[1]["rerank_score"] == 6
    assert result[0]["score"] == 0.9
