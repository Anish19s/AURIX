"""Focused tests for deterministic evidence selection and reference ordering.

P3: candidate ordering is stable (score desc, evidence_id tiebreak) before
category slicing and the reranker input cap, so equal-score candidates are
ordered deterministically.
P4: reference ordering is deterministic: relevance (rerank_score, score) desc
is preserved; exact ties break by evidence_id ascending without remapping
citations or altering validation behaviour.
"""

from unittest.mock import patch

import retrieval.hybrid_retriever
from backend.core.research_adapter import _sort_evidence_for_references


class _Ctx:
    def __init__(self, session):
        self.session = session

    def __enter__(self):
        return self.session

    def __exit__(self, *exc):
        return False


class _FakeDriver:
    def __init__(self, session):
        self._session = session

    def session(self):
        return _Ctx(self._session)


def _hybrid_driver(vector_evidences):
    session = _Session(vector_evidences)
    return _FakeDriver(session)


class _Session:
    def __init__(self, vector_evidences):
        self.vector_evidences = vector_evidences
        self.calls = []

    def execute_read(self, fn, *args, **kwargs):
        self.calls.append((fn.__name__, args, kwargs))
        if fn.__name__ == "retrieve_similar_evidence":
            return list(self.vector_evidences)
        if fn.__name__ in ("retrieve_claims_for_entity", "retrieve_claims_via_multi_hop"):
            return []
        if fn.__name__ == "retrieve_claims_by_keyword":
            return []
        if fn.__name__ == "expand_evidence_contexts_batch":
            return {}
        return []


def test_hybrid_candidate_order_deterministic_on_equal_scores():
    vector = [
        {"evidence_id": "EVD_Z", "text": "z", "score": 0.9, "retrieval_methods": ["vector"]},
        {"evidence_id": "EVD_A", "text": "a", "score": 0.9, "retrieval_methods": ["vector"]},
    ]
    expected_order = ["EVD_A", "EVD_Z"]

    for _ in range(2):
        driver = _hybrid_driver(vector)
        with patch(
            "retrieval.hybrid_retriever.generate_embedding", return_value=[0.1, 0.2, 0.3]
        ), patch(
            "retrieval.hybrid_retriever.rerank_evidence",
            side_effect=lambda client, query, evidences, limit: evidences[:limit],
        ), patch("retrieval.hybrid_retriever.extract_keywords", return_value=[]):
            result = retrieval.hybrid_retriever.hybrid_retrieve(
                driver, None, "how are nvidia microsoft and openai connected",
                entity_name="NVIDIA",
            )

        order = [e["evidence_id"] for e in result["evidences"]]
        assert order == expected_order, order


def test_sort_evidence_for_references_preserves_relevance_breaks_ties_by_id():
    evidences = [
        {"evidence_id": "EVD_B", "rerank_score": 0.5, "score": 0.5},
        {"evidence_id": "EVD_A", "rerank_score": 0.5, "score": 0.5},
        {"evidence_id": "EVD_C", "rerank_score": 0.9, "score": 0.4},
        {"evidence_id": "EVD_D", "rerank_score": None, "score": None},
    ]
    ordered = _sort_evidence_for_references(evidences)
    ids = [e["evidence_id"] for e in ordered]

    # Highest rerank_score first.
    assert ids.index("EVD_C") == 0
    # Exact (rerank, score) tie between EVD_A and EVD_B broken by id ascending.
    assert ids.index("EVD_A") == 1
    assert ids.index("EVD_B") == 2
    # None scores last.
    assert ids[-1] == "EVD_D"
