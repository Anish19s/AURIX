# AURIX Document Ingestion Pipeline — Technical Documentation

**Scope:** this document describes the actual AURIX ingestion implementation as found in the repository at the time of writing. It is documentation-only. It does not describe an idealized design, and it does not list ingested documents, titles, source URLs, or queue contents.

**Source-of-truth rule:** where this document and the code differ, the code wins. The implementation has several alternate, legacy, or partially wired paths; those are called out explicitly.

---

## 1. Architecture overview

AURIX ingestion is a Python pipeline that turns a PDF file into structured knowledge-graph data in Neo4j. The main path is:

1. Obtain a local PDF and metadata.
2. Parse PDF pages with PyMuPDF.
3. Clean page text and chunk it into deterministic chunks.
4. Select extraction-worthy chunks.
5. Send chunks to an LLM in batches or one at a time.
6. Parse and validate JSON output for entities, relationships, and claims.
7. Persist completed chunks to a checkpoint.
8. Only after every selected chunk succeeds, persist source, entities, relationships, claims, evidence, and provenance links to Neo4j.
9. Optionally generate embeddings for evidence and store them on evidence nodes.
10. Optionally use a Neo4j vector index for retrieval.

There are three practical execution entry points:

| Entry point | What it does | Embedding? | Registry update? |
|---|---|---|---|
| `scripts/ingest_document.py` | Parses a local PDF, extracts, checkpoints, persists to Neo4j. | No | No |
| `scripts/ingest_one.py` | Calls `ingest_document.py`, then runs the embedding script. | Yes | No |
| `scripts/ingest_batch.py` | Sequentially calls `ingest_one.py` for each JSON queue entry. | Yes, via `ingest_one.py` | No |
| `ingestion/pipelines/pdf_ingestion.py::ingest_pdf_from_url` | Downloads a PDF, registers/updates the JSON registry, parses/cleans/chunks it. | No | Yes, but only to `downloaded`/`processing`/`processed`/`failed`; it does not extract or persist to Neo4j. |

Important consequence: the JSON registry is **not** the authoritative record of completed Neo4j ingestion. The main local-file path does not update it. `ingest_pdf_from_url` marks a document `processed` after parsing/chunking, not after extraction/persistence. Neo4j source nodes and checkpoints are the more direct evidence of actual work.

### 1.1 End-to-end flow

```mermaid
flowchart TD
    A[Source / external queue] --> B{Entry point}
    B -->|local file| C[ingest_document.py]
    B -->|local file + embedding| D[ingest_one.py]
    B -->|JSON batch| E[ingest_batch.py]
    E --> D
    B -->|URL| F[ingest_pdf_from_url]
    F --> G[download_pdf]
    G --> H[register/update JSON registry]
    F --> I[parse/clean/chunk]
    C --> J[parse_pdf]
    D --> J
    I --> J
    J --> K[clean_text]
    K --> L[text_chunker]
    L --> M[select_chunks]
    M --> N[make_batches]
    N --> O[LLM extraction]
    O --> P[JSON parse and validation]
    P --> Q{Checkpoint state}
    Q -->|completed chunk| R[Skip]
    Q -->|pending| S[Extract]
    S --> T[Save checkpoint atomically]
    T --> U{All selected chunks complete?}
    U -->|no| S
    U -->|yes| V[persist_document]
    V --> W[Neo4j stages]
    W --> X[Source, entities, relationships, claims, evidence, links]
    D --> Y[embed_all_evidence]
    X --> Y
    Y --> Z[evidence.embedding]
    Z --> AA[Neo4j vector index / retrieval]
```

### 1.2 Main modules

| Area | Primary module/file |
|---|---|
| Single-document extraction and persistence | `scripts/ingest_document.py` |
| Single document plus embedding | `scripts/ingest_one.py` |
| Batch driver | `scripts/ingest_batch.py` |
| PDF parsing/cleaning/chunking | `ingestion/pipelines/pdf_ingestion.py`, `ingestion/parsers/pdf_parser.py`, `ingestion/cleaners/text_cleaner.py`, `ingestion/chunkers/text_chunker.py` |
| URL download/registry | `ingestion/collectors/pdf_collector.py`, `ingestion/document_registry.py`, `ingestion/pipelines/pdf_ingestion.py` |
| Chunk selection/batching | `ingestion/selectors/chunk_selector.py`, `ingestion/pipelines/chunk_extraction.py` |
| LLM extraction/provider client | `ingestion/extraction/combined_extractor.py`, `ingestion/extraction/llm_client.py` |
| Prompts/schemas | `ingestion/extractors/prompts.py`, `ingestion/extractors/*_schema.py` |
| Neo4j persistence | `ingestion/persistence/document_persistence.py` and stage modules under `ingestion/persistence/` |
| Checkpoints | `scripts/ingest_document.py` |
| Embeddings | `retrieval/embedding_client.py`, `retrieval/embedding_pipeline.py`, `scripts/test_neo4j_gemini.py` |
| Vector retrieval | `retrieval/vector_retriever.py`, `retrieval/hybrid_retriever.py` |
| Neo4j driver | `ingestion/neo4j_client.py` |

There are unused/duplicate modules in the repository, including a nested `ingestion/persistence/persistence/` tree and nested relationship/entity/claim/evidence copies. The active pipeline imports from the top-level `ingestion/persistence/...` paths. These duplicates are not part of the active call graph and should be treated as dead/legacy code until proven otherwise.

---

## 2. Complete pipeline stages

### 2.1 Source discovery and queue selection

There is no automatic filesystem watcher or queue-claim service in the ingestion code. Practical entry points are:

- `scripts/ingest_batch.py` reads a JSON array. Each element is expected to be a six-item sequence: `(file, url, title, publisher, published_at, source_type)`. It iterates sequentially, skips missing local files, and calls `ingest_one.py` for each entry. It does not download from URLs, query Neo4j, or check the JSON registry before starting.
- `scripts/ingest_document.py` is a single-document CLI. It requires a local `--file` and metadata including `--url`, but it does not fetch the URL; the URL is stored as source metadata.
- `scripts/ingest_one.py` is a single-document wrapper with the same requirement for a local file.
- `ingestion/pipelines/pdf_ingestion.py::ingest_pdf_from_url` is the only code path that downloads from a URL. It is not called by the other scripts.

Queue state is therefore external to the pipeline. Checkpoints and the JSON registry provide partial state, but there is no queue table, claim mechanism, retry counter, or status transition service. `ingest_batch.py` prints failures and exits nonzero if any entry failed; it does not stop on the first failure.

### 2.2 Document validation and registration

`ingest_document.py` validates the CLI inputs: `--file` is required; `--url`, `--title`, `--publisher`, and `--published-at` are required. It computes the document ID as the SHA-256 of the local file. It does not verify that the file is a PDF before parsing; `parse_pdf` does that later.

`ingest_pdf_from_url` validates the URL scheme/host in `download_pdf`, downloads, computes the SHA-256, and updates the JSON registry. Registration behavior:

- `register_document` loads `datasets/processed/document_registry.json`, returns the existing record if the `document_id` is present, otherwise appends and saves.
- `update_registry` sets `processing_status` for a known ID, or returns `False` if absent.
- `ingest_pdf_from_url` writes `downloaded`, then `processing`, then `processed` after `ingest_pdf` succeeds, or `failed` on exception.

`ingest_pdf_from_url` does not extract or persist. It parses and chunks, then marks the registry `processed`. That is a registry accuracy limitation: `processed` does not mean Neo4j extraction/persistence completed.

`ingest_document.py` and `ingest_one.py` do not call `register_document` or `update_registry`. They also do not check the registry before starting. The registry can therefore be stale, incomplete, or inconsistent with Neo4j.

### 2.3 Downloading and local file handling

`download_pdf` in `ingestion/collectors/pdf_collector.py`:

- Requires an HTTP/HTTPS URL with a host.
- Writes under `datasets/raw/`.
- Rejects files larger than 50 MB using `Content-Length` and a streaming byte count.
- Requires the first downloaded bytes to start with `%PDF-`; rejects empty downloads.
- Uses a temporary `.part` file and renames it to a collision-free final name.
- Computes the SHA-256 of the downloaded temp file and compares it with every `*.pdf` in `datasets/raw/`. If content matches, it deletes the temp file and returns the existing path.
- On exception, attempts to remove the temp file.

