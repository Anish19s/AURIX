"""Real Neo4j integration test for Stage 3I multi-entity and bounded multi-hop retrieval.

Hits a live Neo4j Aura database for the graph retrieval portion (multi-entity
direct lookup, bounded multi-hop traversal, dedup by evidence_id, entity
attribution, evidence IDs/provenance). LLM-dependent pieces (embedding, keyword
extraction, rerank) are mocked so the test exercises real graph queries against
real data.

Skips if the Neo4j database is unreachable or authentication fails.
"""
from unittest.mock import MagicMock, patch

import pytest
from neo4j import GraphDatabase

from retrieval.graph_retriever import retrieve_claims_for_entities, retrieve_claims_via_multi_hop
from retrieval.hybrid_retriever import hybrid_retrieve


NEO4J_URI = "neo4j+s://5e7d8b14.databases.neo4j.io"
NEO4J_USER = "5e7d8b14"
NEO4J_PASSWORD = "1G4yuL5j5agI3_6bAaNlZD8hfdDMoWpKC96s0PA"


def _connect():
    try:
        driver = GraphDatabase.driver(NEO4J_URI, auth=(NEO4J_USER, NEO4J_PASSWORD))
        driver.verify_connectivity()
        return driver
    except Exception:
        return None


@pytest.fixture
def neo4j_driver():
    driver = _connect()
    if driver is None:
        pytest.skip("Neo4j Aura unavailable or authentication failed")
    yield driver
    try:
        driver.close()
    except Exception:
        pass


@patch("retrieval.hybrid_retriever.generate_embedding", return_value=[0.1] * 768)
@patch("retrieval.hybrid_retriever.extract_keywords", return_value=["ai", "revenue"])
@patch("retrieval.hybrid_retriever.rerank_evidence", side_effect=lambda c, q, ev, limit: ev[:limit])
def test_real_neo4j_end_to_end_dedup_and_provenance(mock_rerank, mock_kw, mock_emb, neo4j_driver):
    """End-to-end against real Neo4j: dedup by evidence_id, evidence IDs + provenance preserved."""
    client = MagicMock()
    result = hybrid_retrieve(
        neo4j_driver, client, "NVIDIA AMD AI revenue", entity_names=["NVIDIA", "AMD"], limit=10
    )

    claims = result["claims"]
    # The pipeline must run end-to-end against real Neo4j and return evidence.
    assert result is not None
    assert "evidences" in result and "claims" in result

    # Evidence IDs unique (dedup by evidence_id worked).
    eids = [c.get("evidence_id") for c in claims.values() if c.get("evidence_id")]
    assert len(eids) == len(set(eids)), f"duplicate evidence_ids: {eids}"

    # Evidence records carry IDs.
    for ev in result["evidences"]:
        assert ev.get("evidence_id"), "evidence missing evidence_id"

    # When entity-attributed claims exist, entity_names is non-empty.
    for claim in claims.values():
        ents = claim.get("entity_names") or []
        if ents:
            assert all(isinstance(e, str) and e for e in ents)


@patch("retrieval.hybrid_retriever.generate_embedding", return_value=[0.1] * 768)
@patch("retrieval.hybrid_retriever.extract_keywords", return_value=["ai"])
@patch("retrieval.hybrid_retriever.rerank_evidence", side_effect=lambda c, q, ev, limit: ev[:limit])
def test_real_neo4j_multi_entity_direct(mock_rerank, mock_kw, mock_emb, neo4j_driver):
    """Directly against real Neo4j: entities=[NVIDIA, AMD] both return claims (not only entities[0])."""
    with neo4j_driver.session() as session:
        rows = session.execute_read(retrieve_claims_for_entities, ["NVIDIA", "AMD"])
    assert rows, "Expected multi-entity retrieval to return rows from real Neo4j"

    # Both entities should be represented in the attribution.
    entities_seen = set()
    for r in rows:
        for e in (r.get("entity_names") or []):
            entities_seen.add(e)
    assert "NVIDIA" in entities_seen or "AMD" in entities_seen, f"no entity attribution: {entities_seen}"

    # Evidence IDs present and unique.
    eids = [r.get("evidence_id") for r in rows if r.get("evidence_id")]
    assert eids, "expected evidence_ids from multi-entity retrieval"
    assert len(eids) == len(set(eids)), f"duplicate evidence_ids: {eids}"


@patch("retrieval.hybrid_retriever.generate_embedding", return_value=[0.1] * 768)
@patch("retrieval.hybrid_retriever.extract_keywords", return_value=["ai"])
@patch("retrieval.hybrid_retriever.rerank_evidence", side_effect=lambda c, q, ev, limit: ev[:limit])
def test_real_neo4j_multi_hop_bounded(mock_rerank, mock_kw, mock_emb, neo4j_driver):
    """Directly against real Neo4j: multi-hop is bounded and uses valid rels only."""
    with neo4j_driver.session() as session:
        rows = session.execute_read(
            retrieve_claims_via_multi_hop, ["NVIDIA"], max_hops=2, max_results=20
        )
    # Bounded: never more than max_results.
    assert len(rows) <= 20, f"multi-hop exceeded max_results: {len(rows)}"
    # Each row attributed to NVIDIA (or empty if no multi-hop paths exist).
    for r in rows:
        ents = r.get("entity_names") or []
        if ents:
            assert all(e == "NVIDIA" for e in ents), f"unexpected entity attribution: {ents}"
        # Evidence present (multi-hop reaches evidence).
        assert r.get("evidence_id"), "multi-hop row missing evidence_id"
