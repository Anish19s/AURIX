
import logging
from unittest.mock import MagicMock, patch

from retrieval.hybrid_retriever import hybrid_retrieve
from retrieval.hybrid_retriever import evidence_channels as retrieval_hybrid_evidence_channels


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


@patch("retrieval.hybrid_retriever.rerank_evidence")
@patch("retrieval.hybrid_retriever.generate_embedding")
def test_hybrid_retrieve_all_channels_dedupe_and_provenance(mock_embedding, mock_rerank):
    mock_embedding.return_value = [0.1, 0.2, 0.3]
    mock_rerank.side_effect = lambda client, query, evidences, limit: evidences[:limit]

    driver = MagicMock()
    session = driver.session.return_value.__enter__.return_value

    vector_evidence = {
        "evidence_id": "EVD1",
        "text": "NVIDIA expands AI infrastructure",
        "score": 0.91,
    }
    entity_claim = {
        "claim_id": "CL1",
        "evidence_id": "EVD2",
        "description": "NVIDIA expands infrastructure",
        "evidence_text": "NVIDIA expands infrastructure",
        "subject": "NVIDIA",
    }
    multi_hop_claim = {
        "claim_id": "CL2",
        "evidence_id": "EVD2",
        "description": "NVIDIA expands infrastructure",
        "evidence_text": "NVIDIA expands infrastructure",
    }
    keyword_claim = {
        "claim_id": "CL3",
        "evidence_id": "EVD3",
        "description": "NVIDIA invests in AI",
        "evidence_text": "NVIDIA invests in AI",
    }

    session.execute_read.side_effect = [
        [vector_evidence],
        [entity_claim],
        [multi_hop_claim],
        {"EVD1": {"evidence_id": "EVD1", "claims": [], "sources": []},
         "EVD2": {"evidence_id": "EVD2", "claims": [], "sources": []}},
        [keyword_claim],
    ]

    with patch(
        "retrieval.hybrid_retriever.extract_keywords",
        return_value=["infrastructure"],
    ):
        result = hybrid_retrieve(
            driver,
            MagicMock(),
            "How is NVIDIA expanding infrastructure?",
            entity_name="NVIDIA",
        )

    assert result["channel_errors"].get("graph_keyword") is None
    by_id = {e["evidence_id"]: e for e in result["evidences"]}
    assert set(by_id) == {"EVD1", "EVD2", "EVD3"}
    assert len(result["evidences"]) == 3
    assert by_id["EVD1"]["retrieval_methods"] == ["vector"]
    assert {"entity", "multi_hop"} <= set(by_id["EVD2"]["retrieval_methods"])
    assert "keyword" in by_id["EVD3"]["retrieval_methods"]
    assert {"CL1", "CL3"} <= set(result["claims"])
    assert "keyword" in result["claims"]["CL3"]["retrieval_methods"]
    assert "entity" in result["claims"]["CL1"]["retrieval_methods"]
    assert "multi_hop" in result["claims"]["CL1"]["retrieval_methods"]
    assert result["claims"]["CL1"]["evidence_id"] == "EVD2"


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



class _ClosingSession:
    def __init__(self):
        self.closed = False

    def execute_read(self, fn, *args, **kwargs):
        if self.closed:
            raise RuntimeError("Session closed")
        return fn(self, *args, **kwargs)

    def run(self, query, **params):
        keyword = params.get("keyword", "")
        row = {
            "source_title": "Test Source",
            "source_url": "https://example.com",
            "claim_id": "CLKEY",
            "description": "NVIDIA expands infrastructure",
            "subject": "NVIDIA",
            "object": "infrastructure",
            "evidence_text": "NVIDIA expands infrastructure",
            "page_number": 1,
            "predicate": "expands",
            "evidence_id": "EVDKEY",
        }
        if keyword == "infrastructure":
            return _Result([row])
        return _Result([])


class _Result:
    def __init__(self, rows):
        self._rows = rows

    def data(self):
        return self._rows


class _ClosingSessionCtx:
    def __init__(self, session):
        self.session = session

    def __enter__(self):
        return self.session

    def __exit__(self, *exc):
        self.session.closed = True
        return False


class _ClosingDriver:
    def __init__(self, session):
        self._session = session

    def session(self):
        return _ClosingSessionCtx(self._session)


@patch("retrieval.hybrid_retriever.rerank_evidence")
@patch("retrieval.hybrid_retriever.generate_embedding")
def test_hybrid_retrieve_keyword_uses_open_session(mock_embedding, mock_rerank):
    # Vector skipped by making embedding fail; entity/multi-hop skipped by no
    # names. Only keyword retrieval exercises the session lifecycle.
    mock_embedding.side_effect = RuntimeError("embedding unavailable")
    mock_rerank.side_effect = lambda client, query, evidences, limit: evidences[:limit]

    session = _ClosingSession()
    driver = _ClosingDriver(session)

    with patch(
        "retrieval.hybrid_retriever.extract_keywords",
        return_value=["infrastructure"],
    ):
        result = hybrid_retrieve(
            driver, MagicMock(), "How is NVIDIA expanding infrastructure?"
        )

    assert result["channel_errors"].get("graph_keyword") is None
    assert "CLKEY" in result["claims"]


