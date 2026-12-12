import re


def normalize_text(text: str) -> str:
    return re.sub(r'\s+', ' ', text).strip().lower()


def select_chunks(chunks: list) -> dict:
    '''
    Select chunks for semantic extraction.
    Original chunks are never modified or deleted.
    '''
    selected = []
    skipped = []
    seen_normalized = set()

    for chunk in chunks:
        text = chunk.get('text', '').strip()
        normalized = normalize_text(text)

        reason = None

        if not text:
            reason = 'empty_chunk'
        elif len(normalized) < 80:
            reason = 'very_short_chunk'
        elif normalized in seen_normalized:
            reason = 'duplicate_chunk'

        if reason:
            skipped.append({
                'chunk_id': chunk.get('chunk_id'),
                'chunk_index': chunk.get('chunk_index'),
                'reason': reason
            })
        else:
            seen_normalized.add(normalized)
            selected.append(chunk)

    return {
        'selected': selected,
        'skipped': skipped,
        'total_chunks': len(chunks),
        'selected_count': len(selected),
        'skipped_count': len(skipped)
    }
