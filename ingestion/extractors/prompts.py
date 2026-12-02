
ENTITY_EXTRACTION_PROMPT = """
Extract entities explicitly mentioned in the following text chunk.

Allowed entity types:
- Company
- Person
- Product
- Location
- Investment

Rules:
- Do not invent entities or entity types.
- Do not extract generic concepts or common nouns as entities.
- Use the entity's name as it appears in the text.
- Include a description only if the chunk provides relevant information.
- If no entities are found, return an empty list.
- Return only valid JSON. Do not include markdown or explanations.

Return JSON in this exact structure:
{{
    "entities": [
        {{
            "name": "Entity name",
            "type": "Company",
            "description": "Optional description"
        }}
    ]
}}

Text chunk:
{chunk_text}
"""

RELATIONSHIP_EXTRACTION_PROMPT = """
Extract relationships explicitly mentioned in the following text chunk.

Allowed relationship types:
    -WORKS_FOR
    -DEVELOPS
    -HEADQUARTERED_IN
    -COMPETES_WITH
    -PARTNERS_WITH
    -MADE
    -INTO
    
Rules:
- Do not invent relationship or relationship types.
- Extract only relationships whose predicate is in the allowed list.
- for each relation give subject ,object and predicate
-The subject and object must be entity names explicitly mentioned in the chunk.
- Use entity names as they appear in the text.
- Do not infer relationships from general knowledge.
- If no relationships are found, return an empty list.
- Return only valid JSON. Do not include markdown or explanations.

Return JSON in this exact structure:
{{
    "relationships": [
        {{
            "subject": "relation from",
            "predicate": "relation name",
            "object": "relation to"
        }}
    ]
}}

Text chunk:
{chunk_text}
"""


CLAIM_EXTRACTION_PROMPT = """
Extract factual claims explicitly stated in the following text chunk.

A claim is a specific factual statement about an entity, event, metric,
announcement, or other verifiable fact.

Rules:
- Extract every distinct factual claim directly supported by the text.
- Do not invent, infer, or add information from general knowledge.
- Preserve numbers, dates, units, and named entities exactly.
- The subject must identify who or what the claim is about.
- The predicate must describe what is being asserted.
- The object must contain the value or entity related to the subject.
- The description must express the complete claim as a readable sentence.
- evidence_text MUST be an exact, verbatim quotation from the text chunk
  that directly supports the claim.
- Do not paraphrase, summarize, or rewrite evidence_text.
- Do not include information in evidence_text that is absent from the chunk.
- If no factual claims are present, return an empty list.
- Return only valid JSON. Do not include markdown or explanations.

Return JSON in this exact structure:
{{
    "claims": [
        {{
            "subject": "NVIDIA",
            "predicate": "REPORTED_REVENUE",
            "object": "$30 billion",
            "description": "NVIDIA reported revenue of $30 billion in Q2 2024.",
            "evidence_text": "NVIDIA reported revenue of $30 billion in Q2 2024."
        }}
    ]
}}

Text chunk:
{chunk_text}
"""


def build_claim_prompt(chunk_text: str) -> str:
    prompt = CLAIM_EXTRACTION_PROMPT.format(
        chunk_text=chunk_text
    )
    return prompt


def build_entity_prompt(chunk_text: str) -> str:
    prompt = ENTITY_EXTRACTION_PROMPT.format(
        chunk_text=chunk_text
    )

    return prompt

def build_reln_prompt(chunk_text: str) -> str:
    prompt = RELATIONSHIP_EXTRACTION_PROMPT.format(
        chunk_text=chunk_text
    )

    return prompt

def build_claim_prompt(chunk_text: str) -> str:
    prompt = CLAIM_EXTRACTION_PROMPT.format(
        chunk_text=chunk_text
    )

    return prompt