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
        for field in ENTITY_REQD_FIELDS:
                if field not in entity:
                    return False
        if entity["type"] not in ENTITY_TYPES:
            return False

        if not isinstance(entity["name"],str) or not entity["name"].strip():
            return False
        if "description" in entity and not isinstance(entity["description"], str):
            return False
        return True

