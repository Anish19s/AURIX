"""Regression tests for Stage 3I multi-entity retrieval and bounded multi-hop.

These use mocks (no live Neo4j) and assert the retrieval contract:
- multi-entity tasks retrieve per-entity evidence and dedupe by evidence_id
- candidate pools are entity-diverse under reranking
- multi-hop traversal only uses semantically valid relationship types
- traversal is bounded by hops/results
- evidence with entity attribution flows through to the returned records
"""
from unittest.mock import MagicMock, patch

from retrieval.graph_retriever import (
    VALID_MULTI_HOP_RELS,
    retrieve_claims_for_entities,
    retrieve_claims_for_entity,
    retrieve_claims_via_multi_hop,
)
from retrieval.hybrid_retriever import (
    MAX_MULTI_HOP_HOPS,
    MAX_MULTI_HOP_RESULTS,
    _dedupe_claims_by_evidence,
    _select_entity_diverse_candidates,
    hybrid_retrieve,
)


def _tx_capture(rows=None):
    """Return a fake tx whose run() captures the query and returns rows."""
    tx = MagicMock()
    captured = {}

    def run(query, **params):
        captured["query"] = query
        captured["params"] = params
        return MagicMock(data=lambda: list(rows or []))

    tx.run.side_effect = run
    tx.captured = captured
    return tx


def _claim(claim_id, description, evidence_id, entity_names, predicate="returns",
           evidence_text=None):
    return {
        "claim_id": claim_id,
        "description": description,
        "predicate": predicate,
        "evidence_id": evidence_id,
        "evidence_text": evidence_text if evidence_text is not None else description,
        "entity_names": list(entity_names),
        "retrieval_methods": [],
    }


def test_valid_multi_hop_relationships_exclude_invalid_types():
    """The traversal Cypher must include valid rels and exclude malformed ones."""
    tx = _tx_capture(rows=[])
    retrieve_claims_via_multi_hop(tx, ["NVIDIA"], max_hops=2, max_results=50)

    query = tx.captured["query"]
    hop_segment = query.split("(intermediate)")[0]
    # The variable-length hop pattern includes every valid relationship type
    # (pipe-separated alternatives) and is bounded by the configured hop count.
    assert "MATCH (entity)-[:" in hop_segment
    for rel in VALID_MULTI_HOP_RELS:
        assert rel in hop_segment, rel
    assert f"*1..{MAX_MULTI_HOP_HOPS}" in hop_segment
    # The hop pattern must not contain any excluded / malformed relationship type.
    for invalid in ("MADE", "INTO", "HEADQUATERED_IN", "WORKS_FOR"):
        assert invalid not in hop_segment, invalid


def test_multi_hop_bounded_by_hops_and_results():
    """Traversal uses the module constants for hops and result caps."""
    tx = _tx_capture(rows=[])
    retrieve_claims_via_multi_hop(tx, ["NVIDIA"])
    query = tx.captured["query"]
    assert f"*1..{MAX_MULTI_HOP_HOPS}" in query
    # max_results is bound as a parameter, not interpolated.
    assert tx.captured["params"]["max_results"] == MAX_MULTI_HOP_RESULTS


def test_multi_hop_requires_company_or_product_intermediate():
    """Multi-hop must land on a claim through a company/product node."""
    tx = _tx_capture(rows=[])
    retrieve_claims_via_multi_hop(tx, ["NVIDIA"])
    query = tx.captured["query"]
    assert "intermediate:company OR intermediate:product" in query


def test_retrieve_claims_for_entities_returns_entity_attribution():
    """Per-entity retrieval dedups by (claim_id, evidence_id) and keeps entity_names."""
    rows = [
        {
            "claim_id": "CL1",
            "evidence_id": "EV1",
            "description": "NVIDIA data center revenue grew",
            "entity_names": ["NVIDIA"],
        },
        {
            "claim_id": "CL1",
            "evidence_id": "EV1",
            "description": "NVIDIA data center revenue grew",
            "entity_names": ["AMD"],  # same evidence, other entity
        },
    ]
    tx = _tx_capture(rows=rows)
    result = retrieve_claims_for_entities(tx, ["NVIDIA", "AMD"])

    # The graph query itself returns both rows; the dedupe-by-evidence step is
    # exercised in hybrid_retrieve / _dedupe_claims_by_evidence. Here we assert
    # the query is a single multi-entity match (not a per-entity loop).
    query = tx.captured["query"]
    assert "IN $entity_names_lower" in query
    assert tx.captured["params"]["entity_names_lower"] == ["nvidia", "amd"]
    assert len(result) == 2  # raw rows returned; dedupe happens downstream


