import json

from ingestion.extractors.prompts import build_entity_prompt
from ingestion.extraction.llm_client import generate_text
from ingestion.extractors.entity_schema import validate_entity


def extract_entities(client, chunk_text: str) -> list:
    # 1. Build the entity extraction prompt
    prompt=build_entity_prompt(chunk_text)
    # 2. Send the prompt to Gemini
    fin_text=generate_text(client,prompt)

    # 3. Convert Gemini's JSON string into Python data
    try:
        pdata = json.loads(fin_text)
    except json.JSONDecodeError:
        return []

    if not isinstance(pdata, dict):
        return []

    entities = pdata.get("entities")

    if not isinstance(entities, list):
        return []
    valid=[]

    # 4. validate entity
    for entity in entities:
        if validate_entity(entity):
            valid.append(entity)

    # 5. Return the entities list
    return valid