import json

from ingestion.extractors.prompts import build_combined_prompt
from ingestion.extraction.llm_client import generate_text, JSON_CONFIG

from ingestion.extractors.entity_schema import validate_entity
from ingestion.extractors.relationship_schema import validate_reln
from ingestion.extractors.claim_schema import validate_claim


EMPTY = {"entities": [], "relationships": [], "claims": []}


def _parse_json(text: str):
    """Parse JSON, tolerating ```json fences. Raises on failure."""
    text = text.strip()
    if text.startswith("```"):
        text = text.strip("`")
        if text.startswith("json"):
            text = text[4:]
    return json.loads(text)


def _clean(data: dict, chunk_text: str) -> dict:
    """Validate extraction output for ONE chunk."""
    def valid_items(key, validator):
        items = data.get(key, [])
        if not isinstance(items, list):
            return []
        return [i for i in items if isinstance(i, dict) and validator(i)]

    claims = [
        c for c in valid_items("claims", validate_claim)
        if c.get("evidence_text") in chunk_text  # must be verbatim from THIS chunk
    ]

    return {
        "entities": valid_items("entities", validate_entity),
        "relationships": valid_items("relationships", validate_reln),
        "claims": claims,
    }


def extract_all(client, chunk_text: str) -> dict:
    """Single-chunk extraction (also used as fallback when a batch fails)."""
    prompt = build_combined_prompt(chunk_text)
    response_text = generate_text(client, prompt, config=JSON_CONFIG)

    try:
        data = _parse_json(response_text)
    except json.JSONDecodeError as exc:
        raise ValueError("Gemini returned invalid JSON") from exc

    if not isinstance(data, dict):
        raise ValueError("Gemini response must be a JSON object")

    for key in ("entities", "relationships", "claims"):
        if key not in data or not isinstance(data[key], list):
            raise ValueError(f"Invalid or missing '{key}' in Gemini response")

    return _clean(data, chunk_text)


def build_batch_prompt(chunks: list) -> str:
    instructions = build_combined_prompt("[CHUNKS ARE LISTED BELOW]")
    body = "\n\n".join(
        f"### CHUNK c{i}\n{c['text']}" for i, c in enumerate(chunks)
    )
    return (
        f"{instructions}\n\n"
        "IMPORTANT OVERRIDE: the instructions above describe ONE chunk. "
        f"Here you get {len(chunks)} chunks. Treat each independently, never "
        "mix facts across chunks, and evidence_text must be copied verbatim "
        "from its own chunk. Return ONLY JSON in this shape: "
        '{"results": [{"chunk": "c0", "entities": [...], '
        '"relationships": [...], "claims": [...]}, ...]}\n\n'
        f"{body}"
    )


def extract_batch(client, chunks: list) -> list:
    """
    One LLM call for several chunks.
    Returns one cleaned dict per input chunk, in order.
    Raises if the output is unusable so the caller can fall back.
    """
    text = generate_text(
        client, build_batch_prompt(chunks), config=JSON_CONFIG
    )
    data = _parse_json(text)

    if not isinstance(data, dict) or not isinstance(data.get("results"), list):
        raise ValueError("Batch response has no 'results' list")

    expected_labels = {f"c{i}" for i in range(len(chunks))}
    by_label = {}

    for result in data["results"]:
        if not isinstance(result, dict):
            raise ValueError("Batch contains an invalid result")

        label = result.get("chunk")

        if label not in expected_labels:
            raise ValueError(f"Unexpected batch chunk label: {label}")

        if label in by_label:
            raise ValueError(f"Duplicate batch chunk label: {label}")

        for key in ("entities", "relationships", "claims"):
            if key not in result or not isinstance(result[key], list):
                raise ValueError(
                    f"Invalid or missing '{key}' for chunk {label}"
                )

        by_label[label] = result

    if set(by_label) != expected_labels:
        raise ValueError("Batch response does not contain every input chunk")

    return [
        _clean(by_label[f"c{i}"], chunk["text"])
        for i, chunk in enumerate(chunks)
    ]
