def retrieve_similar_evidence(tx, query_embedding: list, limit: int = 5) -> list:
    query=''' 
    CALL db.index.vector.queryNodes(
    'evidence_embedding_index',
    $limit,
    $query_embedding
    )
    YIELD node, score
    RETURN
        node.evidence_id AS evidence_id,
        node.text AS text,
        score
    ORDER BY score DESC
    '''
    res=tx.run(query,limit=limit,query_embedding=query_embedding)

    return res.data()