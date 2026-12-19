#!/usr/bin/env python3
"""Ingest a single PDF end-to-end (extract via Groq fallback -> persist -> embed).

Usage:
  python scripts/ingest_one.py --file <path> --url <url> --title "..." \
      --publisher "..." --published-at YYYY-MM --source-type <type>

Extraction is resumable via datasets/checkpoints/<sha256>.json. The script can
be re-run safely: completed chunks are skipped, and once all chunks succeed the
document is persisted to Neo4j, then embedded.
"""
import argparse
import hashlib
import os
import subprocess
import sys


def sha256(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def env_with(**overrides):
    e = dict(os.environ)
    e["PYTHONPATH"] = os.path.abspath(".")
    e.update(overrides)
    return e


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--file", required=True)
    ap.add_argument("--url", required=True)
    ap.add_argument("--title", required=True)
    ap.add_argument("--publisher", required=True)
    ap.add_argument("--published-at", required=True)
    ap.add_argument("--source-type", default="technical_report")
    ap.add_argument("--workers", default="1")
    ap.add_argument("--batch-size", default="1")
    args = ap.parse_args()

    document_id = sha256(args.file)
    env = env_with(EXTRACTION_WORKERS=args.workers,
                   EXTRACTION_BATCH_SIZE=args.batch_size)

    def extract():
        return subprocess.call(
            [sys.executable, "-u", "scripts/ingest_document.py",
             "--file", args.file, "--url", args.url, "--title", args.title,
             "--publisher", args.publisher,
             "--published-at", args.published_at,
             "--source-type", args.source_type],
            env=env,
        )

    print(f"=== Ingesting {os.path.basename(args.file)} (id={document_id[:12]}...) ===",
          flush=True)
    rc = extract()
    if rc != 0:
        print(f"ERROR: Extraction/persistence failed (exit code {rc}).", flush=True)
        sys.exit(rc)

    

    print(f"=== Embedding {document_id[:12]}... ===", flush=True)
    embed_rc = subprocess.call(
        [sys.executable, "-u", "scripts/test_neo4j_gemini.py",
         "--document-id", document_id],
        env=env,
    )

    if embed_rc != 0:
        print(f"ERROR: Embedding failed (exit code {embed_rc}).", flush=True)
        sys.exit(embed_rc)

    print("=== Ingestion completed successfully ===", flush=True)


if __name__ == "__main__":
    main()