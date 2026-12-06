import re

def validate_answer(answer: str, context: dict) -> dict:
    evidence_ids = re.findall(r"\[([^\]]+)\]", answer)

    is_valid=[]
    invalid=[]

    for evidence_id in evidence_ids:
        a=1
        for e in context["evidences"]:
            if evidence_id==e["evidence_id"]:   
                a=0
                is_valid.append(evidence_id)
        
        if a==1:
            invalid.append(evidence_id)


    return {
        "is_valid":len(invalid)==0,
        "invalid_citations":invalid,
        "answer":answer
    }