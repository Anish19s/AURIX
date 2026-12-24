from retrieval.hybrid_retriever import hybrid_retrieve

# Default number of evidence candidates retrieved per research task before
# reranking.  A larger candidate set lets the reranker surface the most useful
# passages instead of discarding them at the vector-retrieval stage.
DEFAULT_RETRIEVE_LIMIT = 15


def search_company_knowledge(driver, client, question: str, limit: int = DEFAULT_RETRIEVE_LIMIT) -> dict:
    return hybrid_retrieve(driver,client,question,limit=limit)

def search_entity_knowledge(driver, client, question: str, entity_name: str = None, limit: int = DEFAULT_RETRIEVE_LIMIT, entity_names: list[str] | None = None) -> dict:
    kwargs = {"entity_name": entity_name, "limit": limit}
    if entity_names is not None:
        kwargs["entity_names"] = entity_names
    return hybrid_retrieve(driver, client, question, **kwargs)