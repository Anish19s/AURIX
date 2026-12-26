"""Deterministic tests for vector index/embedding integrity helpers.

No external API calls: embeddings are literal vectors and Neo4j is not touched.
Covers Phase 2 (index/embedding validation) and Phase 4 (query-vector validation).
"""
import math

import pytest

from retrieval.embedding_pipeline import (
    EMBEDDING_DIMENSIONS,
    validate_embedding,
)
from retrieval.vector_retriever import (
    EMBEDDING_DIMENSIONS as VECTOR_EMBEDDING_DIMENSIONS,
    VECTOR_INDEX_NAME,
    _validate_query_vector,
)


def _vec(n=EMBEDDING_DIMENSIONS, fill=0.1):
    return [fill] * n


# ---------------------------------------------------------------------------
# Embedding validation (Phase 2)
# ---------------------------------------------------------------------------

def test_expected_dimensions_are_768():
    # The configured embedding model (gemini-embedding-001) is 768-dim; both
    # the embedding pipeline and the vector retriever agree.
    assert EMBEDDING_DIMENSIONS == 768
    assert VECTOR_EMBEDDING_DIMENSIONS == 768


def test_vector_index_name_is_consistent():
    assert VECTOR_INDEX_NAME == "evidence_embedding_index"


def test_validate_embedding_accepts_correct_dim_finite():
    v = _vec()
    assert validate_embedding(v) == v


def test_validate_embedding_rejects_wrong_dimensions():
    with pytest.raises(ValueError, match="dimension mismatch"):
        validate_embedding([0.1, 0.2, 0.3])


def test_validate_embedding_rejects_empty():
    with pytest.raises(ValueError):
        validate_embedding([])


def test_validate_embedding_rejects_non_numeric():
    bad = _vec()
    bad[0] = "x"
    with pytest.raises(ValueError, match="non-numeric"):
        validate_embedding(bad)


def test_validate_embedding_rejects_non_finite():
    nan_vec = _vec()
    nan_vec[0] = float("nan")
    with pytest.raises(ValueError, match="non-finite"):
        validate_embedding(nan_vec)
    inf_vec = _vec()
    inf_vec[0] = float("inf")
    with pytest.raises(ValueError, match="non-finite"):
        validate_embedding(inf_vec)


def test_validate_embedding_rejects_non_list():
    with pytest.raises(ValueError):
        validate_embedding("not-a-list")


# ---------------------------------------------------------------------------
# Query-vector validation before index query (Phase 4)
# ---------------------------------------------------------------------------

def test_query_vector_accepts_non_empty_finite_list():
    v = [0.1, 0.2, 0.3]
    assert _validate_query_vector(v) == v
    # Tuples are accepted and converted to lists.
    assert _validate_query_vector((0.1, 0.2)) == [0.1, 0.2]


def test_query_vector_rejects_empty():
    with pytest.raises(ValueError, match="empty"):
        _validate_query_vector([])


def test_query_vector_rejects_non_finite():
    with pytest.raises(ValueError, match="non-finite"):
        _validate_query_vector([0.1, float("nan")])
    with pytest.raises(ValueError, match="non-finite"):
        _validate_query_vector([0.1, float("-inf")])


def test_query_vector_rejects_non_numeric():
    with pytest.raises(ValueError, match="non-numeric"):
        _validate_query_vector([0.1, "x"])


def test_query_vector_rejects_non_list():
    with pytest.raises(ValueError, match="list or tuple"):
        _validate_query_vector(None)
    with pytest.raises(ValueError, match="list or tuple"):
        _validate_query_vector("abc")


def test_query_vector_dimension_mismatch_is_not_a_hard_validation_error():
    """Dimension mismatch is recorded by the caller/index, not by this helper,
    so a short mock vector does not falsely fail validation. The index query
    itself surfaces a genuine dimension error, which the hybrid retriever
    captures per-channel."""
    # 3-dim vector passes structural validation (non-empty/finite/numeric);
    # correctness against the 768-dim index is enforced by the index query.
    _validate_query_vector([0.1, 0.2, 0.3])  # should not raise