Limitations:

- Deduplication is content-based against raw PDFs, not registry/URL-based. Two different URLs with identical content will return the first raw file; the source URL may not be updated in the registry because `register_document` returns the existing record and only updates status.
- A process kill during download can leave a `.part` file; there is no startup cleanup.
- There is no PDF-structure validation beyond the magic-byte check and later PyMuPDF parsing.

`ingest_pdf` parses a local path, cleans each page, chunks each page, and returns a document dictionary with pages (`raw_text`, `cleaned_text`) and chunks. It does not register, extract, or persist.

### 2.4 SHA-256 computation and deduplication

`ingestion/utils.py::calculate_file_hash` streams the file in 8 KiB chunks and returns the hex SHA-256. It is used for:

- Local document IDs in `ingest_document.py`/`ingest_one.py`.
- Checkpoint filenames (`datasets/checkpoints/<sha256>.json`).
- URL download duplicate detection in `pdf_collector.py`.
- Registry `document_id` in `ingest_pdf_from_url`.

Deduplication behavior:

- Within `ingest_document.py`, completed chunks are skipped on resume. There is no pre-flight check whether the source already exists in Neo4j. If a document is already persisted but has no checkpoint, rerunning can re-extract it and re-persist. Deterministic node/relationship IDs make most writes idempotent, but the extraction cost is repeated.
- `ingest_batch.py` has no registry/Neo4j dedup check.
- `download_pdf` dedupes downloaded content against `datasets/raw/*.pdf`.
- The JSON registry dedupes by `document_id` only in `register_document`; it is not consulted by the main local path.

### 2.5 PDF text extraction

`ingestion/parsers/pdf_parser.py`:

- Requires an existing file with `.pdf` suffix.
- Opens with PyMuPDF (`pymupdf`).
- Extracts text per page with `page.get_text("text").strip()`.
- Returns `file_name`, PDF metadata, page count, and pages with `page_number` and `text`.
- Converts `pymupdf.FileDataError` to `ValueError` for invalid/corrupted PDFs.

There is no OCR. Scanned/image-only PDFs may produce empty or very little text. Encrypted PDFs and complex layout/table extraction are not specially handled. Page text is stored raw in the document dictionary and then cleaned per page.

### 2.6 Text cleaning and normalization

`ingestion/cleaners/text_cleaner.py::clean_text`:

- Normalizes `\r\n` and `\r` to `\n`.
- Replaces escaped `\r\n`, `\n`, `\r`, and tab sequences appearing literally in extracted text.
- Collapses runs of whitespace except newlines to a single space.
- Strips each line.
- Collapses three or more newlines to two.
- Strips the final string.

It preserves paragraph boundaries broadly but does not remove headers, footers, page numbers, references, or boilerplate. It does not interpret tables or columns. The result is passed to the chunker.

### 2.7 Chunk creation and chunk-size handling

`ingestion/chunkers/text_chunker.py`:

- Splits text on blank lines into paragraphs.
- Splits paragraphs longer than 1,200 characters by sentence boundaries (`(?<=[.!?])\s+`), combining sentences up to 1,200 characters.
- Combines processed paragraphs up to 1,200 characters, preserving `\n\n` between paragraphs.
- Assigns per-page metadata: `document_id`, `chunk_index` (starting at 0 per page), `page_number`, `chunk_id` = `<document_id>_p<page>_c<index>`, and `text`.
- Skips empty/whitespace-only page text.

Limitations:

- 1,200 characters is a soft target. A single sentence longer than 1,200 characters is not split further, so a chunk can exceed the target.
- `chunk_index` resets per page; `chunk_id` includes the page, so IDs remain unique across pages.
- Chunking is rule-based, not semantic. There is no overlap, table structuring, or section-aware splitting.
- Chunks can still contain boilerplate, references, or fragmented table text.

### 2.8 Chunk selection

`ingestion/selectors/chunk_selector.py::select_chunks`:

- Skips empty text.
- Skips normalized text shorter than 80 characters.
- Skips duplicate normalized text within the document, keeping the first occurrence.
- Returns selected, skipped, total, selected_count, and skipped_count.

This is a cheap quality filter, not a semantic or relevance filter. Boilerplate, short reference fragments, and duplicate content across pages are handled only by the exact normalized-duplicate rule.

### 2.9 LLM-based extraction

The active extraction path is `combined_extractor.py`, not the standalone entity/relationship/claim extractors.

- `extract_all(client, chunk_text)` builds a combined prompt, calls `generate_text` with `JSON_CONFIG`, parses JSON, validates the top-level object, and cleans the result.
- `extract_batch(client, chunks)` builds a batch prompt with a per-chunk override, calls `generate_text` once, expects a `results` list with exact chunk labels `c0..cN`, validates every chunk, and cleans each result.
- `JSON_CONFIG` is Gemini `GenerateContentConfig` with `response_mime_type="application/json"` and `temperature=0`. It does not set `max_output_tokens`.
- The combined prompt asks for entities (Company, Person, Product, Location, Investment), relationships (a fixed predicate list), and claims with verbatim `evidence_text`.
- `_clean` filters items through schema validators and requires each claim's `evidence_text` to be a substring of the chunk text. It does not require evidence to be a full sentence or to be the only support.
- The standalone `entity_extractor.py`, `reln_extractor.py`, and `claim_extractor.py` are alternate/legacy paths. They call separate prompts and `generate_text` without `JSON_CONFIG`, parse JSON, validate, and return `[]` on JSON errors. The active combined path makes one LLM call per chunk or per batch, not three separate calls.

### 2.10 Structured output parsing and batch splitting

`chunk_extraction.py::extract_batch_data`:

- Validates every chunk in the batch.
- If the batch has one chunk, calls `extract_all` directly. This avoids fragile multi-chunk JSON and provider output-token limits.
- For multiple chunks, calls `extract_batch`. If the response is unusable and raises `ValueError`, `KeyError`, or `TypeError`, it recursively splits the batch in half. A single-chunk failure is not split further.
- If `GeminiDailyQuotaExceeded` occurs during a batch, it falls back to per-chunk `extract_all`.
- Other exceptions, including Groq HTTP 413, propagate and cause the batch/chunk to be marked failed.

`extract_batch` enforces exact chunk labels, no duplicates, all chunks present, and list-shaped entities/relationships/claims. `extract_all` requires all three top-level keys to be lists.

### 2.11 Entity, claim, and evidence extraction

The LLM returns entities, relationships, and claims together. Persistence derives:

- **Entities:** validated names/types; deterministic IDs from `type:normalized_name`.
- **Relationships:** validated subject/predicate/object; resolved against the chunk's entity list; deterministic endpoint nodes and relationship MERGE.
- **Claims:** validated subject/predicate/object/description/evidence_text; evidence_text must be verbatim in the chunk; deterministic claim ID from resolved IDs (or text), predicate, and casefolded description.
- **Evidence:** one evidence node per claim's `evidence_text`, keyed by document/chunk/evidence text; `evidence_type="direct_quote"`; page and chunk metadata.

The standalone extractors are not used by the active combined path. They provide separate entity/relationship/claim extraction logic but are not part of the production call graph shown here.

### 2.12 Validation and quality checks

Implemented checks:

- Required chunk fields, non-empty text, string type.
- Entity required `name`/`type`, allowed type, non-empty name, optional string description.
- Relationship required `subject`/`predicate`/`object`, allowed predicate, non-empty strings.
- Claim required fields and non-empty strings; optional `valid_from`/`valid_to`.
- Claim `evidence_text` must be a substring of the source chunk.
- Batch response must contain every chunk label exactly once and list-shaped entity/relationship/claim arrays.
- Persistence resolves relationship/claim endpoints against the chunk entity list; unresolved relationships are skipped with a warning, while unresolved claim endpoints still create a claim with text-only subject/object fields and no entity links.
- Evidence/claim IDs are deterministic, which makes writes idempotent for the same inputs.

Not implemented as automatic quality control:

- No relevance, confidence, factuality, or duplication score across chunks.
- No claim verification workflow; persisted claims use status `pending_verification`.
- No check that an evidence quote fully supports the claim beyond being present in the chunk.
- No cross-document deduplication of claims/evidence beyond deterministic IDs.
- Unresolved/ambiguous relationships are skipped but not recorded as failed extraction items.

