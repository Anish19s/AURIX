from retrieval.embedding_client import generate_embedding
from retrieval.vector_retriever import retrieve_similar_evidence
from retrieval.graph_retriever import retrieve_claims_for_entity
from retrieval.graph_expander import expand_evidence_contexts_batch
from retrieval.graph_retriever import retrieve_claims_by_keyword
from retrieval.query_processor import extract_keywords
from retrieval.reranker import rerank_evidence

# Hard limits for candidate selection
MAX_CANDIDATE_POOL = 50
MAX_VECTOR_SLOTS = 15
MAX_KEYWORD_SLOTS = 35


def _claims_to_evidence_records(claims: dict) -> list[dict]:
    """Convert keyword/entity claim records to evidence-like records for reranking.

    Each claim already references an evidence_id and contains evidence_text,
    source metadata, and claim details. We convert them to the same structure
    expected by rerank_evidence().
    """
    evidence_records = []
    for claim_id, claim in claims.items():
        eid = claim.get("evidence_id")
        if not eid:
            continue
        evidence_text = claim.get("evidence_text")
        if not evidence_text:
            continue
        evidence_records.append({
            "evidence_id": eid,
            "text": evidence_text,
            "expanded_context": {
                "evidence_text": evidence_text,
                "claims": [{
                    "claim_id": claim_id,
                    "description": claim.get("description"),
                    "predicate": claim.get("predicate"),
                    "subject": claim.get("subject"),
                    "object": claim.get("object"),
                    "source_title": claim.get("source_title"),
                    "source_url": claim.get("source_url"),
                    "page_number": claim.get("page_number"),
                    "publisher": claim.get("publisher"),
                    "published_date": claim.get("published_date"),
                }],
                "sources": [{
                    "source_title": claim.get("source_title"),
                    "source_url": claim.get("source_url"),
                    "publisher": claim.get("publisher"),
                    "published_at": claim.get("published_date"),
                }] if claim.get("source_title") or claim.get("source_url") else [],
            },
            "source_title": claim.get("source_title"),
            "source_url": claim.get("source_url"),
            "retrieval_methods": claim.get("retrieval_methods", ["keyword"]),
        })
    return evidence_records


def _select_balanced_candidates(vector_evidences: list[dict], claim_evidences: list[dict]) -> list[dict]:
    """Select up to MAX_CANDIDATE_POOL candidates with balanced allocation.

    Allocation policy:
    - Up to MAX_VECTOR_SLOTS (15) for vector evidence
    - Up to MAX_KEYWORD_SLOTS (35) for keyword/entity evidence
    - If one category has fewer than its allocation, the other may use remaining capacity up to its hard cap
    - Deduplication by evidence_id: vector records take precedence, retrieval_methods merged
    - Selection within each category preserves existing order (vector already score-sorted)
    """
    # Initial allocation (respecting hard caps)
    vector_count = min(len(vector_evidences), MAX_VECTOR_SLOTS)
    keyword_count = min(len(claim_evidences), MAX_KEYWORD_SLOTS)

    # If one category underfills, allow the other to use remaining capacity up to its hard cap
    remaining_capacity = MAX_CANDIDATE_POOL - (vector_count + keyword_count)
    if remaining_capacity > 0:
        # Check if category is below its HARD CAP (not just its current allocation)
        vector_below_cap = vector_count < MAX_VECTOR_SLOTS
        keyword_below_cap = keyword_count < MAX_KEYWORD_SLOTS

        if vector_below_cap and keyword_below_cap:
            # Both can borrow - split remaining capacity
            extra_per = remaining_capacity // 2
            vector_extra = min(len(vector_evidences) - vector_count, extra_per, MAX_VECTOR_SLOTS - vector_count)
            keyword_extra = min(len(claim_evidences) - keyword_count, remaining_capacity - vector_extra, MAX_KEYWORD_SLOTS - keyword_count)
            vector_count += vector_extra
            keyword_count += keyword_extra
        elif vector_below_cap:
            # Only vector can borrow
            extra = min(len(vector_evidences) - vector_count, remaining_capacity, MAX_VECTOR_SLOTS - vector_count)
            vector_count += extra
        elif keyword_below_cap:
            # Only keyword can borrow
            extra = min(len(claim_evidences) - keyword_count, remaining_capacity, MAX_KEYWORD_SLOTS - keyword_count)
            keyword_count += extra

    # Select the allocated number from each category
    selected_vector = vector_evidences[:vector_count]
    selected_keyword = claim_evidences[:keyword_count]

    # Deduplicate by evidence_id: vector takes precedence, merge retrieval_methods
    seen_ids = {}
    merged = []
    # Process vector first (takes precedence)
    for ev in selected_vector:
        eid = ev["evidence_id"]
        seen_ids[eid] = ev
        merged.append(ev)
    # Process keyword: merge methods if duplicate, otherwise add
    for ev in selected_keyword:
        eid = ev["evidence_id"]
        if eid in seen_ids:
            # Merge retrieval_methods
            existing = seen_ids[eid]
            existing_methods = set(existing.get("retrieval_methods", []))
            new_methods = set(ev.get("retrieval_methods", []))
            existing["retrieval_methods"] = list(existing_methods | new_methods)
        else:
            seen_ids[eid] = ev
            merged.append(ev)

    return merged


def hybrid_retrieve(driver, client, query: str, entity_name: str = None, limit: int = 15) -> dict:
    query_embedding = generate_embedding(client, query, "RETRIEVAL_QUERY")

    with driver.session() as session:
        evidences = session.execute_read(retrieve_similar_evidence, query_embedding, limit)

        claims_for_entity = []
        if entity_name is not None:
            claims_for_entity = session.execute_read(retrieve_claims_for_entity, entity_name)

        # Batch-expand all evidence contexts in a single Neo4j query
        # instead of one round-trip per evidence.
        evidence_ids = [e["evidence_id"] for e in evidences]
        expanded_map = session.execute_read(
            expand_evidence_contexts_batch, evidence_ids
        ) if evidence_ids else {}

        list_of_words = extract_keywords(query)
        cl = []
        for l in list_of_words:
            claim = session.execute_read(retrieve_claims_by_keyword, l)
            cl.append(claim)

        # Build evidence records from vector retrieval
        res = {}
        for e in evidences:
            res[e["evidence_id"]] = e
            res[e["evidence_id"]]["retrieval_methods"] = ["vector"]

        for eid, expanded in expanded_map.items():
            if eid in res:
                res[eid]["expanded_context"] = expanded
            else:
                res[eid] = {
                    "evidence_id": eid,
                    "expanded_context": expanded
                }

        # Build merged claims from entity and keyword retrieval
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

        # Convert keyword/entity claims to evidence records for reranking
        claim_evidences = _claims_to_evidence_records(merged_claims)

        # Select balanced candidates with hard pool limit
        vector_evidences = list(res.values())
        all_candidates = _select_balanced_candidates(vector_evidences, claim_evidences)

        ranked_evidences = rerank_evidence(
            client,
            query,
            all_candidates,
            limit
        )

        return {
            "query": query,
            "evidences": ranked_evidences,
            "claims": merged_claims
        }