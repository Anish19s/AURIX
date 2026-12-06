def build_context(retrieval_result: dict) -> dict:
    query=retrieval_result["query"]
    evidences=retrieval_result["evidences"]
    claims=retrieval_result["claims"]

    sources=[]
    for e in evidences:
        expanded_context=e["expanded_context"]

        for s in expanded_context["sources"]:
            fin = {
                "source_title": s["source_title"],
                "source_url": s["source_url"]
            }
                        
            if s["source_url"] and not any(
                existing["source_url"] == s["source_url"] for existing in sources
            ):
                sources.append(fin)


    return {
        "query":query,
        "evidences":evidences,
        "claims":claims,
        "sources":sources
    }

def format_context_for_prompt(context: dict) -> str:
    parts=[f"query:{context['query']}"]
    evidences=context["evidences"]

    parts.append("EVIDENCE:")
    for e in evidences:
        parts.append(f"evidence_id:{e['evidence_id']}\ntext:{e['text']}")
    
    parts.append("CLAIMS:")
    claims=context["claims"]

    for claim_id,c in claims.items():
        parts.append(f"claim_id:{claim_id}\ntext:{c['description']}")
    
    parts.append("SOURCES:")
    sources=context["sources"]
    for c in sources:
        parts.append(f"source_title:{c['source_title']}\nsource_url:{c['source_url']}")

    
    return "\n\n".join(parts)