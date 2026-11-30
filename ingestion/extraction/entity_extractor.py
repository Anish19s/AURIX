import json

from ingestion.extractors.prompts import build_entity_prompt
from ingestion.extraction.llm_client import generate_text

def extract_entities(client, chunk_text: str) -> list:
    # 1. Build the entity extraction prompt
    prompt=build_entity_prompt(chunk_text)
    # 2. Send the prompt to Gemini
    fin_text=generate_text(client,prompt)

    # 3. Convert Gemini's JSON string into Python data
    pdata=json.loads(fin_text)
    # 4. Return the entities list
    return pdata["entities"]