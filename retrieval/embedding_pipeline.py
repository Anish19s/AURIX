import logging
import math
import os
import random
import re
import threading
import time

from retrieval.embedding_client import generate_embedding

logger = logging.getLogger(__name__)

EMBEDDING_DIMENSIONS = 768
EMBEDDING_REQUESTS_PER_MINUTE = int(os.getenv("EMBEDDING_RPM_LIMIT", "12"))
EMBEDDING_MAX_RETRIES = int(os.getenv("EMBEDDING_MAX_RETRIES", "4"))
EMBEDDING_RETRY_BASE_SECONDS = float(os.getenv("EMBEDDING_RETRY_BASE_SECONDS", "2"))
EMBEDDING_RETRY_MAX_SECONDS = float(os.getenv("EMBEDDING_RETRY_MAX_SECONDS", "60"))


class EmbeddingDailyQuotaExceeded(Exception):
    pass


_limiter_lock = threading.Lock()
_last_request_monotonic = 0.0


def _wait_for_request_spacing():
    global _last_request_monotonic
    interval = 60.0 / max(EMBEDDING_REQUESTS_PER_MINUTE, 1)
    with _limiter_lock:
        delay = _last_request_monotonic + interval - time.monotonic()
        if delay > 0:
            time.sleep(delay)
        _last_request_monotonic = time.monotonic()


def _status_code(exc):
    code = getattr(exc, "code", None)
    if code is not None:
        return code
    match = re.search(r"HTTP\s+(429|500|502|503|504)", str(exc), re.IGNORECASE)
    return int(match.group(1)) if match else None


def _retry_delay(exc, attempt):
    message = str(exc)
    retry_match = re.search(r"retry.{0,20}(?:in\s*)?([0-9.]+)s", message, re.IGNORECASE)
    if retry_match:
        return min(float(retry_match.group(1)), EMBEDDING_RETRY_MAX_SECONDS)

    code = _status_code(exc)
    if code == 429:
        delay = 60.0
    else:
        delay = min(EMBEDDING_RETRY_BASE_SECONDS * (2 ** attempt), EMBEDDING_RETRY_MAX_SECONDS)
    return delay + random.uniform(0, min(delay * 0.25, 15))


def validate_embedding(embedding) -> list:
    if not isinstance(embedding, (list, tuple)):
        raise ValueError("Gemini embedding response must be a list or tuple")
    if len(embedding) != EMBEDDING_DIMENSIONS:
        raise ValueError(
            f"Gemini embedding dimension mismatch: expected {EMBEDDING_DIMENSIONS}, got {len(embedding)}"
        )
    if not all(isinstance(value, (int, float)) and math.isfinite(float(value)) for value in embedding):
        raise ValueError("Gemini embedding contains a non-numeric or non-finite value")
    return list(embedding)


def generate_embedding_with_retry(client, text: str, max_retries=None):
    attempts = EMBEDDING_MAX_RETRIES if max_retries is None else max_retries
    if attempts < 1:
        raise ValueError("EMBEDDING_MAX_RETRIES must be at least 1")

    for attempt in range(attempts):
        try:
            _wait_for_request_spacing()
            embedding = generate_embedding(client, text, "RETRIEVAL_DOCUMENT")
            return validate_embedding(embedding)
        except EmbeddingDailyQuotaExceeded:
            raise
        except Exception as exc:
            message = str(exc)
            if "PerDay" in message or "per day" in message.lower():
                raise EmbeddingDailyQuotaExceeded(message) from exc

            code = _status_code(exc)
            if code not in (429, 500, 502, 503, 504):
                raise

            if attempt == attempts - 1:
                raise

            delay = _retry_delay(exc, attempt)
            logger.warning(
                "Embedding Gemini HTTP %s. Retrying in %.1f seconds (attempt %s/%s).",
                code,
                delay,
                attempt + 1,
                attempts,
            )
            time.sleep(delay)