@patch("retrieval.hybrid_retriever.rerank_evidence")
@patch("retrieval.hybrid_retriever.generate_embedding")
def test_hybrid_retrieve_logs_channel_execution_and_ids(mock_embedding, mock_rerank, caplog):
    mock_embedding.return_value = [0.1, 0.2, 0.3]
    mock_rerank.side_effect = lambda client, query, evidences, limit: evidences[:limit]

    driver = MagicMock()
    session = driver.session.return_value.__enter__.return_value

    vector_evidence = {"evidence_id": "EVD1", "text": "NVIDIA expands AI infrastructure", "score": 0.91}
    entity_claim = {
        "claim_id": "CL1", "evidence_id": "EVD2",
        "description": "NVIDIA expands infrastructure", "evidence_text": "NVIDIA expands infrastructure",
        "subject": "NVIDIA",
    }
    multi_hop_claim = {
        "claim_id": "CL2", "evidence_id": "EVD2",
        "description": "NVIDIA expands infrastructure", "evidence_text": "NVIDIA expands infrastructure",
    }
    expanded_map = {
        "EVD1": {"evidence_id": "EVD1", "claims": [], "sources": []},
        "EVD2": {"evidence_id": "EVD2", "claims": [], "sources": []},
    }
    keyword_claim = {
        "claim_id": "CL3", "evidence_id": "EVD3",
        "description": "NVIDIA invests in AI", "evidence_text": "NVIDIA invests in AI",
    }

    session.execute_read.side_effect = [
        [vector_evidence],
        [entity_claim],
        [multi_hop_claim],
        expanded_map,
        [keyword_claim],
    ]

    with caplog.at_level(logging.INFO, logger="retrieval.hybrid_retriever"), patch(
        "retrieval.hybrid_retriever.extract_keywords", return_value=["infrastructure"]
    ):
        result = hybrid_retrieve(
            driver, MagicMock(), "How is NVIDIA expanding infrastructure?", entity_name="NVIDIA"
        )

    assert result["channel_errors"].get("graph_keyword") is None
    assert "vector_retrieve_returned" in caplog.text
    assert "EVD1" in caplog.text
    assert "graph_retrieve entity_invoked" in caplog.text
    assert "graph_retrieve keyword_invoked keyword=infrastructure" in caplog.text
    assert "graph_retrieve keyword_returned keyword=infrastructure" in caplog.text
    assert "hybrid_retrieve summary" in caplog.text


def test_evidence_channels_classifies_graph_methods():
    # Graph-derived evidence carries entity/multi_hop/keyword, never "graph".
    assert retrieval_hybrid_evidence_channels({"retrieval_methods": ["entity"]}) == {"graph"}
    assert retrieval_hybrid_evidence_channels({"retrieval_methods": ["multi_hop"]}) == {"graph"}
    assert retrieval_hybrid_evidence_channels({"retrieval_methods": ["keyword"]}) == {"graph"}
    assert retrieval_hybrid_evidence_channels({"retrieval_methods": ["entity", "multi_hop"]}) == {"graph"}
    # Vector stays vector; multi-channel merges both.
    assert retrieval_hybrid_evidence_channels({"retrieval_methods": ["vector"]}) == {"vector"}
    assert retrieval_hybrid_evidence_channels({"retrieval_methods": ["entity", "vector"]}) == {"graph", "vector"}
    # Unknown/empty methods yield no channel.
    assert retrieval_hybrid_evidence_channels({"retrieval_methods": ["tavily"]}) == {"web"}
    assert retrieval_hybrid_evidence_channels({}) == set()
    assert retrieval_hybrid_evidence_channels({"retrieval_methods": []}) == set()


@patch("retrieval.hybrid_retriever.rerank_evidence")
@patch("retrieval.hybrid_retriever.generate_embedding")
def test_hybrid_breakdown_classifies_graph_evidence_as_graph(mock_embedding, mock_rerank):
    mock_embedding.return_value = [0.1, 0.2, 0.3]
    mock_rerank.side_effect = lambda client, query, evidences, limit: evidences[:limit]

    driver = MagicMock()
    session = driver.session.return_value.__enter__.return_value

    vector_evidence = {"evidence_id": "EVDV1", "text": "NVIDIA vector hit", "score": 0.9}
    entity_claim = {
        "claim_id": "CL1", "evidence_id": "EVDG1",
        "description": "NVIDIA expands infrastructure", "evidence_text": "NVIDIA expands infrastructure",
        "subject": "NVIDIA", "retrieval_methods": ["entity"],
    }
    keyword_claim = {
        "claim_id": "CL2", "evidence_id": "EVDG2",
        "description": "NVIDIA invests in AI", "evidence_text": "NVIDIA invests in AI",
        "retrieval_methods": ["keyword"],
    }

    # All five execute_read calls occur (vector non-empty => expand runs).
    session.execute_read.side_effect = [
        [vector_evidence],   # vector
        [entity_claim],      # entity
        [],                  # multi-hop
        {},                  # expand
        [keyword_claim],     # keyword
    ]

    with patch(
        "retrieval.hybrid_retriever.extract_keywords", return_value=["infrastructure"]
    ):
        result = hybrid_retrieve(
            driver, MagicMock(), "How is NVIDIA expanding infrastructure?", entity_name="NVIDIA"
        )

    assert result["channel_errors"].get("graph_keyword") is None
    by_id = {e["evidence_id"]: e for e in result["evidences"]}
    assert set(by_id) == {"EVDV1", "EVDG1", "EVDG2"}
    assert "graph" in retrieval_hybrid_evidence_channels(by_id["EVDG1"])
    assert "graph" in retrieval_hybrid_evidence_channels(by_id["EVDG2"])
    assert "vector" in retrieval_hybrid_evidence_channels(by_id["EVDV1"])