### 2.13 Provenance relationships

Actual active relationships:

| Relationship | Direction | Meaning |
|---|---|---|
| `EXTRACTED_FROM` | `evidence` → `source` | Evidence comes from a source/document. |
| `SUPPORTS` | `evidence` → `claim` | Evidence supports a claim. |
| `SUBJECT_OF` | entity → `claim` | Entity is the claim subject. |
| `OBJECT_OF` | `claim` → entity | Entity is the claim object. |
| Allowed predicates | entity → entity | `WORKS_FOR`, `DEVELOPS`, `HEADQUARTERED_IN`, `COMPETES_WITH`, `PARTNERS_WITH`, `MADE`, `INTO`, `PART_OF`, `OUTPERFORMS`, `INVESTS_IN`. |

There is no separate `:Document` label. The document is represented by a `:source` node whose `source_id` is the document SHA-256. The source node is created first in persistence. It stores source metadata but not the full document metadata such as file name, page count, or chunk list.

Evidence-source links are created in a final persistence stage using the document ID as the source ID. Evidence-claim links are created after claims and evidence. If a document has no entities, claim/evidence-link stages can return early; evidence nodes may still exist without claims/links in some edge cases.

### 2.14 Neo4j persistence

`ingest_document.py` calls `persist_document` only after every selected chunk has a successful extraction result and checkpoint hash validation. Persistence stages run in this order:

1. Source (`:source`)
2. Entities (lowercase entity labels)
3. Relationships (entity-to-entity)
4. Claims (`:claim`)
5. Evidence (`:evidence`)
6. Evidence-claim links (`SUPPORTS`)
7. Evidence-source links (`EXTRACTED_FROM`)

Each stage uses `execute_batches` with `PERSISTENCE_BATCH_SIZE` (default 50). The batching unit differs:

- Entities, relationships, claims: batched by record count.
- Evidence, evidence-claim links, evidence-source links: the callback receives chunks, so batching is by chunk count (up to 50 chunks per transaction). Each batch writes all evidence/claims/links for those chunks.

`execute_batches` opens a Neo4j session and `execute_write` per batch. A batch failure raises `RuntimeError` and aborts the stage. Prior batches in the same stage and prior stages remain committed. There is no global transaction across all seven stages and no rollback.

Persistence writes use `MERGE` and deterministic IDs:

- Entity: merge by type-specific ID property; on create set name/description/ID; on match set name only.
- Relationship: merge by endpoints and predicate.
- Claim: merge by `claim_id`; on create set predicate/description/text fields/validity/status `pending_verification`; create `SUBJECT_OF`/`OBJECT_OF` when endpoints resolve.
- Evidence: merge by `evidence_id`; on create set text/document/page/type/chunk.
- Links: merge `SUPPORTS` and `EXTRACTED_FROM`.

Consequences:

- Re-running persistence for the same extraction is generally idempotent for nodes/links, but some properties are not updated on match (for example entity description and source metadata are create-only).
- If persistence fails partway, earlier stages remain. The checkpoint does not record whether persistence completed, so a rerun can re-persist rather than resume from a persisted marker.
- There is no deletion/reset logic in the ingestion path.

### 2.15 Embedding generation and storage

Embeddings are not generated by `ingest_document.py` itself. They are generated only when the embedding path is invoked:

- `scripts/ingest_one.py` runs `scripts/test_neo4j_gemini.py` after `ingest_document.py` succeeds.
- `scripts/test_neo4j_gemini.py` calls `retrieval.embedding_pipeline.embed_all_evidence` with an optional document ID.
- `scripts/ingest_batch.py` uses `ingest_one.py`, so the batch path includes embedding.

Embedding implementation:

- `retrieval/embedding_client.py` calls Gemini `embed_content` with model `gemini-embedding-001`, `output_dimensionality=768`, and task type `RETRIEVAL_DOCUMENT` (or `RETRIEVAL_QUERY` in retrieval callers).
- `retrieval/embedding_pipeline.py` validates the result is a finite 768-number list.
- It fetches evidence where `evidence.embedding IS NULL`, optionally filtered by document ID.
- It processes evidence sequentially (no embedding thread pool), with a global 12 RPM limiter, up to 4 retries, base delay 2 seconds, max 60 seconds, and retry-delay parsing.
- It writes `evidence.embedding` only when the property is still NULL. Concurrent/raced writes are skipped.
- It stops safely on `EmbeddingDailyQuotaExceeded`; individual non-quota failures are counted and the loop continues.
- It returns `processed`, `embedded`, `skipped`, `failed`, and `remaining`.
- `test_neo4j_gemini.py` exits nonzero if `failed > 0` or `remaining > 0`.
- There is no Groq fallback for embeddings.

The embedding pipeline stores the vector as a Neo4j list property on `:evidence`. It does not create a vector index.

### 2.16 Vector index usage

`retrieval/vector_retriever.py` queries a Neo4j vector index named `evidence_embedding_index` using `db.index.vector.queryNodes` with the query embedding and limit, returning `evidence_id`, `text`, and score. `retrieval/hybrid_retriever.py` uses this for vector evidence, plus graph/keyword retrieval and reranking.

No code in the inspected ingestion/retrieval paths creates `evidence_embedding_index`. The index must exist/provisioned outside the ingestion code. The vector query uses a deprecated procedure name in some Neo4j versions and emits a deprecation warning; it does not filter by document or source. If the index or 768-dimension embedding policy is missing, retrieval will fail or return no results even if embeddings exist.

### 2.17 Final completion and verification

There is no explicit completion status written to Neo4j or the checkpoint after a successful run. Completion is implied by:

- `ingest_document.py` exit code 0 after all selected chunks succeeded and persistence returned.
- `ingest_one.py` exit code 0 only if persistence and embedding both succeeded.
- `ingest_batch.py` exit code 0 only if every queue entry succeeded.

`ingest_document.py` logs persistence stage counts but does not verify that every claim/evidence/link is present or that the source/entity graph is semantically complete. `ingest_one.py` prints success after the embedding step. The JSON registry is not updated by the local paths, so it cannot be used as a completion ledger for them.

There is no built-in “verify document” script. Operational verification should use exit codes, logs, checkpoint contents, and read-only Neo4j/retrieval checks.

---

## 3. LLM provider architecture

### 3.1 Primary and fallback

- Primary: Gemini via `google-genai`, default model `gemini-3.5-flash-lite`.
- Fallback: Groq OpenAI-compatible REST chat completions at `https://api.groq.com/openai/v1`, default model `qwen/qwen3.8-27b`.
- `generate_text` tries Gemini, then Groq, within failover cycles. It is used by `combined_extractor.extract_all` and `extract_batch`.
- The standalone extractors also use `generate_text`.

The code comment near the Groq default mentions `llama-3.3-70b-versatile`, but the actual default in `llm_client.py` is `qwen/qwen3.8-27b`. Treat the code as authoritative; the comment is inconsistent.

### 3.2 Configuration and environment variables

Relevant values (defaults are from source):

