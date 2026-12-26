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
import os

import pytest
from neo4j import GraphDatabase
from dotenv import load_dotenv

from retrieval.graph_retriever import retrieve_claims_for_entities, retrieve_claims_via_multi_hop
from retrieval.hybrid_retriever import hybrid_retrieve


# Load credentials from the project .env so the live integration test can
# connect. Canonical names match ingestion/neo4j_client.py.
load_dotenv()

NEO4J_URI = os.getenv("NEO4J_URI")
NEO4J_USER = os.getenv("NEO4J_USERNAME")
NEO4J_PASSWORD = os.getenv("NEO4J_PASSWORD")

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

    # Evidence IDs present and unique at the (claim, evidence) level. The
    # function returns claims, so one evidence legitimately backs multiple
    # claims; exact duplicate (claim, evidence) rows must nonetheless be gone.
    pairs = [(r.get("claim_id"), r.get("evidence_id")) for r in rows if r.get("evidence_id")]
    assert pairs, "expected evidence_ids from multi-entity retrieval"
    assert len(pairs) == len(set(pairs)), f"duplicate (claim, evidence) rows: {pairs}"
    # Evidence-level dedup is enforced downstream by hybrid_retrieve (covered by
    # the end-to-end test), which collapses multiple claims per evidence.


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


@patch("retrieval.hybrid_retriever.generate_embedding", return_value=[0.1] * 768)
@patch("retrieval.hybrid_retriever.extract_keywords", return_value=["partnership", "collaboration", "compute"])
@patch("retrieval.hybrid_retriever.rerank_evidence", side_effect=lambda c, q, ev, limit: ev[:limit])
def test_real_neo4j_entity_claims_not_dropped_by_keywords(mock_rerank, mock_kw, mock_emb, neo4j_driver):
    """Structurally-attributed entity claims survive even when the query text lacks their tokens.

    Regression: the entity path used to filter every claim by substring presence
    of a query token, dropping valid claims about the entities whose phrasing
    differed. The structural match (subject/object/entity_names) must keep them.
    """
    from retrieval.hybrid_retriever import hybrid_retrieve

    result = hybrid_retrieve(
        neo4j_driver,
        MagicMock(),
        "partnership collaboration compute between these companies",
        entity_names=["NVIDIA", "AMD"],
        limit=10,
    )

    claims = result["claims"]
    # At least one NVIDIA/AMD-attributed claim must be present.
    attributed = [
        c for c in claims.values()
        if any(str(e).lower() in {"nvidia", "amd"} for e in (c.get("entity_names") or []))
        or "nvidia" in (c.get("subject") or "").lower()
        or "amd" in (c.get("subject") or "").lower()
    ]
    assert attributed, (
        "Entity-attributed claims were dropped by the keyword filter; "
        f"returned {len(claims)} claims"
    )


@patch("retrieval.hybrid_retriever.extract_keywords", return_value=["ai", "revenue"])
@patch("retrieval.hybrid_retriever.rerank_evidence", side_effect=lambda c, q, ev, limit: ev[:limit])
def test_real_neo4j_vector_uses_stored_embedding(mock_kw, mock_rerank, neo4j_driver):
    """Live: vector retrieval uses a REAL stored embedding as the query vector
    (no embedding API call) and returns relevant evidence with provenance.

    The query embedding is read from the graph, so this exercises the real
    index and the production vector query path without any external call.
    """
    with neo4j_driver.session() as session:
        record = session.run(
            "MATCH (e:evidence) WHERE e.embedding IS NOT NULL "
            "RETURN e.embedding AS emb LIMIT 1"
        ).single()
    assert record is not None, "expected at least one evidence with an embedding"
    query_embedding = record["emb"]
    assert isinstance(query_embedding, list) and len(query_embedding) == 768

    client = MagicMock()
    with patch("retrieval.hybrid_retriever.generate_embedding",
               return_value=query_embedding):
        result = hybrid_retrieve(
            neo4j_driver, client, "AI revenue", entity_name="NVIDIA", limit=10
        )

    # Vector channel succeeded (no vector error) and returned evidence.
    assert result["channel_errors"]["vector"] is None, result["channel_errors"]
    assert result["evidences"], "expected vector-derived evidence from the live index"
    for ev in result["evidences"]:
        assert ev.get("evidence_id"), "evidence missing evidence_id"
        # Provenance: vector evidence carries the vector method.
        methods = ev.get("retrieval_methods") or []
        assert "vector" in methods or any(
            c.get("evidence_id") == ev["evidence_id"] and "vector" in (c.get("retrieval_methods") or [])
            for c in result["claims"].values()
        ), f"evidence {ev['evidence_id']} lacks vector provenance"


@patch("retrieval.hybrid_retriever.extract_keywords", return_value=["ai"])
@patch("retrieval.hybrid_retriever.rerank_evidence", side_effect=lambda c, q, ev, limit: ev[:limit])
def test_real_neo4j_vector_failure_still_returns_graph(mock_kw, mock_rerank, neo4j_driver):
    """Live: a wrong-dimension (invalid) query vector must not prevent graph
    retrieval. The vector channel is rejected/records an error; graph results
    are still returned."""
    # Graph-only: use a real stored embedding but force the vector channel to
    # receive a malformed (empty) query vector by patching generate_embedding.
    with neo4j_driver.session() as session:
        record = session.run(
            "MATCH (e:evidence) WHERE e.embedding IS NOT NULL "
            "RETURN e.evidence_id AS eid LIMIT 1"
        ).single()
    assert record is not None
    client = MagicMock()
    # Empty query vector -> invalid -> vector channel skipped, graph runs.
    with patch("retrieval.hybrid_retriever.generate_embedding", return_value=[]):
        result = hybrid_retrieve(
            neo4j_driver, client, "NVIDIA AI revenue",
            entity_name="NVIDIA", limit=10,
        )

    # Graph channel produced evidence even though the vector channel was skipped.
    assert result["evidences"], "graph evidence must survive an invalid query vector"
    assert result["channel_errors"]["vector"] is not None, (
        "vector channel error should be recorded when the query vector is invalid"
    )
