"""Drive sequential ingestion of documents via scripts/ingest_one.py.

Each entry: (file, url, title, publisher, published_at, source_type).
Uses existing checkpoints for resumability and propagates failures.
"""
import json
import subprocess
import sys
from pathlib import Path

def main():
    with open(sys.argv[1], "r") as f:
        docs = json.load(f)

    failures = 0

    for i, (file, url, title, publisher, published_at, source_type) in enumerate(docs, 1):
        if not Path(file).exists():
            print(f"[{i}] MISSING FILE: {file}", flush=True)
            failures += 1
            continue

        print(f"[{i}/{len(docs)}] INGEST: {file}", flush=True)

        rc = subprocess.call(
            [
                sys.executable, "-u", "scripts/ingest_one.py",
                "--file", file,
                "--url", url,
                "--title", title,
                "--publisher", publisher,
                "--published-at", published_at,
                "--source-type", source_type,
                "--workers", "4",
                "--batch-size", "8",
            ],
        )

        print(f"[{i}] exit={rc} {file}", flush=True)

        if rc != 0:
            failures += 1
            print(f"[{i}] FAILED — will need retry: {file}", flush=True)

    print(
        f"\nBATCH SUMMARY: {len(docs) - failures}/{len(docs)} successful, "
        f"{failures} failed.",
        flush=True,
    )

    if failures:
        raise SystemExit(1)


if __name__ == "__main__":
    main()