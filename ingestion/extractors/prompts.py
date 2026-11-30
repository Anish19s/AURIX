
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
    -HEADQUATERED_IN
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