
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
- WORKS_FOR
- DEVELOPS
- HEADQUARTERED_IN
- COMPETES_WITH
- PARTNERS_WITH
- MADE
- INTO
- PART_OF
- OUTPERFORMS
- INVESTS_IN

Rules:
- Extract a relationship only when the text explicitly supports it.
- Do not invent relationships or relationship types.
- Extract only relationships whose predicate is in the allowed list.
- The subject and object must be entity names explicitly mentioned in the chunk.
- Use entity names exactly as they appear in the text.
- Do not infer relationships from general knowledge.
- Do not assume a company developed a product merely because the company is mentioned alongside it.
- For DEVELOPS, the subject must be the company and the object must be the product.
- Extract DEVELOPS only when the text explicitly states that a company develops or developed a product.
- Never reverse the direction of a relationship.
- Preserve the actual direction expressed in the text.
- For HEADQUARTERED_IN, the subject must be the company and the object must be the location.
- For WORKS_FOR, the subject must be the person and the object must be the company.
- For OUTPERFORMS, the subject must be the entity explicitly stated to perform better, and the object must be the entity it outperforms.
- Use OUTPERFORMS only when the text explicitly states a performance comparison.
- Use PART_OF only when the text explicitly establishes a product or entity hierarchy.
- If no relationships are found, return an empty list.
- Return only valid JSON. Do not include markdown or explanations.

Return JSON in this exact structure:
{{
    "relationships": [
        {{
            "subject": "Entity name",
            "predicate": "RELATIONSHIP_TYPE",
            "object": "Entity name"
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

COMBINED_EXTRACTION_PROMPT = """
Extract entities, relationships, and factual claims from the text chunk.

GENERAL RULES:
- Use only information explicitly supported by the text.
- Never invent information or use external knowledge.
- Return only valid JSON. No markdown or explanations.

1. ENTITIES

Extract explicitly mentioned entities.

Allowed types:
- Company
- Person
- Product
- Location
- Investment

Rules:
- Use names exactly as they appear in the text.
- Do not extract generic concepts or common nouns.
- Include descriptions only when supported by the text.

2. RELATIONSHIPS

Extract explicitly supported relationships between entities.

Allowed predicates:
- WORKS_FOR
- DEVELOPS
- HEADQUARTERED_IN
- COMPETES_WITH
- PARTNERS_WITH
- MADE
- INTO
- PART_OF
- OUTPERFORMS
- INVESTS_IN

Rules:
- Subject and object must be entity names explicitly mentioned.
- Never infer relationships from general knowledge.
- Never reverse relationship direction.
- DEVELOPS: company is subject, product is object.
- HEADQUARTERED_IN: company is subject, location is object.
- WORKS_FOR: person is subject, company is object.
- OUTPERFORMS: subject is the entity performing better.
- PART_OF requires explicit evidence of hierarchy.

3. CLAIMS

Extract distinct factual claims explicitly stated in the text.

Rules:
- Preserve numbers, dates, units and names exactly.
- Subject identifies who or what the claim concerns.
- Predicate describes the assertion.
- Object contains the associated value or entity.
- Description must express the complete claim as a readable sentence.
- evidence_text MUST be an exact, verbatim quotation from the text.
- Never paraphrase evidence_text.

OUTPUT FORMAT:

Return exactly this JSON structure:

{{
    "entities": [
        {{
            "name": "Entity name",
            "type": "Company",
            "description": "Optional description"
        }}
    ],
    "relationships": [
        {{
            "subject": "Entity name",
            "predicate": "RELATIONSHIP_TYPE",
            "object": "Entity name"
        }}
    ],
    "claims": [
        {{
            "subject": "Entity name",
            "predicate": "FACTUAL_PREDICATE",
            "object": "Value or entity",
            "description": "Complete factual claim.",
            "evidence_text": "Exact quotation from the text."
        }}
    ]
}}

If a category has no results, return an empty list for that category.

TEXT CHUNK:
{chunk_text}
"""


def build_combined_prompt(chunk_text: str) -> str:
    return COMBINED_EXTRACTION_PROMPT.format(
        chunk_text=chunk_text
    )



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
