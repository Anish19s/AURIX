
from unittest.mock import MagicMock, patch

from retrieval.hybrid_retriever import hybrid_retrieve


@patch("retrieval.hybrid_retriever.rerank_evidence")
@patch("retrieval.hybrid_retriever.generate_embedding")
def test_hybrid_retrieve(mock_embedding, mock_rerank):
    mock_embedding.return_value = [0.1, 0.2, 0.3]
    mock_rerank.side_effect = lambda client, query, evidences, limit: evidences[:limit]

    driver = MagicMock()
    session = driver.session.return_value.__enter__.return_value

    evidence = {
        "evidence_id": "EVD001",
        "text": "NVIDIA expands AI infrastructure",
        "score": 0.91
    }

    expanded = {
        "evidence_id": "EVD001",
        "evidence_text": "NVIDIA expands AI infrastructure",
        "claims": [],
        "sources": []
    }

    entity_claim = {
        "claim_id": "CL001",
        "evidence_id": "EVD001",
        "description": "NVIDIA expands infrastructure",
        "evidence_text": "NVIDIA expands infrastructure",
    }

    keyword_claim = {
        "claim_id": "CL001",
        "evidence_id": "EVD001",
        "description": "NVIDIA expands infrastructure",
        "evidence_text": "NVIDIA expands infrastructure",
    }

    session.execute_read.side_effect = [
        [evidence],
        [entity_claim],
        [],  # multi-hop retrieval (bounded, empty for this single-entity case)
        {"EVD001": expanded},
        [keyword_claim],
    ]

    with patch(
        "retrieval.hybrid_retriever.extract_keywords",
        return_value=["infrastructure"]
    ):
        result = hybrid_retrieve(
            driver,
            MagicMock(),
            "How is NVIDIA expanding infrastructure?",
            entity_name="NVIDIA"
        )

    assert len(result["evidences"]) == 1
    assert result["evidences"][0]["evidence_id"] == "EVD001"
    assert "expanded_context" in result["evidences"][0]
    assert result["claims"]["CL001"]["retrieval_methods"] == ["entity", "keyword"]
    mock_rerank.assert_called_once()


@patch("retrieval.hybrid_retriever.rerank_evidence")
@patch("retrieval.hybrid_retriever.generate_embedding")
def test_hybrid_retrieve_without_entity(mock_embedding, mock_rerank):
    mock_embedding.return_value = [0.1, 0.2, 0.3]
    mock_rerank.side_effect = lambda client, query, evidences, limit: evidences[:limit]

    driver = MagicMock()
    session = driver.session.return_value.__enter__.return_value

    evidence = {
        "evidence_id": "EVD002",
        "text": "NVIDIA develops Blackwell GPUs",
        "score": 0.89
    }

    expanded = {
        "evidence_id": "EVD002",
        "evidence_text": "NVIDIA develops Blackwell GPUs",
        "claims": [],
        "sources": []
    }

    keyword_claim = {
        "claim_id": "CL003",
        "evidence_id": "EVD002",
        "description": "NVIDIA develops Blackwell GPUs",
        "evidence_text": "NVIDIA develops Blackwell GPUs",
    }

    session.execute_read.side_effect = [
        [evidence],
        {"EVD002": expanded},
        [keyword_claim]
    ]

    with patch(
        "retrieval.hybrid_retriever.extract_keywords",
        return_value=["blackwell"]
    ):
        result = hybrid_retrieve(
            driver,
            MagicMock(),
            "Tell me about Blackwell",
            entity_name=None
        )

    assert len(result["evidences"]) == 1
    assert result["evidences"][0]["evidence_id"] == "EVD002"
    assert "CL003" in result["claims"]
    mock_rerank.assert_called_once()


@patch("retrieval.hybrid_retriever.rerank_evidence")
@patch("retrieval.hybrid_retriever.generate_embedding")
def test_hybrid_retrieve_deduplicates_keyword_claims(mock_embedding, mock_rerank):
    mock_embedding.return_value = [0.1, 0.2, 0.3]
    mock_rerank.side_effect = lambda client, query, evidences, limit: evidences[:limit]

    driver = MagicMock()
    session = driver.session.return_value.__enter__.return_value

    claim = {
        "claim_id": "CL004",
        "evidence_id": "EVD004",
        "description": "NVIDIA expands AI infrastructure",
        "evidence_text": "NVIDIA expands AI infrastructure",
    }

    session.execute_read.side_effect = [
        [],
        [claim],
        [claim]
    ]

    with patch(
        "retrieval.hybrid_retriever.extract_keywords",
        return_value=["NVIDIA", "infrastructure"]
    ):
        result = hybrid_retrieve(
            driver,
            MagicMock(),
            "NVIDIA infrastructure",
            entity_name=None
        )

    assert len(result["claims"]) == 1
    assert result["claims"]["CL004"]["retrieval_methods"] == ["keyword"]
    # The claim is carried into the evidence pool exactly once (deduped by evidence_id).
    assert len(result["evidences"]) == 1
    assert result["evidences"][0]["evidence_id"] == "EVD004"
    mock_rerank.assert_called_once()


def test_hybrid_retrieve_uses_raised_default_limit():
    from retrieval.hybrid_retriever import hybrid_retrieve

    with patch(
        "retrieval.hybrid_retriever.generate_embedding", return_value=[0.1, 0.2, 0.3]
    ), patch(
        "retrieval.hybrid_retriever.rerank_evidence"
    ) as mock_rerank, patch(
        "retrieval.hybrid_retriever.extract_keywords", return_value=["nvidia"]
    ):
        driver = MagicMock()
        session = driver.session.return_value.__enter__.return_value
        session.execute_read.side_effect = [[], [], []]

        hybrid_retrieve(driver, MagicMock(), "NVIDIA infrastructure")

        # rerank_evidence is called with limit equal to the raised default (15).
        assert mock_rerank.call_args[0][3] == 15