| Variable | Purpose | Default | Required? | Read by |
|---|---|---|---|---|
| `GEMINI_API_KEY` | Gemini API authentication | none | Yes for Gemini path | `llm_client.create_gemini_client` |
| `GEMINI_MODEL` | Gemini model | `gemini-3.5-flash-lite` | Optional | `llm_client.DEFAULT_MODEL` |
| `GEMINI_RPM_LIMIT` | Gemini requests per minute | `12` | Optional | `llm_client.REQUESTS_PER_MINUTE` |
| `GEMINI_MAX_RETRIES` | Gemini per-attempt retries | `4` | Optional | `llm_client.MAX_RETRY_ATTEMPTS` |
| `GEMINI_CIRCUIT_PAUSE_SECONDS` | Gemini circuit open duration | `30` | Optional | `llm_client.CIRCUIT_PAUSE_SECONDS` |
| `GROQ_API_KEY` | Groq authentication | none | Optional for fallback | `llm_client._groq_api_key` |
| `GROQ_MODEL` | Groq model | `qwen/qwen3.8-27b` | Optional | `llm_client._groq_model` |
| `GROQ_MAX_RETRIES` | Groq per-call retries | `6` | Optional | `llm_client._groq_max_retry_attempts` |
| `GROQ_RPM_LIMIT` | Groq requests per minute | `60` | Optional | `llm_client._groq_rpm` |
| `GROQ_MAX_OUTPUT_TOKENS` | Groq max_tokens fallback | `4000` | Optional | `llm_client._GROQ_MAX_OUTPUT_TOKENS` |
| `GROQ_REQUEST_TIMEOUT` | Groq HTTP timeout seconds | `30` | Optional | `llm_client._GROQ_REQUEST_TIMEOUT` |
| `MAX_FAILOVER_CYCLES` | Total provider failover cycles | `3` | Optional | `llm_client._MAX_FAILOVER_CYCLES` |
| `NEO4J_URI`, `NEO4J_USERNAME`, `NEO4J_PASSWORD` | Neo4j connection | none | Yes for persistence/embedding | `ingestion/neo4j_client.py` |
| `NEO4J_CONNECTION_TIMEOUT` | Driver connection timeout seconds | `30` | Optional | `ingestion/neo4j_client.py` |
| `NEO4J_MAX_RETRY_TIME` | Driver max retry time seconds | `60` | Optional | `ingestion/neo4j_client.py` |
| `EXTRACTION_WORKERS` | Concurrent extraction threads per document | `2` | Optional | `scripts/ingest_document.py` |
| `EXTRACTION_BATCH_SIZE` | Chunks per LLM batch | `8` | Optional | `scripts/ingest_document.py` |
| `EXTRACTION_MAX_CHARS` | Character budget per batch | `24000` | Optional | `scripts/ingest_document.py` |
| `PERSISTENCE_BATCH_SIZE` | Records/chunks per Neo4j write batch | `50` | Optional | `ingestion/persistence/batching.py` |
| `PERSISTENCE_TX_TIMEOUT` | Declared transaction timeout | `120` | Optional/read but not used | `ingestion/persistence/batching.py` |
| `EMBEDDING_RPM_LIMIT` | Embedding requests per minute | `12` | Optional | `retrieval/embedding_pipeline.py` |
| `EMBEDDING_MAX_RETRIES` | Embedding retries | `4` | Optional | `retrieval/embedding_pipeline.py` |
| `EMBEDDING_RETRY_BASE_SECONDS` | Embedding retry base | `2` | Optional | `retrieval/embedding_pipeline.py` |
| `EMBEDDING_RETRY_MAX_SECONDS` | Embedding retry cap | `60` | Optional | `retrieval/embedding_pipeline.py` |

Notes:

- `llm_client` calls `load_dotenv()` at import. Existing environment variables take precedence over `.env` with default `load_dotenv` behavior.
- `.env.example` documents Neo4j, Gemini, extraction, persistence, and embedding variables, but it does **not** document the Groq variables or `MAX_FAILOVER_CYCLES`. The source reads them.
- `PERSISTENCE_TX_TIMEOUT` is read at import but not passed to the Neo4j driver or transactions. It is effectively unused in the active batching code.
- `APP_ENV` is not used by the ingestion pipeline; it appears in `.env.example` and may be used elsewhere.
- No API keys or passwords are included in this document.

### 3.3 Provider selection and failover

`generate_text` operates per process:

1. If Gemini is disabled/exhausted and Groq is also unavailable/disabled/no key, raise immediately.
2. For each cycle (default 3):
   - If Gemini is available and its circuit allows a request, call `generate_content_with_retry`.
   - On success, return the text.
   - On failure, classify and update the Gemini circuit/cooldown.
   - If Groq is available and its circuit allows, call `_groq_generate`.
   - On Groq success, return the text.
   - On Groq failure, classify/update the Groq circuit/cooldown.
   - If both are unavailable, wait (respecting cooldowns and circuit retry-after) and retry until the cycle limit.
3. After the last cycle, raise `GeminiDailyQuotaExceeded("Both providers unavailable after all retry cycles")`.

Failover is not a separate “try Groq only” mode; Gemini is attempted first in each cycle unless it is marked exhausted/disabled or its circuit is open. If Gemini daily quota is exhausted, `_gemini_exhausted` is set and Gemini is skipped in later cycles, so Groq is used directly.

### 3.4 Retry cycles, delays, and rate limits

Gemini:

- Per-attempt retries: `GEMINI_MAX_RETRIES` default 4.
- 429 non-daily: parse `retry in Ns`/`retry-delay` if present, otherwise 60 seconds; exponential-like backoff for 5xx (base up to 60 seconds with jitter).
- Circuit: 3 failures opens for `GEMINI_CIRCUIT_PAUSE_SECONDS` (default 30); half-open single probe.
- Rate limiter: per Gemini model, 12 RPM by default; thread-safe spacing before each request.

Groq:

- Per-call retries: `GROQ_MAX_RETRIES` default 6, but only for 5xx/network/`requests.RequestException`.
- 429 is handled separately: sets a Groq cooldown (up to 30 seconds for the first attempt, increasing with attempt) and raises `GeminiDailyQuotaExceeded("Groq rate-limited (429)")` immediately; it is not retried inside `_groq_generate`.
- 5xx/network: exponential backoff capped at 30 seconds plus jitter, up to 6 attempts.
- Rate limiter: global 60 RPM by default; thread-safe spacing before each request.
- Circuit: 3 failures opens for a hardcoded 30 seconds; half-open single probe.

Overall failover:

- `MAX_FAILOVER_CYCLES` default 3.
- Between cycles, delay is `min(30 * 2**min(cycle,4), 120)` plus up to 15 seconds jitter, reduced to the shortest provider cooldown plus up to 2 seconds when applicable.
- The orchestrator logs “Both providers unavailable; sleeping ... (cycle x/y)” and then raises after the final cycle.

### 3.5 Daily quota exhaustion and HTTP 429

Gemini:

- `generate_content_with_retry` inspects the error message for `PerDay` or `per day`; if present, raises `GeminiDailyQuotaExceeded`.
- `generate_text` sees a daily-quota error, sets `_gemini_exhausted = True`, and skips Gemini in later cycles; Groq is used if available.
- A 429 that does not look daily is retried within the Gemini attempt loop; if retries exhaust, the original error propagates and is classified as transient by `generate_text`, causing a 15-second cooldown and circuit failure count.

Groq:

- `_groq_generate` treats HTTP 429 as rate-limited: sets a Groq cooldown and raises `GeminiDailyQuotaExceeded("Groq rate-limited (429)")`. This exception class is reused misleadingly; it is not a Gemini-only error.
- `_is_transient_provider_error` treats `GeminiDailyQuotaExceeded` as transient, so the Groq circuit records a failure and the orchestrator waits/retries across failover cycles.
- Groq is not marked disabled solely by a 429. If Groq keeps failing, the cycles eventually raise.

Important: the exception name and message can make logs ambiguous. A `GeminiDailyQuotaExceeded` from Groq 429 does not mean Gemini quota was exhausted.

### 3.6 HTTP 413 / input-token-limit handling

There is no dedicated 413/OTPM branch in the active request path.

- `_parse_groq_error` and `GroqOutputTokenLimitExceeded` exist but are not used by `_groq_generate`/the failover path.
- Groq 413 is a 4xx. `_groq_generate` calls `raise_for_status()`, catches `requests.HTTPError`, sees a 4xx status, and raises immediately (no retry).
- `generate_text` classifies a Groq 413 as neither permanent (only 400/401/403/404 for Groq HTTP errors) nor transient (only 429/5xx), so it records a neutral circuit result and logs the exception. It does not disable Groq.
- The orchestrator then waits/retries across failover cycles. If the prompt is still oversized, the same 413 can recur.
- `extract_batch_data` does not split a batch on 413. It splits on `ValueError`/`KeyError`/`TypeError` from batch JSON validation and falls back per chunk on `GeminiDailyQuotaExceeded`. A Groq 413 propagates, marks the batch/chunk failed, and the chunk is retried in the two retry rounds; if still missing, persistence is refused.
- Large batches can trigger Groq input-token limits. The mitigation available at runtime is to reduce `EXTRACTION_BATCH_SIZE`/`EXTRACTION_MAX_CHARS` or use single-chunk extraction; the code does not detect 413 and automatically reduce batch size.

