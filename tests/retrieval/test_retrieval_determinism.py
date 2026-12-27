"""Focused tests for deterministic retrieval query ordering (evidence_id tiebreakers).

Verifies vector and graph queries emit stable ORDER BY clauses with evidence_id
as tiebreaker only. Observational: does not touch Neo4j, retrieval scores,
channel balance, limits, or ranking logic.
"""

from unittest.mock import patch

import retrieval.graph_retriever
import retrieval.vector_retriever


class _FakeTx:
    def __init__(self):
        self.queries = []

    def run(self, query, **params):
        self.queries.append(query)
        return _FakeRes([])


class _FakeRes:
    def __init__(self, rows):
        self._rows = rows

    def data(self):
        return self._rows


def test_vector_retrieve_query_has_score_then_evidence_id_tiebreak():
    tx = _FakeTx()
    retrieval.vector_retriever.retrieve_similar_evidence(tx, [0.1, 0.2], limit=5)
    query = " ".join(tx.queries).replace("\n", " ")
    assert "ORDER BY score DESC, node.evidence_id ASC" in query


def test_graph_entity_query_ordered_by_evidence_id():
    tx = _FakeTx()
    retrieval.graph_retriever.retrieve_claims_for_entity(tx, "NVIDIA")
    query = " ".join(tx.queries).replace("\n", " ")
    assert "ORDER BY evidence.evidence_id ASC" in query


def test_graph_multi_entity_query_ordered_by_evidence_id():
    tx = _FakeTx()
    retrieval.graph_retriever.retrieve_claims_for_entities(tx, ["NVIDIA", "Microsoft"])
    query = " ".join(tx.queries).replace("\n", " ")
    assert "ORDER BY evidence.evidence_id ASC" in query


def test_graph_multi_hop_query_ordered_before_limit():
    tx = _FakeTx()
    retrieval.graph_retriever.retrieve_claims_via_multi_hop(tx, ["NVIDIA"], max_hops=2, max_results=50)
    query = " ".join(tx.queries).replace("\n", " ")
    assert "ORDER BY evidence.evidence_id ASC" in query
    assert "ORDER BY evidence.evidence_id ASC" in query.split("LIMIT")[0]


def test_graph_keyword_query_ordered_by_evidence_id():
    tx = _FakeTx()
    retrieval.graph_retriever.retrieve_claims_by_keyword(tx, "infrastructure")
    query = " ".join(tx.queries).replace("\n", " ")
    assert "ORDER BY evidence.evidence_id ASC" in query


def test_graph_source_query_ordered_by_coalesced_evidence_id():
    tx = _FakeTx()
    retrieval.graph_retriever.retrieve_claims_by_source(tx, "NVIDIA 10-K")
    query = " ".join(tx.queries).replace("\n", " ")
    assert "ORDER BY coalesce(evidence.evidence_id, claim.claim_id) ASC" in query
