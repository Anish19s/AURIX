ENTITY_REQD_FIELDS={
    "name","type"
}
ENTITY_OPT_FIELDS={
    "description"
}
ENTITY_TYPES = {
        "Company",
        "Person",
        "Product",
        "Location",
        "Investment"
}
def validate_entity(entity:dict)->bool:
        for field in ENTITY_REQUIRED_FIELDS:
                if field not in entity:
                    return False
        if entity["type"] not in ENTITY_TYPES:
            return False

        if not isinstance(entity["name"],str) or not entity["name"].strip():
            return False

        return True

