CLAIM_REQUIRED_FIELDS = {
    "subject",
    "predicate",
    "object",
    "description",
    "evidence_text"
}
CLAIM_OPTIONAL_FIELDS = {
    "valid_from",
    "valid_to"
}

def validate_claim(claim:dict)->bool:
    for field in CLAIM_REQUIRED_FIELDS:
        if field not in claim:
            return False

    if not isinstance(claim["subject"],str) or not claim["subject"].strip():
            return False

    if not isinstance(claim["object"],str) or not claim["object"].strip():
            return False
    if not isinstance(claim["description"],str) or not claim["description"].strip():
            return False
    if not isinstance(claim["predicate"], str) or not claim["predicate"].strip():
        return False
    if not isinstance(claim["evidence_text"], str) or not claim["evidence_text"].strip():
        return False
    return True