### 3.7 Authentication and permanent API errors

- Gemini API errors with status 401/403/404 are classified permanent: the Gemini circuit records neutral and `_gemini_exhausted` is set for the process; Groq fallback is attempted if available.
- Groq HTTP errors with status 400/401/403/404 are classified permanent: the Groq circuit records neutral and `_groq_disabled = True`; the orchestrator may raise if no other provider is available.
- Other 4xx (notably 413, and Gemini 400 in the Gemini API path) are not treated as permanent in the active classifiers. They may be retried across failover cycles or surfaced as neutral failures, depending on provider.
- Authentication/key problems should be fixed and the process restarted; permanent provider disablement is not automatically cleared.

### 3.8 Circuit breakers and recovery

Per-process circuit breakers:

- Gemini and Groq each have a `CircuitBreaker` with failure threshold 3 and reset timeout 30 seconds (Gemini uses `GEMINI_CIRCUIT_PAUSE_SECONDS`).
- States: CLOSED, OPEN, HALF-OPEN. HALF-OPEN allows one probe.
- Success closes the circuit and resets failures.
- Failure opens at threshold or during a half-open probe; neutral releases a half-open probe without counting.
- `allow_request` blocks while OPEN; after reset, one probe is allowed.
- Separate cooldowns (`_gemini_cooldown_until`, `_groq_cooldown_until`) are also set on transient failures/429 and are respected before requests.

Recovery:

- Transient failures/cooldowns recover automatically within the process after the cooldown/reset, subject to the failover cycle limit.
- `_gemini_exhausted` and `_groq_disabled` are process-lifetime flags for daily-quota/permanent failures. They are not automatically reset. A process restart is required to retry a permanently disabled/exhausted provider.
- There is no cross-process circuit sharing. Multiple ingestion processes have independent circuits/limiters and can collectively exceed provider quotas.

### 3.9 When both providers are unavailable

If both are unavailable/disabled after the final cycle, `generate_text` raises `GeminiDailyQuotaExceeded` with “Both providers unavailable after all retry cycles.” `ingest_document.py` catches this and returns a paused result (exit code 2 via `main`), preserving the checkpoint. `ingest_one.py` exits nonzero and does not embed. `ingest_batch.py` treats the nonzero exit as a failure and continues with later queue entries.

There is no automatic long-running wait for quota reset. The operator must rerun when capacity is available.

### 3.10 Failure classification summary

| Category | Examples | Behavior |
|---|---|---|
| Extraction failure | Invalid JSON, missing keys, schema failure, evidence not in chunk, unresolved relationship/ambiguous entity, batch result count mismatch | Batch/chunk failed; retried up to 2 additional rounds; if still missing, no persistence; checkpoint retains progress. |
| Transient provider failure | Gemini/Groq 429 non-daily, 5xx, timeout, connection error, Groq 429 (via reused exception) | Retry/backoff, circuit failure, cooldown, failover; may succeed in a later cycle. |
| Permanent provider failure | Gemini 401/403/404; Groq 400/401/403/404 | Provider disabled for the process; fallback attempted; if none, raise. |
| Ambiguous/unclassified | Groq 413; some Gemini 400/413 | Neutral circuit result/log; retried across failover cycles or surfaced after cycles; no automatic batch-size reduction. |

---

## 4. Reliability, recovery, and checkpointing

### 4.1 Checkpoint format and location

`scripts/ingest_document.py` uses `datasets/checkpoints/<sha256>.json` (relative to the working directory, normally the repo root).

A checkpoint contains:

- `document_id`: SHA-256 of the PDF.
- `completed_chunks`: mapping chunk ID → extraction result including metadata and entities/claims/relationships.
- `skipped_chunks`: list of chunks skipped by selection.
- `failed_chunks`: mapping chunk ID → latest error/round.
- `selection`: total/selected/skipped counts.

It does not contain a persistence-completed marker, a provider state, or a final success flag.

Checkpoint writes are atomic: write `<name>.tmp`, flush/fsync, then `replace` over the checkpoint. A crash during write should leave the previous checkpoint intact; a crash after replace leaves the new checkpoint.

### 4.2 Resume behavior

Rerunning the same document command resumes automatically:

1. Load the checkpoint.
2. Verify `document_id` matches; mismatch raises.
3. Recompute chunk selection.
4. For each selected chunk already in `completed_chunks`, verify the stored `chunk_hash` matches the current chunk text; mismatch raises.
5. Collect pending chunks (not completed).
6. Batch and extract pending chunks.
7. Save checkpoint after initial batches and after each retry batch.
8. Retry failed chunks up to two additional rounds.
9. If any selected chunk is still missing, raise before persistence.
10. If all are present and hashes validate, persist.

Recovery is automatic **when the operator reruns the command**. There is no scheduler or automatic retry daemon. If the checkpoint is corrupt, has a different document ID, or has a chunk hash mismatch, the run fails and requires manual inspection/correction.

### 4.3 Completed chunks and duplicate prevention

- Completed chunks are skipped on resume if their ID and text hash match.
- Failed chunks are not in `completed_chunks`, so they are pending and retried.
- Persistence uses deterministic IDs and `MERGE`, so re-persisting the same extraction generally does not duplicate nodes/relationships.
- There is no document-level dedup before extraction. Without a checkpoint, rerunning an already-persisted document can re-extract it. `ingest_batch` does not check the registry or Neo4j first.
- `download_pdf` dedupes downloaded content against `datasets/raw/*.pdf`, but local-file ingestion has no equivalent pre-check.

### 4.4 Failed-chunk retry behavior

- Initial batch failures are recorded in `failed_chunks` and added to a retry list.
- After the initial pool finishes, up to two retry rounds run for chunks still not completed.
- Retry batches use the same worker count, batch size, and character budget.
- A successful retry moves the chunk to `completed_chunks` and removes it from `failed_chunks`.
- If a chunk remains missing after retry rounds, `extract_with_checkpoint` raises `RuntimeError` before persistence. The checkpoint remains with completed/failed state, and the operator can rerun to retry only missing chunks (subject to provider availability).

`GeminiDailyQuotaExceeded` during initial or retry extraction is re-raised immediately; `ingest_document` returns paused. Other failures are retried.

### 4.5 Process termination and unexpected interruption

- Checkpoint writes happen after each initial batch and each retry batch, so progress is preserved frequently.
- If the process is killed mid-batch, that batch's results are not added; the checkpoint reflects prior completed batches. On rerun, the batch is retried.
- If the process is killed during persistence, earlier stages/batches may be committed. The checkpoint may show all extraction chunks completed but has no persistence marker. Rerunning will skip extraction and re-run persistence; MERGE limits duplicates, but partial graph state is not rolled back.
- There is no graceful shutdown handler in `ingest_document.py` or `ingest_one.py`. SIGTERM/SIGINT terminate the process; checkpoint durability depends on whether the last atomic save completed. In-flight batches may be lost. Persistence stage partial writes are possible.
- The batch driver is sequential per document and does not coordinate child process termination; it counts nonzero exits as failures and continues.

### 4.6 Neo4j transaction failures

- Persistence uses one write transaction per batch (`session.execute_write`), not one transaction for the whole document.
- If a batch fails, that batch's transaction rolls back; earlier batches in the stage and earlier stages remain committed.
- `persist_document` aborts the remaining stages on the first exception.
- There is no global transaction/rollback and no persistence-completed marker.
- `PERSISTENCE_TX_TIMEOUT` is read but not applied; there is no explicit transaction timeout configuration in the active batching code.
- Embedding writes are per evidence and also use a write transaction; a failed evidence write is counted and the loop continues. `test_neo4j_gemini.py` exits nonzero if any failures/remain.

### 4.7 Quota exhaustion halfway through a batch

- If Gemini daily quota is hit and Groq cannot cover the work, `generate_text` raises; `extract_with_checkpoint` re-raises; `ingest_document` returns paused. Checkpoint contains all completed batches/chunks so far.
- If a batch fails due to quota but other chunks in the same batch were not individually returned, the batch is treated as failed; per-chunk retry rounds retry the whole batch's chunks as needed. The checkpoint does not mark individual chunks completed from a failed batch.
- If Groq succeeds for some chunks, those are completed and checkpointed; the rest are retried.
- Rerun after quota recovery resumes from completed chunks.

