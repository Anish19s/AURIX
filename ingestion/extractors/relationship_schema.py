RELATIONSHIP_REQUIRED_FIELDS = {
    "subject",
    "predicate",
    "object"
}
RELATIONSHIP_TYPES = {
        "WORKS_FOR",
        "DEVELOPS",
        "HEADQUARTERED_IN" ,
        "COMPETES_WITH",
        "PARTNERS_WITH",
        "MADE",
        "INTO",
        "PART_OF",
        "OUTPERFORMS",
       "INVESTS_IN"
}

def validate_reln(reln:dict)->bool:
        if not isinstance(reln, dict):
                 return False
        for field in RELATIONSHIP_REQUIRED_FIELDS :
                if field not in reln:
                    return False
        if reln["predicate"] not in RELATIONSHIP_TYPES:
            return False

        if not isinstance(reln["subject"],str) or not reln["subject"].strip():
            return False
        if not isinstance(reln["object"],str) or not reln["object"].strip():
            return False

        return True



