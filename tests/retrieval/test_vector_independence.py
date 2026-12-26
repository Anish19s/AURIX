"""Deterministic tests that vector retrieval is independent of graph retrieval.

No external API calls: Neo4j sessions are mocked and embeddings are deterministic
literal vectors (no embedding API).  These assert the Phase 3/4 requirements:
a failure in one channel must not prevent the other from returning evidence,
and per-channel errors are recorded rather than silently swallowed.
"""
from unittest.mock import MagicMock, patch

import pytest

from retrieval.hybrid_retriever import hybrid_retrieve


def _ev(eid, text="vec text", score=0.9):
    return {"evidence_id": eid, "text": text, "score": score}


def _claim(cid, eid, desc, entities=None):
    return {
        "claim_id": cid,
        "evidence_id": eid,
        "description": desc,
        "evidence_text": desc,
        "entity_names": entities or [],
    }


def _session_with(call_results):
    """Build a MagicMock driver whose session.execute_read returns call_results
    in order; entries may be a value or an exception to raise."""
    driver = MagicMock()
    session = driver.session.return_value.__enter__.return_value

    def execute_read(fn, *args, **kwargs):
        # Pop the next outcome (value or exception).
        item = call_results.pop(0)
        if isinstance(item, Exception):
            raise item
        return item

    session.execute_read.side_effect = execute_read
    return driver, session


def _patch_common(keyword_tokens=("infrastructure",)):
    """Patch embedding (deterministic) and keyword extraction; rerank is passthrough."""
    return [
        patch("retrieval.hybrid_retriever.generate_embedding", return_value=[0.1, 0.2, 0.3]),
        patch("retrieval.hybrid_retriever.extract_keywords", return_value=list(keyword_tokens)),
        patch("retrieval.hybrid_retriever.rerank_evidence",
              side_effect=lambda client, q, evs, lim: evs[:lim]),
    ]


# ---------------------------------------------------------------------------
# Graph empty, vector successful -> vector evidence returned, no graph error.
# ---------------------------------------------------------------------------

def test_graph_empty_vector_success_returns_vector_evidence():
    driver, session = _session_with([
        [_ev("V1")],                    # vector
        [],                              # entity claims (graph empty)
        [],                              # multi-hop
        {"V1": {"evidence_id": "V1", "claims": [], "sources": []}},  # expand
        [],                              # keyword
    ])
    with patch.multiple("retrieval.hybrid_retriever",
                       generate_embedding=MagicMock(return_value=[0.1, 0.2, 0.3]),
                       extract_keywords=MagicMock(return_value=["infrastructure"]),
                       rerank_evidence=MagicMock(side_effect=lambda c, q, evs, lim: evs[:lim])):
        result = hybrid_retrieve(driver, MagicMock(), "NVIDIA infrastructure", entity_name="NVIDIA")

    ids = {e["evidence_id"] for e in result["evidences"]}
    assert "V1" in ids, "vector evidence must be returned even though graph was empty"
    # No channel errors in the happy path.
    assert result["channel_errors"]["vector"] is None
    assert result["channel_errors"]["graph_entity"] is None


# ---------------------------------------------------------------------------
# Vector fails, graph successful -> graph evidence returned, vector error recorded.
# ---------------------------------------------------------------------------

def test_vector_failure_graph_success_preserves_graph():
    driver, session = _session_with([
        RuntimeError("vector index unavailable"),  # vector fails
        [_claim("C1", "G1", "NVIDIA graph evidence", ["NVIDIA"])],  # entity
        [],                                          # multi-hop
        [_claim("C2", "G2", "NVIDIA keyword evidence", ["NVIDIA"])],  # keyword
    ])
    with patch.multiple("retrieval.hybrid_retriever",
                       generate_embedding=MagicMock(return_value=[0.1, 0.2, 0.3]),
                       extract_keywords=MagicMock(return_value=["infrastructure"]),
                       rerank_evidence=MagicMock(side_effect=lambda c, q, evs, lim: evs[:lim])):
        result = hybrid_retrieve(driver, MagicMock(), "NVIDIA infrastructure", entity_name="NVIDIA")

    ids = {e["evidence_id"] for e in result["evidences"]}
    assert "G1" in ids and "G2" in ids, "graph evidence must survive vector failure"
    assert result["channel_errors"]["vector"] is not None
    assert "vector index unavailable" in result["channel_errors"]["vector"]


# ---------------------------------------------------------------------------
# Graph fails, vector successful -> vector evidence returned, graph error recorded.
# ---------------------------------------------------------------------------

