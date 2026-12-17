from ingestion.extraction.combined_extractor import extract_all,extract_batch
from ingestion.extraction.llm_client import GeminiDailyQuotaExceeded
from ingestion.selectors.chunk_selector import select_chunks


def validate_chunk(chunk_data: dict) -> None:
    required_fields = [
        'text', 'document_id', 'chunk_id', 'chunk_index', 'page_number'
    ]
    for field in required_fields:
        if field not in chunk_data:
            raise ValueError(f'Missing required field: {field}')
    if not isinstance(chunk_data['text'], str):
        raise ValueError('Chunk text must be a string')
    if not chunk_data['text'].strip():
        raise ValueError('Chunk text cannot be empty')


def extract_chunk_data(client, chunk_data) -> dict:
    validate_chunk(chunk_data)
    extraction = extract_all(client, chunk_data['text'])

    metadata = {
        'document_id': chunk_data['document_id'],
        'chunk_id': chunk_data['chunk_id'],
        'chunk_index': chunk_data['chunk_index'],
        'page_number': chunk_data['page_number'],
        'text': chunk_data['text']
    }

    return {
        'entities': extraction['entities'],
        'claims': extraction['claims'],
        'relationships': extraction['relationships'],
        'metadata': metadata
    }


def extract_document_chunks(client, chunks) -> dict:
    selection = select_chunks(chunks)
    fin = []
    errors = []

    for c in selection['selected']:
        try:
            fin.append(extract_chunk_data(client, c))
        except GeminiDailyQuotaExceeded:
            raise
        except Exception as e:
            errors.append({
                'chunk_index': c.get('chunk_index'),
                'chunk_id': c.get('chunk_id'),
                'error_type': type(e).__name__,
                'error': str(e)
            })

    return {
        'results': fin,
        'errors': errors,
        'skipped': selection['skipped'],
        'selection': {
            'total_chunks': selection['total_chunks'],
            'selected_count': selection['selected_count'],
            'skipped_count': selection['skipped_count']
        }
    }


def extract_ingested_document(client, document: dict) -> dict:
    if not isinstance(document, dict):
        raise TypeError('Document must be a dictionary')

    chunks = document.get('chunks')
    if not isinstance(chunks, list):
        raise ValueError('Document must contain a list of chunks')

    extraction = extract_document_chunks(client, chunks)

    return {
        **{key: value for key, value in document.items() if key != 'chunks'},
        'extraction': extraction
    }

def make_batches(chunks: list, max_chunks: int = 8, max_chars: int = 24000) -> list:
    """Group chunks by count and conservative prompt character budget.

    Character-based sizing is deliberately local and model-independent; it
    prevents a batch from becoming too large even when chunks vary in size.
    """
    if max_chunks < 1:
        raise ValueError("max_chunks must be at least 1")
    if max_chars < 1:
        raise ValueError("max_chars must be at least 1")

    batches = []
    current = []
    current_chars = 0

    for chunk in chunks:
        text = str(chunk.get("text", ""))
        text_chars = len(text)

        if current and (
            len(current) >= max_chunks
            or current_chars + text_chars > max_chars
        ):
            batches.append(current)
            current = []
            current_chars = 0

        # An individual oversized chunk is still sent alone instead of being
        # discarded or silently changed.
        if not current:
            current = [chunk]
            current_chars = text_chars
        else:
            current.append(chunk)
            current_chars += text_chars

    if current:
        batches.append(current)

    return batches


def extract_batch_data(client, batch: list) -> list:
    """Extract a batch, safely splitting when structured validation fails."""
    if not batch:
        return []

    for chunk in batch:
        validate_chunk(chunk)

    if len(batch) == 1:
        # Single chunk: direct path (avoids fragile batch JSON / provider OTPM limits)
        extraction = extract_all(client, batch[0]["text"])
        return [{
            "entities": extraction["entities"],
            "claims": extraction["claims"],
            "relationships": extraction["relationships"],
            "metadata": {
                "document_id": batch[0]["document_id"],
                "chunk_id": batch[0]["chunk_id"],
                "chunk_index": batch[0]["chunk_index"],
                "page_number": batch[0]["page_number"],
                "text": batch[0]["text"],
            },
        }]

    try:
        extractions = extract_batch(client, batch)
        if len(extractions) != len(batch):
            raise ValueError("Batch extraction returned an incorrect result count")

    except (ValueError, KeyError, TypeError) as exc:
        import logging

        logging.getLogger(__name__).warning(
            "Batch extraction failed validation: %s", exc
        )

        if len(batch) > 1:
            midpoint = len(batch) // 2
            return (
                extract_batch_data(client, batch[:midpoint])
                + extract_batch_data(client, batch[midpoint:])
            )

        extractions = [extract_all(client, batch[0]["text"])]

    except GeminiDailyQuotaExceeded:
        # Provider quota hit mid-batch: process each chunk individually so we
        # don't depend on fragile batch JSON (and the per-chunk fallback applies).
        import logging

        logging.getLogger(__name__).warning(
            "Quota during batch; falling back to per-chunk extraction."
        )
        extractions = [extract_all(client, chunk["text"]) for chunk in batch]

    results = []
    for chunk, extraction in zip(batch, extractions):
        results.append({
            "entities": extraction["entities"],
            "claims": extraction["claims"],
            "relationships": extraction["relationships"],
            "metadata": {
                "document_id": chunk["document_id"],
                "chunk_id": chunk["chunk_id"],
                "chunk_index": chunk["chunk_index"],
                "page_number": chunk["page_number"],
                "text": chunk["text"]
            }
        })

    return results