import argparse
from ingestion.utils import calculate_file_hash
import json
import logging
from pathlib import Path
import hashlib
from ingestion.pipelines.pdf_ingestion import ingest_pdf
from ingestion.pipelines.chunk_extraction import extract_chunk_data
from ingestion.extraction.llm_client import (
    create_gemini_client,
    GeminiDailyQuotaExceeded
)
from ingestion.neo4j_client import create_neo4j_driver
from ingestion.persistence.document_persistence import persist_document
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

CHECKPOINT_DIR = Path("datasets/checkpoints")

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

def extract_with_checkpoint(document: dict, client, checkpoint_path: Path) -> dict:
    checkpoint = load_checkpoint(checkpoint_path)

    document_id = document["document_id"]
    chunks = document["chunks"]

    if checkpoint["document_id"] not in (None, document_id):
        raise ValueError("Checkpoint belongs to a different document.")

    checkpoint["document_id"] = document_id
    completed = checkpoint["completed_chunks"]

    for index, chunk in enumerate(chunks):
        chunk_id = chunk["chunk_id"]

        chunk_hash = hashlib.sha256(
            chunk["text"].encode("utf-8")
        ).hexdigest()

        if chunk_id in completed:
            saved_hash = completed[chunk_id].get("chunk_hash")

            if saved_hash != chunk_hash:
                raise ValueError(
                    f"Checkpoint content mismatch for chunk: {chunk_id}"
                )

            logger.info(
                "Skipping completed chunk %s/%s",
                index + 1,
                len(chunks)
            )
            continue
            

        logger.info(
            "Extracting chunk %s/%s: %s",
            index + 1,
            len(chunks),
            chunk_id
        )

        result = extract_chunk_data(client, chunk)

        result["chunk_hash"] = chunk_hash
        completed[chunk_id] = result
        save_checkpoint(checkpoint_path, checkpoint)

    results = [
        completed[chunk["chunk_id"]]
        for chunk in chunks
    ]

    return {
        **{key: value for key, value in document.items() if key != "chunks"},
        "extraction": {
            "results": results,
            "errors": []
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
