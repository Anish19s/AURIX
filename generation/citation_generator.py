import re

def generate_citations(answer: str, context: dict) -> list:
    evidence_ids = re.findall(r"\[([^\]]+)\]", answer)
    
    final=[]
    for evidence_id in evidence_ids:  
        for e in context["evidences"]:
            if evidence_id==e["evidence_id"]:
                expanded_context=e["expanded_context"]
                for s in expanded_context["sources"]:
                    ret={
                        "evidence_id":evidence_id,
                        "source_title":s["source_title"],
                        "source_url":s["source_url"]
                    }
                    final.append(ret)

    return final