### 4.8 Automatic vs manual

- Automatic within a run: retries of failed chunks (up to two rounds), provider failover/circuit retries, batch splitting on validation errors, per-chunk fallback on quota, embedding skip-if-already-embedded and per-evidence failure continuation.
- Manual/operator action: rerunning after interruption/quota, fixing environment/provider errors, correcting corrupt/mismatched checkpoints, deciding whether to re-extract or repair partial Neo4j state, and ensuring the vector index exists.
- There is no automatic whole-document retry scheduler, no automatic checkpoint deletion, and no automatic persistence-completion marker.

---

## 5. Parallel processing and performance

### 5.1 Worker architecture

- `scripts/ingest_document.py` creates a `ThreadPoolExecutor` with `EXTRACTION_WORKERS` (default 2) for initial batches, and another with the same worker count for retry rounds.
- `scripts/ingest_one.py` defaults `--workers` to 1 and `--batch-size` to 1; it passes these as `EXTRACTION_WORKERS`/`EXTRACTION_BATCH_SIZE` environment variables to `ingest_document.py`.
- `scripts/ingest_batch.py` calls `ingest_one.py` with `--workers 4 --batch-size 8`, so the batch path uses 4 extraction workers and 8-chunk batches per document.
- `ingest_document.py` direct defaults are 2 workers, batch size 8, max 24,000 characters per batch.
- Each document is processed in one process/worker at a time by the batch driver; there is no intra-document parallel persistence beyond the extraction thread pool.

### 5.2 Batch sizes and provider interaction

- `make_batches` groups pending chunks by max 8 chunks or 24,000 characters, whichever comes first. An oversized individual chunk is sent alone.
- Single-chunk batches use a direct `extract_all` call and avoid multi-chunk JSON.
- Multi-chunk batches use one combined LLM call; if the response is structurally invalid, the batch is recursively halved.
- The batch prompt repeats instructions and includes multiple chunk texts; large batches increase prompt size and Groq 413/OTPM risk. There is no token counting; sizing is character-based.
- Gemini's 12 RPM limiter spaces requests, so 2/4 workers can still be rate-limited by Gemini rather than by worker count.
- Groq's 60 RPM limiter and 30-second request timeout apply; Groq 429/413 behavior is described above.

### 5.3 Persistence batching

- Entities/claims/relationships are batched by record count (default 50).
- Evidence/evidence-claim/evidence-source stages are batched by chunk count (default 50 chunks), and each batch writes all related records in one write transaction.
- Persistence happens only after extraction is complete; it is not interleaved with extraction.
- Large documents produce many chunks/evidence/claims; persistence time can dominate after extraction. Per-batch transactions limit blast radius but do not provide a single-document atomic commit.

### 5.4 Embedding throughput

- Embedding is sequential per evidence, not parallelized.
- 12 RPM default means one request roughly every 5 seconds; a document with hundreds of evidence items will be embedding-bound.
- No Groq fallback; no vector-index creation; writes are single-evidence transactions.
- Embedding can be rerun safely because it selects only `embedding IS NULL` and writes only if still NULL.

### 5.5 Provider request limits and concurrency

- Gemini: 12 RPM per model, 4 attempts per call, 3 failover cycles.
- Groq: 60 RPM, 6 per-call retries for 5xx/network, 3 failover cycles; 429 short-circuits with cooldown.
- Embeddings: 12 RPM, 4 retries, sequential.
- These are per-process. Multiple processes can exceed effective aggregate quotas.
- Concurrency increases in-flight requests but the rate limiters serialize outbound requests; latency/queueing, not raw worker count, is often the constraint.

### 5.6 Timeouts and bottlenecks

- Gemini HTTP timeout: 30,000 ms in `create_gemini_client`.
- Groq request timeout: 30 seconds.
- Embedding client does not set an explicit timeout in `embedding_client.py`; the GenAI client default applies.
- No overall document timeout or watchdog in the ingestion scripts.
- Main bottlenecks: LLM latency/rate limits, large prompts/413 risk, JSON batch splitting, persistence transaction batching, sequential embedding, and lack of a global persistence transaction/completion marker.

---

## 6. Neo4j knowledge graph structure

### 6.1 Nodes and labels

| Label | Purpose | Key/ID property | Notable properties |
|---|---|---|---|
| `source` | Document/source node | `source_id` (document SHA-256) | `url`, `title`, `source_type`, `publisher`, `accessed_at`, `published_at` |
| `company` | Company entity | `company_id` | `name`, `description` |
| `person` | Person entity | `person_id` | `name`, `description` |
| `product` | Product entity | `product_id` | `name`, `description` |
| `location` | Location entity | `location_id` | `name`, `description` |
| `investment` | Investment entity | `investment_id` | `name`, `description` |
| `claim` | Factual claim | `claim_id` | `predicate`, `description`, `subject_text`, `object_text`, `valid_from`, `valid_to`, `status` |
| `evidence` | Verbatim evidence | `evidence_id` | `text`, `document_id`, `page_number`, `evidence_type`, `chunk_id`, optional `embedding` |

There is no separate `:Document` label. The document is the `:source` node keyed by `source_id`.

Entity ID format: `<type_lowercase>_<first 16 hex of SHA-256(type:normalized_name)>`.
Claim ID format: `claim_<first 16 hex of SHA-256(subject_id_or_text_predicate_object_id_or_text_description_casefolded)>`.
Evidence ID format: `evidence_<first 16 hex of SHA-256(document_id_chunk_id_evidence_text_stripped)>`.

### 6.2 Relationships

| Relationship | Start | End | Meaning |
|---|---|---|---|
| `EXTRACTED_FROM` | `evidence` | `source` | Evidence provenance from the document/source. |
| `SUPPORTS` | `evidence` | `claim` | Evidence supports claim. |
| `SUBJECT_OF` | entity | `claim` | Entity is the claim subject. |
| `OBJECT_OF` | `claim` | entity | Entity is the claim object. |
| Entity predicates | entity | entity | `WORKS_FOR`, `DEVELOPS`, `HEADQUARTERED_IN`, `COMPETES_WITH`, `PARTNERS_WITH`, `MADE`, `INTO`, `PART_OF`, `OUTPERFORMS`, `INVESTS_IN`. |

Claims use `OPTIONAL MATCH` for subject/object endpoints; if an endpoint entity is not found, the claim is still created with `subject_text`/`object_text` and no entity relationship. Unresolved relationships are skipped with a warning. Evidence-source links use the document ID as the source ID.

### 6.3 Provenance and traceability

- Source node → evidence via `EXTRACTED_FROM`.
- Evidence → claim via `SUPPORTS`.
- Entity → claim via `SUBJECT_OF`; claim → entity via `OBJECT_OF`.
- Entity-to-entity relationships carry extracted predicates.
- Evidence stores document ID, chunk ID, page number, and evidence type; this provides chunk/page traceability. The source node itself does not store file name/page count/chunk list.
- There is no separate provenance event/audit node; provenance is the relationship graph plus evidence text/metadata.

### 6.4 Embedding storage and vector index

- Embeddings are stored as a list property `evidence.embedding` (768 dimensions when generated by the current embedding client).
- The ingestion persistence writer does not create embeddings; the embedding pipeline does.
- Retrieval uses a Neo4j vector index named `evidence_embedding_index` via `db.index.vector.queryNodes`.
- No ingestion code creates the index. The index must be provisioned separately and must match the embedding model/dimension. Retrieval is global; it does not filter by document/source.
- The vector query uses a deprecated procedure in some Neo4j versions and emits a deprecation warning; newer versions may prefer a different vector query syntax.

### 6.5 Graph diagram

```mermaid
graph LR
    S[(":source<br/>source_id=document_id")] -->|EXTRACTED_FROM| E[(":evidence<br/>evidence_id, text, page, chunk")]
    E -->|SUPPORTS| C[(":claim<br/>claim_id, predicate, description, status")]
    E -->|SUPPORTS| C2[(":claim")]
    A[(":company/:person/:product/:location/:investment")] -->|SUBJECT_OF| C
    C -->|OBJECT_OF| B[(":entity")]
    A -->|DEVELOPS / PARTNERS_WITH / etc.| D[(":entity")]
```

More precisely:

