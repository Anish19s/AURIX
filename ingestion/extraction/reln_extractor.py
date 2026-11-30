import json

from ingestion.extractors.prompts import build_reln_prompt
from ingestion.extraction.llm_client import generate_text
from ingestion.extractors.relationship_schema import validate_reln


def extract_reln(client, chunk_text: str) -> list:
    # 1. Build the entity extraction prompt
    prompt=build_reln_prompt(chunk_text)
    # 2. Send the prompt to Gemini
    fin_text=generate_text(client,prompt)

    # 3. Convert Gemini's JSON string into Python data
    try:
        pdata = json.loads(fin_text)
    except json.JSONDecodeError:
        return []

    if not isinstance(pdata, dict):
        return []

    reln = pdata.get("relationships")

    if not isinstance(reln, list):
        return []
    valid=[]

    # 4. validate entity
    for rel in reln:
        if validate_reln(rel):
            valid.append(rel)

    # 5. Return the entities list
    return valid