def fetch_unembedded_evidence(tx, document_id: str | None = None) -> list:
    if document_id:
        query = '''
            MATCH (evidence:evidence)
            WHERE evidence.embedding IS NULL AND evidence.document_id = $document_id
            RETURN evidence.evidence_id AS evidence_id,
                   evidence.text AS text
        '''
        result = tx.run(query, document_id=document_id)
    else:
        query = '''
            MATCH (evidence:evidence)
            WHERE evidence.embedding IS NULL
            RETURN evidence.evidence_id AS evidence_id,
                   evidence.text AS text
        '''
        result = tx.run(query)

    return result.data()


def count_evidence_embeddings(tx, document_id: str | None = None) -> dict:
    if document_id:
        result = tx.run(
            '''
            MATCH (evidence:evidence)
            WHERE evidence.document_id = $document_id
            RETURN sum(CASE WHEN evidence.embedding IS NULL THEN 0 ELSE 1 END) AS embedded,
                   sum(CASE WHEN evidence.embedding IS NULL THEN 1 ELSE 0 END) AS remaining
            ''',
            document_id=document_id,
        )
    else:
        result = tx.run(
            '''
            MATCH (evidence:evidence)
            RETURN sum(CASE WHEN evidence.embedding IS NULL THEN 0 ELSE 1 END) AS embedded,
                   sum(CASE WHEN evidence.embedding IS NULL THEN 1 ELSE 0 END) AS remaining
            '''
        )
    record = result.single()
    return record.data() if record is not None else {"embedded": 0, "remaining": 0}


def save_evidence_embedding(tx, evidence_id: str, embedding: list) -> bool:
    query = '''
        MATCH (evidence:evidence)
        WHERE evidence.evidence_id=$evidence_id
          AND evidence.embedding IS NULL
        SET evidence.embedding=$embedding
        RETURN evidence.evidence_id AS evidence_id
    '''
    record = tx.run(query, evidence_id=evidence_id, embedding=embedding).single()
    return record is not None


def embed_all_evidence(driver, client, document_id: str | None = None) -> dict:
    processed = 0
    failed = 0
    skipped = 0
    concurrent_skipped = 0

    with driver.session() as session:
        fin = session.execute_read(fetch_unembedded_evidence, document_id)

        status = session.execute_read(count_evidence_embeddings, document_id)
        if isinstance(status, dict):
            skipped = int(status.get("embedded", 0))

        remaining_initial = len(fin)
        logger.info(
            "[Embeddings] Starting document_id=%s; remaining=%s embedded=%s",
            document_id or "ALL",
            remaining_initial,
            skipped,
        )

        for index, evidence in enumerate(fin, start=1):
            try:
                embedding = validate_embedding(
                    generate_embedding_with_retry(client, evidence["text"])
                )
                write_occurred = session.execute_write(
                    save_evidence_embedding,
                    evidence["evidence_id"],
                    embedding,
                )
                if write_occurred:
                    processed += 1
                    logger.info(
                        "[Embeddings] Processed %s/%s; evidence_id=%s",
                        index,
                        remaining_initial,
                        evidence["evidence_id"],
                    )
                else:
                    skipped += 1
                    concurrent_skipped += 1
                    logger.info(
                        "[Embeddings] Skipped concurrent write %s/%s; evidence_id=%s",
                        index,
                        remaining_initial,
                        evidence["evidence_id"],
                    )
            except EmbeddingDailyQuotaExceeded:
                logger.error("[Embeddings] Daily Gemini quota exceeded; stopping safely.")
                failed += remaining_initial - index + 1
                break
            except Exception as exc:
                failed += 1
                logger.exception(
                    "[Embeddings] Failed evidence_id=%s (%s/%s)",
                    evidence["evidence_id"],
                    index,
                    remaining_initial,
                )

        remaining = remaining_initial - processed - concurrent_skipped
        logger.info(
            "[Embeddings] Summary processed=%s embedded=%s skipped=%s failed=%s remaining=%s",
            processed,
            processed,
            skipped,
            failed,
            remaining,
        )

    return {
        "processed": processed,
        "embedded": processed,
        "skipped": skipped,
        "failed": failed,
        "remaining": remaining,
    }

