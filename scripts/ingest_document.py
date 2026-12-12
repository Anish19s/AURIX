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
EXTRACTION_WORKERS = int(os.getenv("EXTRACTION_WORKERS", "4"))


def load_checkpoint(checkpoint_path: Path) -> dict:
    if checkpoint_path.exists():
        with checkpoint_path.open("r", encoding="utf-8") as file:
            return json.load(file)

    return {
        "document_id": None,
        "completed_chunks": {}
    }


def save_checkpoint(checkpoint_path: Path, checkpoint: dict) -> None:
    checkpoint_path.parent.mkdir(parents=True, exist_ok=True)

    temp_path = checkpoint_path.with_suffix(".tmp")

    with temp_path.open("w", encoding="utf-8") as file:
        json.dump(checkpoint, file, indent=2)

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

    batches = make_batches(pending)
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

                    logger.info("Batch completed successfully.")

                except Exception as exc:
                    failed_ids = [
                        chunk["chunk_id"] for chunk in batch
                    ]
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

        retry_batches = make_batches(retry_chunks)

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

                    logger.info("Retry batch succeeded.")

                except Exception as exc:
                    logger.error(
                        "Retry batch failed: %s",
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


def main():
    parser = argparse.ArgumentParser(
        description="Resumable AURIX PDF ingestion"
    )

    parser.add_argument("--file", required=True)
    parser.add_argument("--url", required=True)
    parser.add_argument("--title", required=True)
    parser.add_argument("--publisher", required=True)
    parser.add_argument("--published-at", required=True)
    parser.add_argument(
        "--source-type",
        default="technical_report"
    )

    args = parser.parse_args()

    document_id = calculate_file_hash(args.file)

    source_metadata = {
        "title": args.title,
        "publisher": args.publisher,
        "published_at": args.published_at,
        "source_type": args.source_type
    }

    ingest_and_persist(
        file_path=args.file,
        document_id=document_id,
        source_url=args.url,
        source_metadata=source_metadata
    )


if __name__ == "__main__":
    main()