def test_dedupe_claims_by_evidence_merges_entity_attribution():
    """Evidence reachable from multiple entities appears once with all entities."""
    merged = {
        "CL1": _claim("CL1", "revenue grew", "EV1", ["NVIDIA"]),
        "CL1_dup": _claim("CL1", "revenue grew", "EV1", ["AMD"]),
        "CL2": _claim("CL2", "margin expanded", "EV2", ["NVIDIA"]),
    }
    deduped = _dedupe_claims_by_evidence(merged)

    # One entry per evidence_id: EV1 and EV2 -> 2 claims.
    assert len(deduped) == 2
    ev1 = [c for c in deduped.values() if c["evidence_id"] == "EV1"][0]
    assert set(ev1["entity_names"]) == {"NVIDIA", "AMD"}


def test_entity_diverse_candidates_round_robin():
    """Reranking candidate pool includes evidence from every entity."""
    claims = [
        _claim("CL1", "nvidia a", "EV1", ["NVIDIA"]),
        _claim("CL2", "nvidia b", "EV2", ["NVIDIA"]),
        _claim("CL3", "nvidia c", "EV3", ["NVIDIA"]),
        _claim("CL4", "amd a", "EV4", ["AMD"]),
        _claim("CL5", "amd b", "EV5", ["AMD"]),
        _claim("CL6", "google a", "EV6", ["Google"]),
    ]
    selected = _select_entity_diverse_candidates(claims, max_claim_slots=6)

    # Every entity represented.
    entities = {e for ev in selected for e in ev.get("entity_names", [])}
    assert {"NVIDIA", "AMD", "Google"} <= entities
    # No duplicates.
    assert len({ev["evidence_id"] for ev in selected}) == len(selected)


def test_entity_diverse_respects_slot_cap():
    claims = [
        _claim("CL1", "nvidia a", "EV1", ["NVIDIA"]),
        _claim("CL2", "nvidia b", "EV2", ["NVIDIA"]),
        _claim("CL3", "amd a", "EV3", ["AMD"]),
        _claim("CL4", "amd b", "EV4", ["AMD"]),
    ]
    selected = _select_entity_diverse_candidates(claims, max_claim_slots=2)
    assert len(selected) == 2
    # Still entity-diverse: at least one from each of the two entities.
    entities = {e for ev in selected for e in ev.get("entity_names", [])}
    assert entities == {"NVIDIA", "AMD"}


def _hybrid_setup(entity_names, entity_rows, multi_hop_rows, keyword_rows,
                  keyword_tokens, vector_evidence=None):
    """Build a hybrid_retrieve call with mocked Neo4j read order."""
    vector_evidence = vector_evidence or [
        {"evidence_id": "EVV1", "text": "vector result", "score": 0.9}
    ]
    expanded = {"EVV1": {"evidence_id": "EVV1", "claims": [], "sources": []}}

    driver = MagicMock()
    session = driver.session.return_value.__enter__.return_value
    # execute_read order: vector, entity(multi), multi_hop, expand, keyword...
    session.execute_read.side_effect = [
        vector_evidence,
        entity_rows,
        multi_hop_rows,
        expanded,
        keyword_rows,
    ]
    rerank_calls = {}

    def fake_rerank(client, query, candidates, limit):
        rerank_calls["candidates"] = candidates
        rerank_calls["query"] = query
        return candidates[:limit]

    return driver, session, rerank_calls, fake_rerank


