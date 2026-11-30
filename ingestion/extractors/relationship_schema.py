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
        "INTO"
}

def validate_reln(reln:dict)->bool:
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