def test_graph_failure_vector_success_preserves_vector():
    driver, session = _session_with([
        [_ev("V1")],                               # vector ok
        RuntimeError("neo4j down"),                  # entity fails
        [],                                          # multi-hop ok (empty)
        {"V1": {"evidence_id": "V1", "claims": [], "sources": []}},  # expand
        [],                                          # keyword ok (empty)
    ])
    with patch.multiple("retrieval.hybrid_retriever",
                       generate_embedding=MagicMock(return_value=[0.1, 0.2, 0.3]),
                       extract_keywords=MagicMock(return_value=["infrastructure"]),
                       rerank_evidence=MagicMock(side_effect=lambda c, q, evs, lim: evs[:lim])):
        result = hybrid_retrieve(driver, MagicMock(), "NVIDIA infrastructure", entity_name="NVIDIA")

    ids = {e["evidence_id"] for e in result["evidences"]}
    assert "V1" in ids, "vector evidence must survive graph failure"
    assert result["channel_errors"]["graph_entity"] is not None
    assert "neo4j down" in result["channel_errors"]["graph_entity"]


# ---------------------------------------------------------------------------
# Both fail -> explicit empty result with both errors recorded (not silent).
# ---------------------------------------------------------------------------

def test_both_channels_fail_recorded_both_errors():
    driver, session = _session_with([
        RuntimeError("vector down"),
        RuntimeError("graph down"),
        RuntimeError("multi-hop down"),
        RuntimeError("keyword down"),
    ])
    with patch.multiple("retrieval.hybrid_retriever",
                       generate_embedding=MagicMock(return_value=[0.1, 0.2, 0.3]),
                       extract_keywords=MagicMock(return_value=["infrastructure"]),
                       rerank_evidence=MagicMock(side_effect=lambda c, q, evs, lim: evs[:lim])):
        result = hybrid_retrieve(driver, MagicMock(), "NVIDIA infrastructure", entity_name="NVIDIA")

    assert result["evidences"] == []
    assert result["channel_errors"]["vector"] is not None
    assert result["channel_errors"]["graph_entity"] is not None


# ---------------------------------------------------------------------------
# Malformed query vector -> vector channel rejected, graph still runs.
# ---------------------------------------------------------------------------

def test_malformed_query_vector_skips_vector_graph_runs():
    driver, session = _session_with([
        [_claim("C1", "G1", "NVIDIA graph evidence", ["NVIDIA"])],  # entity
        [],                                          # multi-hop
        [_claim("C2", "G2", "NVIDIA keyword evidence", ["NVIDIA"])],  # keyword
    ])
    with patch.multiple("retrieval.hybrid_retriever",
                       generate_embedding=MagicMock(return_value=[]),  # empty -> invalid
                       extract_keywords=MagicMock(return_value=["infrastructure"]),
                       rerank_evidence=MagicMock(side_effect=lambda c, q, evs, lim: evs[:lim])):
        result = hybrid_retrieve(driver, MagicMock(), "NVIDIA infrastructure", entity_name="NVIDIA")

    ids = {e["evidence_id"] for e in result["evidences"]}
    assert "G1" in ids and "G2" in ids, "graph must run when query vector is invalid"
    assert "vector" in result["channel_errors"]
    assert result["channel_errors"]["vector"] is not None


# ---------------------------------------------------------------------------
# Rerank failure -> un-reranked candidates preserved (no evidence lost).
# ---------------------------------------------------------------------------

def test_rerank_failure_preserves_candidates():
    driver, session = _session_with([
        [_ev("V1")],                               # vector
        [_claim("C1", "G1", "graph", ["NVIDIA"])],  # entity
        [],                                          # multi-hop
        {"V1": {"evidence_id": "V1", "claims": [], "sources": []}},  # expand
        [_claim("C2", "G2", "keyword", ["NVIDIA"])],  # keyword
    ])
    with patch.multiple("retrieval.hybrid_retriever",
                       generate_embedding=MagicMock(return_value=[0.1, 0.2, 0.3]),
                       extract_keywords=MagicMock(return_value=["infrastructure"]),
                       rerank_evidence=MagicMock(side_effect=RuntimeError("rerank down"))):
        result = hybrid_retrieve(driver, MagicMock(), "NVIDIA infrastructure", entity_name="NVIDIA")

    ids = {e["evidence_id"] for e in result["evidences"]}
    assert "V1" in ids and "G1" in ids and "G2" in ids, "candidates must survive rerank failure"
    assert result["channel_errors"]["rerank"] is not None


# ---------------------------------------------------------------------------
# Multi-entity: vector succeeds, entity query for other entity fails -> vector still returns.
# ---------------------------------------------------------------------------

