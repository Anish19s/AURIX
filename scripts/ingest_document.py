import argparse
from ingestion.utils import calculate_file_hash
import json
import logging
import os
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
import hashlib
from ingestion.pipelines.pdf_ingestion import ingest_pdf
from ingestion.pipelines.chunk_extraction import (
    make_batches,
    extract_batch_data
)
from ingestion.extraction.llm_client import (
    create_gemini_client,
    GeminiDailyQuotaExceeded
)
from ingestion.selectors.chunk_selector import select_chunks
from ingestion.neo4j_client import create_neo4j_driver
from ingestion.persistence.document_persistence import persist_document
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

CHECKPOINT_DIR = Path("datasets/checkpoints")
EXTRACTION_WORKERS = int(os.getenv("EXTRACTION_WORKERS", "2"))
EXTRACTION_BATCH_SIZE = int(os.getenv("EXTRACTION_BATCH_SIZE", "8"))
EXTRACTION_MAX_CHARS = int(os.getenv("EXTRACTION_MAX_CHARS", "24000"))


def load_checkpoint(checkpoint_path: Path) -> dict:
    if checkpoint_path.exists():
        with checkpoint_path.open("r", encoding="utf-8") as file:
            return json.load(file)

    return {
        "document_id": None,
        "completed_chunks": {},
        "skipped_chunks": [],
        "failed_chunks": {}
    }


def save_checkpoint(checkpoint_path: Path, checkpoint: dict) -> None:
    checkpoint_path.parent.mkdir(parents=True, exist_ok=True)

    temp_path = checkpoint_path.with_suffix(".tmp")

    with temp_path.open("w", encoding="utf-8") as file:
        json.dump(checkpoint, file, indent=2)
        file.flush()
        os.fsync(file.fileno())

    temp_path.replace(checkpoint_path)


