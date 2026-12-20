import argparse
import os

from ingestion.extraction.llm_client import create_gemini_client

from ingestion.neo4j_client import create_neo4j_driver


def main():
    parser = argparse.ArgumentParser(description="Embed unembedded AURIX evidence nodes")
    parser.add_argument("--document-id", default=None)
    parser.add_argument("--rpm", type=int, default=int(os.getenv("EMBEDDING_RPM_LIMIT", "12")))
    parser.add_argument("--max-retries", type=int, default=int(os.getenv("EMBEDDING_MAX_RETRIES", "4")))
    parser.add_argument("--retry-base-seconds", type=float, default=float(os.getenv("EMBEDDING_RETRY_BASE_SECONDS", "2")))
    parser.add_argument("--retry-max-seconds", type=float, default=float(os.getenv("EMBEDDING_RETRY_MAX_SECONDS", "60")))
    args = parser.parse_args()

    os.environ["EMBEDDING_RPM_LIMIT"] = str(args.rpm)
    os.environ["EMBEDDING_MAX_RETRIES"] = str(args.max_retries)
    os.environ["EMBEDDING_RETRY_BASE_SECONDS"] = str(args.retry_base_seconds)
    os.environ["EMBEDDING_RETRY_MAX_SECONDS"] = str(args.retry_max_seconds)

    from retrieval.embedding_pipeline import embed_all_evidence

    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        raise ValueError("GEMINI_API_KEY is not set")

    client = create_gemini_client()
    driver = create_neo4j_driver()
    try:
        result = embed_all_evidence(
            driver, client, document_id=args.document_id
        )
        print(result, flush=True)

        if result["failed"] > 0 or result["remaining"] > 0:
            raise SystemExit(1)
    finally:
        driver.close()


if __name__ == "__main__":
    main()