@patch("retrieval.hybrid_retriever.rerank_evidence")
@patch("retrieval.hybrid_retriever.generate_embedding")
def test_multi_entity_uses_entity_query_not_single(mock_embedding, mock_rerank):
    mock_embedding.return_value = [0.1, 0.2, 0.3]
    mock_rerank.side_effect = lambda client, q, evs, lim: evs[:lim]

    driver = MagicMock()
    session = driver.session.return_value.__enter__.return_value
    entity_rows = [
        _claim("CL1", "NVIDIA data center revenue grew", "EV1", ["NVIDIA"]),
        _claim("CL2", "AMD data center revenue grew", "EV2", ["AMD"]),
    ]
    multi_hop_rows = []
    keyword_rows = []
    vector_evidence = [{"evidence_id": "EVV1", "text": "vector", "score": 0.9}]
    expanded = {"EVV1": {"evidence_id": "EVV1", "claims": [], "sources": []}}

    session.execute_read.side_effect = [
        vector_evidence,        # vector
        entity_rows,            # retrieve_claims_for_entities
        multi_hop_rows,         # retrieve_claims_via_multi_hop
        expanded,               # expand_evidence_contexts_batch
        keyword_rows,           # retrieve_claims_by_keyword (one token)
    ]

    with patch("retrieval.hybrid_retriever.extract_keywords",
               return_value=["revenue"]):
        result = hybrid_retrieve(
            driver, MagicMock(), "data center revenue comparison",
            entity_names=["NVIDIA", "AMD"],
        )

    # The entity retrieval used the multi-entity query (two params), and the
    # single-entity fast path was NOT used.
    calls = session.execute_read.call_args_list
    # calls[1] is the entity claims retrieval (positional fn + names).
    assert calls[1].args[0] is retrieve_claims_for_entities
    assert list(calls[1].args[1]) == ["NVIDIA", "AMD"]
    # The single-entity fast path must not have been used.
    assert calls[1].args[0] is not retrieve_claims_for_entity

    # Both entities' evidence is represented in the returned candidates.
    result_ids = {e["evidence_id"] for e in result["evidences"]}
    assert "EV1" in result_ids and "EV2" in result_ids


@patch("retrieval.hybrid_retriever.rerank_evidence")
@patch("retrieval.hybrid_retriever.generate_embedding")
def test_evidence_reaches_synthesis_with_entity_attribution(mock_embedding, mock_rerank):
    """Entity/entity evidence flows through hybrid_retrieve with entity_names."""
    mock_embedding.return_value = [0.1, 0.2, 0.3]
    mock_rerank.side_effect = lambda client, q, evs, lim: evs[:lim]

    driver = MagicMock()
    session = driver.session.return_value.__enter__.return_value
    entity_rows = [
        _claim("CL1", "NVIDIA data center revenue grew", "EV1", ["NVIDIA"]),
        _claim("CL2", "AMD data center revenue grew", "EV2", ["AMD"]),
    ]
    session.execute_read.side_effect = [
        [{"evidence_id": "EVV1", "text": "vector", "score": 0.9}],
        entity_rows,
        [],
        {"EVV1": {"evidence_id": "EVV1", "claims": [], "sources": []}},
        [],
    ]

    with patch("retrieval.hybrid_retriever.extract_keywords",
               return_value=["revenue"]):
        result = hybrid_retrieve(
            driver, MagicMock(), "data center revenue comparison",
            entity_names=["NVIDIA", "AMD"],
        )

    # Evidence records carry entity attribution (from merged claims) and are
    # returned in result["evidences"] so synthesis can cite them.
    assert result["evidences"], "expected evidence records"
    any_entity_attr = any(e.get("entity_names") for e in result["evidences"])
    assert any_entity_attr, "expected at least one evidence with entity_names"
    # Claims keyed by claim_id retain entity attribution for downstream use.
    assert "CL1" in result["claims"]
    assert set(result["claims"]["CL1"]["entity_names"]) == {"NVIDIA"}


@patch("retrieval.hybrid_retriever.rerank_evidence")
@patch("retrieval.hybrid_retriever.generate_embedding")
def test_single_entity_uses_fast_path(mock_embedding, mock_rerank):
    """Single-entity tasks still use the original single-entity query."""
    mock_embedding.return_value = [0.1, 0.2, 0.3]
    mock_rerank.side_effect = lambda client, q, evs, lim: evs[:lim]

    driver = MagicMock()
    session = driver.session.return_value.__enter__.return_value
    session.execute_read.side_effect = [
        [{"evidence_id": "EVV1", "text": "vector", "score": 0.9}],
        [_claim("CL1", "NVIDIA revenue grew", "EV1", ["NVIDIA"])],
        [],
        {"EVV1": {"evidence_id": "EVV1", "claims": [], "sources": []}},
        [],
    ]
    with patch("retrieval.hybrid_retriever.extract_keywords", return_value=["revenue"]):
        result = hybrid_retrieve(driver, MagicMock(), "NVIDIA revenue",
                                entity_name="NVIDIA")

    entity_call = session.execute_read.call_args_list[1]
    # Fast path passes the entity name positionally to retrieve_claims_for_entity.
    assert entity_call.args[0] is retrieve_claims_for_entity
    assert entity_call.args[1] == "NVIDIA"
    assert entity_call.args[0] is not retrieve_claims_for_entities