def _hash_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def extract_with_checkpoint(document: dict, client, checkpoint_path: Path) -> dict:
    checkpoint = load_checkpoint(checkpoint_path)

    document_id = document["document_id"]
    chunks = document["chunks"]

    if checkpoint["document_id"] not in (None, document_id):
        raise ValueError("Checkpoint belongs to a different document.")

    checkpoint["document_id"] = document_id
    completed = checkpoint["completed_chunks"]
    failed_chunks = checkpoint.setdefault("failed_chunks", {})

    # Select chunks before extraction
    selection = select_chunks(chunks)
    selected_chunks = selection["selected"]

    checkpoint["skipped_chunks"] = selection["skipped"]
    checkpoint["selection"] = {
        "total_chunks": selection["total_chunks"],
        "selected_count": selection["selected_count"],
        "skipped_count": selection["skipped_count"]
    }
    save_checkpoint(checkpoint_path, checkpoint)

    logger.info(
        "Selected %s/%s chunks for extraction.",
        len(selected_chunks),
        len(chunks)
    )

    # Verify already-completed chunks, collect the ones still pending
    pending = []
    for chunk in selected_chunks:
        chunk_id = chunk["chunk_id"]
        chunk_hash = _hash_text(chunk["text"])

        if chunk_id in completed:
            if completed[chunk_id].get("chunk_hash") != chunk_hash:
                raise ValueError(
                    f"Checkpoint content mismatch for chunk: {chunk_id}"
                )
            continue

        pending.append(chunk)

    logger.info(
        "%s chunks already done, %s pending.",
        len(selected_chunks) - len(pending),
        len(pending)
    )

    batches = make_batches(
        pending,
        max_chunks=EXTRACTION_BATCH_SIZE,
        max_chars=EXTRACTION_MAX_CHARS,
    )
    logger.info(
        "Extracting %s chunks in %s batches (%s workers).",
        len(pending), len(batches), EXTRACTION_WORKERS
    )

    chunk_errors = []

    if batches:
        pool = ThreadPoolExecutor(max_workers=EXTRACTION_WORKERS)
        futures = {
            pool.submit(extract_batch_data, client, batch): batch
            for batch in batches
        }

        done_count = 0

        try:
            for future in as_completed(futures):
                batch = futures[future]

                try:
                    batch_results = future.result()

                    for result in batch_results:
                        chunk_id = result["metadata"]["chunk_id"]
                        result["chunk_hash"] = _hash_text(
                            result["metadata"]["text"]
                        )
                        completed[chunk_id] = result
                        failed_chunks.pop(chunk_id, None)

                    logger.info("Batch completed successfully.")

                except GeminiDailyQuotaExceeded:
                    raise
                except Exception as exc:
                    failed_ids = [chunk["chunk_id"] for chunk in batch]
                    for chunk_id in failed_ids:
                        failed_chunks[chunk_id] = {
                            "error": str(exc),
                            "round": "initial",
                        }
                    chunk_errors.append({
                        "chunk_ids": failed_ids,
                        "error": str(exc)
                    })
                    logger.error(
                        "Batch failed for chunks %s: %s",
                        failed_ids,
                        exc
                    )

                save_checkpoint(checkpoint_path, checkpoint)

                done_count += 1
                logger.info(
                    "Batch %s/%s processed.",
                    done_count,
                    len(batches)
                )

        finally:
            pool.shutdown(wait=True)
            
        # Retry failed chunks in up to two additional rounds.
    for retry_round in range(1, 3):
        retry_chunks = [
            chunk for chunk in pending
            if chunk["chunk_id"] not in completed
        ]

        if not retry_chunks:
            break

        retry_batches = make_batches(
            retry_chunks,
            max_chunks=EXTRACTION_BATCH_SIZE,
            max_chars=EXTRACTION_MAX_CHARS,
        )

        logger.info(
            "Retry round %s: retrying %s chunks in %s batches.",
            retry_round,
            len(retry_chunks),
            len(retry_batches)
        )

        with ThreadPoolExecutor(
            max_workers=EXTRACTION_WORKERS
        ) as retry_pool:

            retry_futures = {
                retry_pool.submit(
                    extract_batch_data, client, batch
                ): batch
                for batch in retry_batches
            }

            for future in as_completed(retry_futures):
                batch = retry_futures[future]

                try:
                    batch_results = future.result()

                    for result in batch_results:
                        chunk_id = result["metadata"]["chunk_id"]
                        result["chunk_hash"] = _hash_text(
                            result["metadata"]["text"]
                        )
                        completed[chunk_id] = result
                        failed_chunks.pop(chunk_id, None)

                    logger.info("Retry batch succeeded.")

                except GeminiDailyQuotaExceeded:
                    raise
                except Exception as exc:
                    failed_ids = [chunk["chunk_id"] for chunk in batch]
                    for chunk_id in failed_ids:
                        failed_chunks[chunk_id] = {
                            "error": str(exc),
                            "round": retry_round,
                        }
                    logger.error(
                        "Retry batch failed for chunks %s: %s",
                        failed_ids,
                        exc
                    )

                save_checkpoint(checkpoint_path, checkpoint)
    # Persist only if every selected chunk succeeded (same rule as before)
    missing = [
        c["chunk_id"] for c in selected_chunks
        if c["chunk_id"] not in completed
    ]
    if missing:
        for err in chunk_errors:
            logger.error("Chunk failed: %s", err)
        raise RuntimeError(
            f"{len(missing)} chunks failed extraction. "
            "Progress is saved, rerun to retry only those."
        )

    results = [
        completed[chunk["chunk_id"]]
        for chunk in selected_chunks
    ]

    return {
        **{key: value for key, value in document.items() if key != "chunks"},
        "extraction": {
            "results": results,
            "errors": [],
            "skipped": selection["skipped"],
            "selection": checkpoint["selection"]
        }
    }


