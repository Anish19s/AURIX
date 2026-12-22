import json
from unittest.mock import MagicMock

from retrieval.reranker import rerank_evidence


def _client_with(payload):
    client = MagicMock()
    client.models.generate_content.return_value.text = payload
    return client


def test_rerank_parses_partial_json_and_keeps_unanswered_evidence():
    client = _client_with('{"results": [{"evidence_id": "E0", "score": 9}, ')
    evidences = [
        {"evidence_id": "E0", "text": "a", "score": 0.1},
        {"evidence_id": "E1", "text": "b", "score": 0.9},
        {"evidence_id": "E2", "text": "c", "score": 0.5},
    ]

    result = rerank_evidence(client, "q", evidences, limit=10)

    assert [e["evidence_id"] for e in result] == ["E0", "E1", "E2"]
    assert result[0]["rerank_score"] == 9
    # Evidence asked but unanswered is not silently dropped; it is ranked by
    # retrieval score and keeps a usable score instead of being removed.
    assert result[1]["rerank_score"] == 0.9
    assert all("rerank_score" in e for e in result)


def test_rerank_ties_break_by_retrieval_score():
    client = _client_with(
        json.dumps(
            {
                "results": [
                    {"evidence_id": "E0", "score": 5},
                    {"evidence_id": "E1", "score": 5},
                ]
            }
        )
    )
    evidences = [
        {"evidence_id": "E0", "text": "a", "score": 0.2},
        {"evidence_id": "E1", "text": "b", "score": 0.99},
    ]

    result = rerank_evidence(client, "q", evidences, limit=2)

    assert [e["evidence_id"] for e in result] == ["E1", "E0"]


def test_rerank_does_not_ask_more_than_cap_but_returns_all_when_limit_allows():
    client = _client_with(json.dumps({"results": []}))
    evidences = [
        {"evidence_id": f"E{i:03d}", "text": "x", "score": i / 1000}
        for i in range(200)
    ]

    result = rerank_evidence(client, "q", evidences, limit=200, max_candidates=10)

    # The cap only bounds what the LLM is asked for; the records are all
    # carried through the pipeline and ordered, with the cap's top kept.
    asked = client.models.generate_content.call_args.kwargs["contents"]
    assert len(asked) < 5000
    assert "E199" not in asked
    assert "E000" in asked
    assert len(result) == 200