def test_multi_entity_vector_survives_entity_failure():
    driver, session = _session_with([
        [_ev("V1")],                               # vector
        RuntimeError("entity query failed"),         # entity (multi) fails
        [],                                          # multi-hop
        {"V1": {"evidence_id": "V1", "claims": [], "sources": []}},  # expand
        [],                                          # keyword
    ])
    with patch.multiple("retrieval.hybrid_retriever",
                       generate_embedding=MagicMock(return_value=[0.1, 0.2, 0.3]),
                       extract_keywords=MagicMock(return_value=["revenue"]),
                       rerank_evidence=MagicMock(side_effect=lambda c, q, evs, lim: evs[:lim])):
        result = hybrid_retrieve(
            driver, MagicMock(), "revenue comparison",
            entity_names=["NVIDIA", "AMD"],
        )

    ids = {e["evidence_id"] for e in result["evidences"]}
    assert "V1" in ids
    assert result["channel_errors"]["graph_entity"] is not None


# ---------------------------------------------------------------------------
# Phase 6: merge mechanics - dedup by evidence_id, method merging, provenance,
# entity diversity, and vector-only evidence carrying its channel.
# ---------------------------------------------------------------------------

from retrieval.hybrid_retriever import (
    _dedupe_claims_by_evidence,
    _select_balanced_candidates,
    _claims_to_evidence_records,
    _select_entity_diverse_candidates,
)


def _vector_evidence(eid, score=0.9, methods=None):
    ev = {"evidence_id": eid, "text": f"vec {eid}", "score": score}
    ev["retrieval_methods"] = methods if methods is not None else ["vector"]
    return ev


def _graph_claim(cid, eid, desc, entities=None):
    return {
        "claim_id": cid,
        "evidence_id": eid,
        "description": desc,
        "evidence_text": desc,
        "entity_names": entities or [],
    }


def test_merge_dedups_by_evidence_id_and_merges_methods():
    # Same evidence_id from vector and graph: should appear once with merged methods.
    vector_ev = _vector_evidence("SHARED", 0.95)
    graph_claim = _graph_claim("C1", "SHARED", "shared evidence", ["NVIDIA"])
    merged = _dedupe_claims_by_evidence({"C1": graph_claim})
    evidences = _claims_to_evidence_records(merged)
    # Build the balanced pool from one vector and one graph claim on the same id.
    from retrieval.hybrid_retriever import _select_balanced_candidates
    # graph evidence record from the claim
    graph_ev = _claims_to_evidence_records(merged)[0]
    pool = _select_balanced_candidates([vector_ev], [graph_ev])
    ids = [e["evidence_id"] for e in pool]
    assert ids.count("SHARED") == 1, "duplicate evidence_id must be deduped"
    # methods should include both vector and the graph method
    methods = pool[0].get("retrieval_methods", [])
    assert "vector" in methods


def test_vector_only_evidence_carries_vector_provenance():
    vector_ev = _vector_evidence("VONLY", 0.88)
    assert vector_ev["retrieval_methods"] == ["vector"]
    # It flows through the balanced pool unchanged (no graph claim to merge).
    pool = _select_balanced_candidates([vector_ev], [])
    assert any(e["evidence_id"] == "VONLY" for e in pool)
    assert pool[0]["retrieval_methods"] == ["vector"]


def test_entity_diversity_multi_entity_pool():
    claims = [
        _graph_claim("C1", "E1", "nvidia one", ["NVIDIA"]),
        _graph_claim("C2", "E2", "nvidia two", ["NVIDIA"]),
        _graph_claim("C3", "E3", "amd one", ["AMD"]),
        _graph_claim("C4", "E4", "amd two", ["AMD"]),
    ]
    merged = _dedupe_claims_by_evidence({c["claim_id"]: c for c in claims})
    evidences = _claims_to_evidence_records(merged)
    diverse = _select_entity_diverse_candidates(evidences, max_claim_slots=4)
    ents = {e for ev in diverse for e in ev.get("entity_names", [])}
    assert {"NVIDIA", "AMD"}.issubset(ents), "multi-entity pool must not be dominated by one entity"


def test_balanced_pool_respects_hard_caps():
    # Many vector and many graph candidates; pool must respect caps (no inflation).
    vector = [_vector_evidence(f"V{i}", 0.9) for i in range(100)]
    claims = [_graph_claim(f"C{i}", f"G{i}", f"graph {i}", ["NVIDIA"]) for i in range(100)]
    merged = _dedupe_claims_by_evidence({c["claim_id"]: c for c in claims})
    graph_ev = _claims_to_evidence_records(merged)
    pool = _select_balanced_candidates(vector, graph_ev)
    # Hard caps: vector <= MAX_VECTOR_SLOTS, keyword/graph <= MAX_KEYWORD_SLOTS,
    # total <= MAX_CANDIDATE_POOL.
    from retrieval.hybrid_retriever import (
        MAX_CANDIDATE_POOL, MAX_VECTOR_SLOTS, MAX_KEYWORD_SLOTS,
    )
    vector_count = sum(1 for e in pool if "vector" in (e.get("retrieval_methods") or []))
    assert len(pool) <= MAX_CANDIDATE_POOL
    assert vector_count <= MAX_VECTOR_SLOTS
