from retrieval.embedding_client import generate_embedding
from retrieval.vector_retriever import retrieve_similar_evidence
from retrieval.graph_retriever import retrieve_claims_for_entity
from retrieval.graph_expander import expand_evidence_contexts_batch
from retrieval.graph_retriever import retrieve_claims_by_keyword
from retrieval.query_processor import extract_keywords
from retrieval.reranker import rerank_evidence

def hybrid_retrieve(driver, client, query: str, entity_name: str = None, limit: int = 15) -> dict:
    query_embedding=generate_embedding(client,query,"RETRIEVAL_QUERY")
    
    with driver.session() as session:
            evidences=session.execute_read(retrieve_similar_evidence,query_embedding,limit)


            claims_for_entity=[]
            if entity_name is not None:
                claims_for_entity=session.execute_read(retrieve_claims_for_entity,entity_name)

            # Batch-expand all evidence contexts in a single Neo4j query
            # instead of one round-trip per evidence.
            evidence_ids = [e["evidence_id"] for e in evidences]
            expanded_map = session.execute_read(
                expand_evidence_contexts_batch, evidence_ids
            ) if evidence_ids else {}

            list_of_words=extract_keywords(query)
            cl=[]
            for l in list_of_words:
                claim=session.execute_read(retrieve_claims_by_keyword,l)
                cl.append(claim)

         
            res={}
            for e in evidences:
                res[e["evidence_id"]] = e
                res[e["evidence_id"]] ["retrieval_methods"]= ["vector"]

            for eid, expanded in expanded_map.items():
                if eid in res:
                    res[eid]["expanded_context"] = expanded
                else:
                    res[eid] = {
                        "evidence_id": eid,
                        "expanded_context": expanded
                    }
            merged_claims = {}

            for claim in claims_for_entity:
                claim_text = (claim.get("description") or "").lower()

                if not any(word in claim_text for word in list_of_words):
                    continue

                claim_id = claim["claim_id"]

                merged_claims[claim_id] = {
                    **claim,
                    "retrieval_methods": ["entity"]
                }
            for c1 in cl:
                for c in c1:
                    claim_id = c["claim_id"]

                    if claim_id in merged_claims:
                        if "keyword" not in merged_claims[claim_id]["retrieval_methods"]:
                            merged_claims[claim_id]["retrieval_methods"].append("keyword")
                    else:
                        merged_claims[claim_id] = {
                            **c,
                            "retrieval_methods": ["keyword"]
                        }

            ranked_evidences = rerank_evidence(
                client,
                query,
                list(res.values()),
                limit
            )

            return {
                "query":query,
                "evidences":ranked_evidences,
                "claims":merged_claims
            }