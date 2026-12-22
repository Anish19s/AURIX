from google.genai import types

# In-process embedding cache keyed by (text, task_type).  Avoids redundant
# embedding API calls when the same query text is embedded multiple times
# (e.g. across research tasks or re-runs).
_embedding_cache: dict[str, list] = {}


def generate_embedding(client, text: str, task_type: str = "RETRIEVAL_DOCUMENT") -> list:
    cache_key = f"{task_type}:{text}"
    if cache_key in _embedding_cache:
        return _embedding_cache[cache_key]

    config = types.EmbedContentConfig(
        output_dimensionality=768,
        task_type=task_type
    )
    fin = client.models.embed_content(
        model="gemini-embedding-001",
        contents=text,
        config=config
    )
    values = fin.embeddings[0].values
    _embedding_cache[cache_key] = values
    return values


def clear_embedding_cache() -> None:
    """Clear the embedding cache (useful for testing)."""
    _embedding_cache.clear()