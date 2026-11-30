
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


def build_entity_prompt(chunk_text: str) -> str:
    prompt = ENTITY_EXTRACTION_PROMPT.format(
        chunk_text=chunk_text
    )

    return prompt