```mermaid
graph LR
    S[":source"] -->|EXTRACTED_FROM| E[":evidence"]
    E -->|SUPPORTS| C[":claim"]
    Ent[":company/:person/:product/:location/:investment"] -->|SUBJECT_OF| C
    C -->|OBJECT_OF| Ent2[":entity"]
    Ent -->|allowed predicates| Ent3[":entity"]
```

### 6.6 Indexing and constraints

No uniqueness constraints or indexes are created by the ingestion code in the inspected paths. Writes rely on `MERGE` by ID properties. If the database lacks indexes/constraints on ID properties, writes may be slower and duplicate-risk under concurrency is higher. The vector index is assumed to exist separately.

---

## 7. Configuration reference

The table covers ingestion-relevant variables. Defaults are source defaults. Secret values are intentionally omitted.

| Variable | Purpose | Default | Required | Module |
|---|---|---|---|---|
| `NEO4J_URI` | Neo4j URI | none | Yes for persistence/embedding | `ingestion/neo4j_client.py` |
| `NEO4J_USERNAME` | Neo4j user | none | Yes for persistence/embedding | `ingestion/neo4j_client.py` |
| `NEO4J_PASSWORD` | Neo4j password | none | Yes for persistence/embedding | `ingestion/neo4j_client.py` |
| `NEO4J_CONNECTION_TIMEOUT` | Driver connection timeout (seconds) | `30` | Optional | `ingestion/neo4j_client.py` |
| `NEO4J_MAX_RETRY_TIME` | Driver max retry time (seconds) | `60` | Optional | `ingestion/neo4j_client.py` |
| `GEMINI_API_KEY` | Gemini API key | none | Yes for Gemini path | `ingestion/extraction/llm_client.py` |
| `GEMINI_MODEL` | Gemini model | `gemini-3.5-flash-lite` | Optional | `ingestion/extraction/llm_client.py` |
| `GEMINI_RPM_LIMIT` | Gemini RPM | `12` | Optional | `ingestion/extraction/llm_client.py` |
| `GEMINI_MAX_RETRIES` | Gemini per-call retries | `4` | Optional | `ingestion/extraction/llm_client.py` |
| `GEMINI_CIRCUIT_PAUSE_SECONDS` | Gemini circuit open duration | `30` | Optional | `ingestion/extraction/llm_client.py` |
| `GROQ_API_KEY` | Groq API key | none | Optional for fallback | `ingestion/extraction/llm_client.py` |
| `GROQ_MODEL` | Groq model | `qwen/qwen3.8-27b` | Optional | `ingestion/extraction/llm_client.py` |
| `GROQ_MAX_RETRIES` | Groq per-call retries | `6` | Optional | `ingestion/extraction/llm_client.py` |
| `GROQ_RPM_LIMIT` | Groq RPM | `60` | Optional | `ingestion/extraction/llm_client.py` |
| `GROQ_MAX_OUTPUT_TOKENS` | Groq max_tokens fallback | `4000` | Optional | `ingestion/extraction/llm_client.py` |
| `GROQ_REQUEST_TIMEOUT` | Groq timeout (seconds) | `30` | Optional | `ingestion/extraction/llm_client.py` |
| `MAX_FAILOVER_CYCLES` | Provider failover cycles | `3` | Optional | `ingestion/extraction/llm_client.py` |
| `EXTRACTION_WORKERS` | Extraction threads per document | `2` | Optional | `scripts/ingest_document.py` |
| `EXTRACTION_BATCH_SIZE` | Chunks per LLM batch | `8` | Optional | `scripts/ingest_document.py` |
| `EXTRACTION_MAX_CHARS` | Characters per LLM batch | `24000` | Optional | `scripts/ingest_document.py` |
| `PERSISTENCE_BATCH_SIZE` | Neo4j batch size (records or chunks) | `50` | Optional | `ingestion/persistence/batching.py` |
| `PERSISTENCE_TX_TIMEOUT` | Declared transaction timeout | `120` | Optional but unused in active code | `ingestion/persistence/batching.py` |
| `EMBEDDING_RPM_LIMIT` | Embedding RPM | `12` | Optional | `retrieval/embedding_pipeline.py` |
| `EMBEDDING_MAX_RETRIES` | Embedding retries | `4` | Optional | `retrieval/embedding_pipeline.py` |
| `EMBEDDING_RETRY_BASE_SECONDS` | Embedding retry base | `2` | Optional | `retrieval/embedding_pipeline.py` |
| `EMBEDDING_RETRY_MAX_SECONDS` | Embedding retry cap | `60` | Optional | `retrieval/embedding_pipeline.py` |

Notes:

- `.env.example` does not list Groq variables or `MAX_FAILOVER_CYCLES`, even though the source reads them.
- `PERSISTENCE_TX_TIMEOUT` is read at import but not used by `execute_batches`; do not assume it controls transaction timeout.
- `APP_ENV` is not an ingestion variable in this code.
- Environment variables are read at import time in several modules; changing them requires restarting the process.

---

## 8. Operational guide

Run commands from the repository root so relative paths (`datasets/...`, checkpoints, raw directory) resolve correctly.

### 8.1 Start a single extraction/persistence run (no embedding)

```bash
python scripts/ingest_document.py \
  --file /path/to/document.pdf \
  --url https://example.org/document.pdf \
  --title "Document title" \
  --publisher "Publisher" \
  --published-at 2025-01 \
  --source-type technical_report
```

This uses default 2 workers, batch size 8, 24,000 chars. It does not update the JSON registry and does not generate embeddings. It exits 0 on successful persistence, 2 on provider/quota pause, and nonzero on extraction/persistence errors.

### 8.2 Start a single run with embedding

```bash
python scripts/ingest_one.py \
  --file /path/to/document.pdf \
  --url https://example.org/document.pdf \
  --title "Document title" \
  --publisher "Publisher" \
  --published-at 2025-01 \
  --source-type technical_report \
  --workers 2 \
  --batch-size 8
```

`ingest_one.py` defaults to 1 worker/1 batch if not supplied. It runs `ingest_document.py`, then `scripts/test_neo4j_gemini.py --document-id <sha256>`. It exits nonzero if extraction/persistence or embedding fails.

### 8.3 Batch run

`scripts/ingest_batch.py` expects a JSON array of six-item entries `(file, url, title, publisher, published_at, source_type)`. It runs sequentially, uses `ingest_one.py` with 4 workers/8-batch, skips missing local files, counts failures, and exits 1 if any entry failed.

```bash
python scripts/ingest_batch.py /path/to/queue.json
```

There is no automatic resume state in the batch driver; rerunning it will reprocess entries. Checkpoints determine how much extraction is skipped.

### 8.4 Embed unembedded evidence

```bash
python scripts/test_neo4j_gemini.py --document-id <sha256>
```

Omit `--document-id` to process all unembedded evidence. The script prints a summary and exits nonzero if `failed > 0` or `remaining > 0`. Optional flags: `--rpm`, `--max-retries`, `--retry-base-seconds`, `--retry-max-seconds`.

### 8.5 Check progress

- Logs go to stdout/stderr by default; there is no log file unless the operator redirects.
- Redirect and tail:
  ```bash
  python scripts/ingest_document.py ... 2>&1 | tee /tmp/aurix_ingest.log
  tail -f /tmp/aurix_ingest.log
  ```
- Check checkpoints:
  ```bash
  ls -l datasets/checkpoints/
  python -m json.tool datasets/checkpoints/<sha256>.json | head
  ```
  The checkpoint contains `completed_chunks`, `failed_chunks`, `skipped_chunks`, and `selection`.
- Identify active processes:
  ```bash
  ps -ef | grep -E 'ingest_(document|one|batch)\.py'
  ```
  Threads are not separate processes; use logs for batch progress.

### 8.6 Resume interrupted ingestion

Rerun the same command (or `ingest_one.py` command). The checkpoint causes completed chunks to be skipped and pending/failed chunks to be retried. For `ingest_document.py`, after successful persistence run `scripts/test_neo4j_gemini.py --document-id <sha256>` if embeddings are needed. For `ingest_one.py`, the embedding step is retried on rerun after extraction/persistence.

If the checkpoint is corrupt, has a different `document_id`, or has a chunk hash mismatch, the run fails. Inspect/back up the checkpoint before manual correction; do not blindly delete checkpoints.

