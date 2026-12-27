import logging

import math

logger = logging.getLogger(__name__)


EMBEDDING_DIMENSIONS = 768
VECTOR_INDEX_NAME = "evidence_embedding_index"


def _validate_query_vector(query_embedding) -> list:
    """Validate a query embedding before it is sent to the vector index.

    Rejects (raises ValueError) values that cannot be a usable query vector:
    non-list/tuple, empty, containing non-numeric or non-finite entries.

    Dimension mismatch is NOT a hard failure here: the configured index width
    and the embedding model are configuration concerns that may legitimately
    differ across deployments, and a mismatch will surface as a query error
    that the caller records.  The canonical expected width is
    ``EMBEDDING_DIMENSIONS`` (768 for ``gemini-embedding-001``).
    """
    if not isinstance(query_embedding, (list, tuple)):
        raise ValueError("query embedding must be a list or tuple")
    if len(query_embedding) == 0:
        raise ValueError("query embedding is empty")
    for value in query_embedding:
        if not isinstance(value, (int, float)):
            raise ValueError("query embedding contains a non-numeric value")
        if not math.isfinite(float(value)):
            raise ValueError("query embedding contains a non-finite value")
    return list(query_embedding)


def retrieve_similar_evidence(tx, query_embedding: list, limit: int = 5) -> list:
    """Query the evidence vector index for the nearest neighbours.

    Validates the query vector first.  Raises ValueError for malformed query
    vectors (empty/non-finite/non-numeric) and lets index/procedure errors
    propagate so the caller can decide how to degrade (the hybrid retriever
    captures this per-channel and continues with graph retrieval).
    """
    query_embedding = _validate_query_vector(query_embedding)
    query = '''
    CALL db.index.vector.queryNodes(
    $index_name,
    $limit,
    $query_embedding
    )
    YIELD node, score
    RETURN
        node.evidence_id AS evidence_id,
        node.text AS text,
        score
    ORDER BY score DESC, node.evidence_id ASC
    '''
    res = tx.run(query, index_name=VECTOR_INDEX_NAME, limit=limit, query_embedding=query_embedding)

    results = res.data()
    logger.info(
        "vector_retrieve index=%s limit=%s returned=%s evidence_ids=%s",
        VECTOR_INDEX_NAME, limit, len(results),
        [r.get("evidence_id") for r in results if isinstance(r, dict)],
    )
    # Normalise/drop rows with invalid evidence ids so downstream provenance
    # checks are not confused by index metadata artefacts.
    clean = []
    for row in results:
        if not isinstance(row, dict):
            continue
        if not row.get("evidence_id"):
            continue
        clean.append(row)
    return clean