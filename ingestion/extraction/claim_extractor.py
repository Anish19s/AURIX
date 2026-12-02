import json

from ingestion.extractors.prompts import build_claim_prompt
from ingestion.extraction.llm_client import generate_text
from ingestion.extractors.claim_schema import validate_claim


def extract_claims(client, chunk_text: str) -> list:
    # 1. Build the entity extraction prompt
    prompt=build_claim_prompt(chunk_text)
    # 2. Send the prompt to Gemini
    fin_text=generate_text(client,prompt)

    # 3. Convert Gemini's JSON string into Python data
    try:
        pdata = json.loads(fin_text)
    except json.JSONDecodeError:
        return []

    if not isinstance(pdata, dict):
        return []

    claims = pdata.get("claims")

    if not isinstance(claims, list):
        return []
    valid=[]

    # 4. validate entity
    for claim in claims:
        #print("Schema validation:", validate_claim(claim))
        if validate_claim(claim):
            evidence=claim.get("evidence_text")
            # print("Evidence:", repr(evidence))
            # print("Evidence found:", evidence in chunk_text)

            if evidence in chunk_text:
                valid.append(claim)

    # 5. Return the entities list
    return valid