def ingest_and_persist(
    file_path: str,
    document_id: str,
    source_url: str,
    source_metadata: dict
) -> dict:

    logger.info("Starting ingestion: %s", source_metadata.get("title"))

    # 1. Parse PDF and generate deterministic chunks
    document = ingest_pdf(file_path, document_id=document_id)

    document["document_id"] = document_id
    document["source_url"] = source_url
    document["source_metadata"] = source_metadata

    logger.info("Total chunks: %s", len(document["chunks"]))

    # 2. Extract with resumable checkpoints
    client = create_gemini_client()

    checkpoint_path = CHECKPOINT_DIR / f"{document_id}.json"

    try:
        extracted_document = extract_with_checkpoint(
            document,
            client,
            checkpoint_path
        )
    except GeminiDailyQuotaExceeded:
        logger.warning(
            "Gemini daily quota exhausted. Progress saved. "
            "Resume this document after quota resets."
        )
        return {"status": "paused", "reason": "daily_quota_exceeded"}

    # 3. Persist only after every chunk succeeds
    logger.info("Extraction complete. Persisting to Neo4j.")

    driver = create_neo4j_driver()

    try:
        result = persist_document(driver, extracted_document)
        logger.info("Document successfully persisted.")
        logger.info("Persistence summary: %s", result)
        return result

    finally:
        driver.close()


def persist_checkpoint_only(document_id: str, source_url: str, source_metadata: dict) -> dict:
    """Persist a completed checkpoint without parsing PDF or calling Gemini."""
    checkpoint_path = CHECKPOINT_DIR / f"{document_id}.json"
    checkpoint = load_checkpoint(checkpoint_path)

    if checkpoint.get("document_id") != document_id:
        raise ValueError("Checkpoint document ID mismatch.")

    completed = checkpoint.get("completed_chunks", {})
    if not isinstance(completed, dict):
        raise ValueError("Checkpoint completed_chunks must be a dictionary.")

    results = list(completed.values())
    if not results:
        raise RuntimeError("Checkpoint contains no completed extraction results.")

    file_name = source_metadata.get("title") or f"{document_id}.pdf"
    extracted_document = {
        "document_id": document_id,
        "source_url": source_url,
        "source_metadata": source_metadata,
        "file_name": file_name,
        "metadata": {
            "title": source_metadata.get("title"),
            "author": source_metadata.get("publisher"),
        },
        "extraction": {
            "results": results,
            "errors": [],
            "skipped": checkpoint.get("skipped_chunks", []),
            "selection": checkpoint.get("selection", {}),
        },
    }

    logger.info(
        "[Neo4j] Reconstructing persistence from checkpoint: %s (%s chunks)",
        checkpoint_path,
        len(results),
    )

    driver = create_neo4j_driver()
    try:
        return persist_document(driver, extracted_document)
    finally:
        driver.close()


def main():
    parser = argparse.ArgumentParser(
        description="Resumable AURIX PDF ingestion"
    )

    parser.add_argument("--file")
    parser.add_argument("--url")
    parser.add_argument("--title")
    parser.add_argument("--publisher")
    parser.add_argument("--published-at")
    parser.add_argument("--document-id")
    parser.add_argument("--persist-only", action="store_true")
    parser.add_argument("--source-type", default="technical_report")

    args = parser.parse_args()

    if args.persist_only:
        if not args.document_id:
            raise ValueError("--document-id is required with --persist-only")

        source_metadata = {
            "title": args.title or "AI Index Report 2026",
            "publisher": args.publisher or "Stanford Institute for Human-Centered Artificial Intelligence",
            "published_at": args.published_at or "2026-04",
            "source_type": args.source_type,
        }
        persist_checkpoint_only(
            document_id=args.document_id,
            source_url=args.url or "https://hai.stanford.edu/assets/files/ai_index_report_2026.pdf",
            source_metadata=source_metadata,
        )
        return

    if not args.file:
        raise ValueError("--file is required without --persist-only")
    if not args.url or not args.title or not args.publisher or not args.published_at:
        raise ValueError("--url, --title, --publisher, and --published-at are required")

    document_id = calculate_file_hash(args.file)
    source_metadata = {
        "title": args.title,
        "publisher": args.publisher,
        "published_at": args.published_at,
        "source_type": args.source_type,
    }

    ingest_and_persist(
        file_path=args.file,
        document_id=document_id,
        source_url=args.url,
        source_metadata=source_metadata,
    )


if __name__ == "__main__":
    main()