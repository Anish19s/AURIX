
from unittest.mock import MagicMock, patch

from retrieval.hybrid_retriever import hybrid_retrieve


@patch("retrieval.hybrid_retriever.generate_embedding")
def test_hybrid_retrieve(mock_embedding):
    mock_embedding.return_value = [0.1, 0.2, 0.3]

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
        "description": "NVIDIA expands infrastructure"
    }

    keyword_claim = {
        "claim_id": "CL001",
        "description": "NVIDIA expands infrastructure"
    }

    session.execute_read.side_effect = [
        [evidence],       # vector retrieval
        [entity_claim],   # entity retrieval
        expanded,         # graph expansion
        [keyword_claim],  # keyword retrieval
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

    assert len(result["claims"]) == 1

    assert result["claims"]["CL001"]["retrieval_methods"] == [
        "entity",
        "keyword"
    ]
    assert result["evidences"]["EVD001"]["retrieval_methods"] == ["vector"]



@patch("retrieval.hybrid_retriever.generate_embedding")
def test_hybrid_retrieve_without_entity(mock_embedding):
    mock_embedding.return_value = [0.1, 0.2, 0.3]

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
        "description": "NVIDIA develops Blackwell GPUs"
    }

    session.execute_read.side_effect = [
        [evidence],       # vector retrieval
        expanded,         # graph expansion
        [keyword_claim]   # keyword retrieval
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

    assert "EVD002" in result["evidences"]
    assert "CL003" in result["claims"]
    assert result["claims"]["CL003"]["retrieval_methods"] == ["keyword"]

@patch("retrieval.hybrid_retriever.generate_embedding")
def test_hybrid_retrieve_deduplicates_keyword_claims(mock_embedding):
    mock_embedding.return_value = [0.1, 0.2, 0.3]

    driver = MagicMock()
    session = driver.session.return_value.__enter__.return_value

    claim = {
        "claim_id": "CL004",
        "description": "NVIDIA expands AI infrastructure"
    }

    session.execute_read.side_effect = [
        [],          # vector retrieval
        [claim],     # keyword: NVIDIA
        [claim]      # keyword: infrastructure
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
    assert "CL004" in result["claims"]
    assert result["claims"]["CL004"]["retrieval_methods"] == ["keyword"]
    assert result["evidences"] == {}