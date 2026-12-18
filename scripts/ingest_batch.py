#!/usr/bin/env python3
"""Drive ingestion of a list of documents sequentially via scripts/ingest_one.py.

Each entry: (file, url, title, publisher, published_at, source_type)
Skips files already present in Neo4j (by sha256).
"""
import hashlib
import json
import subprocess
import sys
from pathlib import Path

from ingestion.neo4j_client import create_neo4j_driver


def sha256(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def neo4j_ids() -> set:
    driver = create_neo4j_driver()
    try:
        with driver.session() as session:
            return {row["id"] for row in session.run("MATCH (s:source) RETURN s.source_id AS id")}
    finally:
        driver.close()


def main():
    # document list: (file, url, title, publisher, published_at, source_type)
    docs = json.load(open(sys.argv[1]))

    done_ids = neo4j_ids()
    for i, (file, url, title, publisher, published_at, source_type) in enumerate(docs, 1):
        if not Path(file).exists():
            print(f"[{i}] MISSING FILE: {file}", flush=True)
            continue
        did = sha256(file)
        if did in done_ids:
            print(f"[{i}] SKIP (in Neo4j): {file}", flush=True)
            continue
        print(f"[{i}/{len(docs)}] INGEST: {file}", flush=True)
        rc = subprocess.call(
            [sys.executable, "-u", "scripts/ingest_one.py",
             "--file", file, "--url", url, "--title", title,
             "--publisher", publisher, "--published-at", published_at,
             "--source-type", source_type, "--workers", "4", "--batch-size", "8"],
        )
        print(f"[{i}] exit={rc} {file}", flush=True)
        # refresh set
        done_ids = neo4j_ids()


if __name__ == "__main__":
    main()