### 8.7 Handle Gemini quota exhaustion

- `ingest_document.py` returns paused/exit 2 when no provider is available; checkpoint is preserved.
- Wait for quota recovery or ensure Groq is configured/available; rerun.
- Groq fallback requires `GROQ_API_KEY` and a working Groq model. Groq 429 is currently rate-limited behavior; do not hammer retries.
- If Groq is permanently disabled/authentication fails, fix credentials and restart the process; permanent disablement is process-lifetime.

### 8.8 Handle Groq rate-limit or payload errors

- 429: Groq sets a cooldown and raises; the orchestrator retries across failover cycles. Wait/reduce concurrency; prefer Gemini.
- 413/input-token-limit: no automatic batch reduction. The batch/chunk is marked failed and retried twice; if it persists, rerun with a smaller `EXTRACTION_BATCH_SIZE`/`EXTRACTION_MAX_CHARS` or single-chunk extraction (`--batch-size 1` via `ingest_one.py`, or set `EXTRACTION_BATCH_SIZE=1` for `ingest_document.py`).
- Check logs for `Groq rate-limited (429)`, HTTP 413, and batch failure lines. Note the reused `GeminiDailyQuotaExceeded` exception name for Groq 429.

### 8.9 Diagnose failed documents

- Check exit code and log lines: `Batch failed`, `Retry batch failed`, `Chunk failed`, persistence stage failures, embedding summary.
- Inspect checkpoint `failed_chunks` and `completed_chunks`; verify counts against `selection`.
- If extraction is complete but persistence failed, check Neo4j connectivity/credentials and stage errors; rerun to re-persist. There is no persistence marker, so rerun may repeat writes.
- If persistence succeeded but embedding failed, run `scripts/test_neo4j_gemini.py --document-id <sha256>`.
- If a chunk hash mismatch or document-ID mismatch occurs, the checkpoint/content is inconsistent; inspect before changing anything.

### 8.10 Verify persistence and embeddings

There is no dedicated persistence-verification script. Use exit codes/logs and read-only Neo4j checks (for example, counts of the source, its evidence, claims, and relationships) if available in your environment. `scripts/test_neo4j_gemini.py` is the built-in embedding verification: it exits nonzero if any evidence remains unembedded or failed.

Embedding verification via the script:

```bash
python scripts/test_neo4j_gemini.py --document-id <sha256>
```

A zero exit means no remaining/failed evidence in that run (subject to the script's logic); a nonzero exit indicates failures/remaining work.

### 8.11 Safely stop ingestion

There is no graceful shutdown handler. Prefer sending SIGTERM/SIGINT and allowing the current operation to be reported/terminated by the OS; checkpoint writes after batches are atomic. An in-flight batch may be lost, and persistence may be partially committed if stopped during that stage. Avoid stopping during the persistence stage if you need a clean state; afterward, inspect the checkpoint and Neo4j, then rerun to complete/resume. Do not use forced kill as a normal procedure.

### 8.12 Avoid duplicate ingestion

- Use the checkpoint: `datasets/checkpoints/<sha256>.json`. Completed chunks are skipped on resume.
- Check for an existing checkpoint/Neo4j source before rerunning, because `ingest_document.py` has no pre-flight dedup.
- Deterministic IDs/MERGE reduce duplicate nodes/relationships on re-persist, but re-extraction costs are real.
- `download_pdf` dedupes URL-downloaded content against `datasets/raw/*.pdf`.
- Do not run multiple ingestion processes against the same documents concurrently; checkpoints are not cross-process locked and the registry is not locked.
- `ingest_batch.py` has no resume/claim state; rerun behavior depends on checkpoints and any already persisted state.

---

## 9. Known limitations and technical debt

### Verified limitations

- Registry is not authoritative for the local path: `ingest_document.py`/`ingest_one.py` do not update it. `ingest_pdf_from_url` updates it but does not extract/persist and marks `processed` after parsing only.
- No pre-flight document dedup in `ingest_document.py`/`ingest_batch.py`; reruns without checkpoints re-extract. Deterministic IDs/MERGE limit duplicate nodes/relationships but not work.
- No global persistence transaction/rollback; partial graph state is possible if a stage/batch fails. No persistence-completed marker.
- `PERSISTENCE_TX_TIMEOUT` is read but unused.
- `--document-id` is accepted by `ingest_document.py` but ignored; the ID is always the file SHA-256.
- No explicit document completion/verification; exit 0 plus logs/checkpoint is the main signal.
- Embedding is optional and not part of `ingest_document.py`; only `ingest_one.py`/batch path invokes it. Direct `ingest_document.py` leaves evidence unembedded.
- Embedding pipeline is sequential, 12 RPM, Gemini-only, and does not create a vector index. Retrieval assumes `evidence_embedding_index` exists.
- No vector index creation code was found in the inspected paths.
- Provider circuits/limiters are per-process; multiple processes can exceed quotas. Permanent exhaustion/disablement is not automatically reset; restart required.
- Groq 429 reuses `GeminiDailyQuotaExceeded`; logs can be misleading. Groq 413/OTPM has no dedicated handling; `_parse_groq_error`/`GroqOutputTokenLimitExceeded` are unused in the active path.
- Large batch prompts can trigger Groq 413; the code does not auto-reduce batch size on 413.
- `ingest_batch.py` continues after failures/quota and exits nonzero at the end; it has no queue state/retry counters.
- No graceful shutdown handler; in-flight batch/persistence can be lost/partial.
- Checkpoint contains full extraction results and can be large; it has no compression or locking. Concurrent runs can race/rewrite it.
- Registry JSON is not locked; concurrent registration/update can race.
- `pdf_collector` dedupes only against `datasets/raw/*.pdf`, not registry/URL; a killed download can leave `.part`.
- `ingest_pdf_from_url` marks registry `processed` after parse/chunk, not after extraction/persistence.
- Unresolved/ambiguous relationships are skipped with warnings and not recorded; claims with unresolved endpoints still exist with text-only links; if a document has no entities, some claim/link stages can return early.
- Claims are created with status `pending_verification`; ingestion has no verification workflow.
- The standalone entity/relationship/claim extractors, duplicate nested `ingestion/persistence/persistence/` tree, nested relationship package, `llm_client.py.backup`, and unused Groq error-parsing/OTPM classes are dead/legacy surface area. They can confuse operators and maintenance.
- `build_claim_prompt` is defined twice in `prompts.py` (the second overrides the first); functionally similar, but a cleanup issue.
- No OCR, header/footer removal, table structuring, or semantic chunking; scanned PDFs and complex layouts may produce poor chunks.
- The chunker's 1,200-character limit is soft for a single long sentence; `chunk_index` resets per page (IDs remain unique via page).
- `ingest_pdf` does not register; `ingest_document` requires a URL string but does not fetch it.

### Potential risks

- Concurrent ingestion processes can share provider quotas/limits and checkpoint/registry resources without coordination.
- Large documents can produce very large checkpoints and long persistence/embedding runs; there are no per-document timeouts.
- If Neo4j is unavailable, extraction work is wasted before persistence fails; checkpoints preserve extraction but not a persistence marker.
- If the vector index is missing or has the wrong dimension/model, retrieval fails silently at query time or returns no results even though embeddings exist.
- If provider quotas reset but the process is not restarted, Gemini exhaustion/Groq permanent disablement remains in memory.
- If a partial persistence is later repaired by rerunning, MERGE may leave stale/inconsistent properties for create-only fields; there is no cleanup/reconciliation.

---

## 10. Documentation integrity / verification notes

This document was written from source inspection. It deliberately avoids ingested-document listings, titles, URLs, and queue contents. No Python source, environment configuration, Neo4j data, checkpoints, registries, or queues were modified for this documentation task. No API quota was consumed and no ingestion was started/stopped.

Uncertain or partially verified behavior:

- The exact index creation/provisioning process for `evidence_embedding_index` is outside the inspected code; the retriever assumes it exists.
- The behavior of external Neo4j versions/procedures (for example, vector query deprecation) depends on the deployed Neo4j version.
- Some legacy/duplicate modules may contain differences from the active paths; this document describes the active imports and paths.
- Registry completeness depends on historical operational use; the code does not enforce consistency.
