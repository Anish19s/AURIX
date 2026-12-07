from retrieval.hybrid_retriever import hybrid_retrieve

def search_company_knowledge(driver, client, question: str, limit: int = 5) -> dict:
    return hybrid_retrieve(driver,client,question,limit=limit)

def search_entity_knowledge(driver, client, question: str, entity_name: str, limit: int = 5) -> dict:
    return hybrid_retrieve(driver,client,question,entity_name=entity_name,limit=limit)