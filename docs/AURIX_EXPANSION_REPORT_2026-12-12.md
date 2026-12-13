# AURIX Knowledge Base Expansion — Audit & Final Report

Date: 2026-12-12 (UTC). Operator: autonomous execution (existing architecture preserved; no code changes made).

## 1. Initial audit (Part 2)

- Repo: `~/AURIX`, git clean at start (`git status --short` empty, HEAD `6f10f0a fixed persistance errors`). No uncommitted user changes to preserve/overwrite.
- Docker: service `aurix` (container `aurix-app`, `sleep infinity`, volume `.:/app`, port 8000). Container was Up. Python commands need `PYTHONPATH=/app` and workdir `/app` inside the container (host python lacks `pymupdf`/`ingestion` on path).
- Document ID scheme (existing): `document_id == SHA-256(file)` via `ingestion.utils.calculate_file_hash`. Registry: `datasets/processed/document_registry.json` (`ingestion/document_registry.py:register_document`). Catalogue: `datasets/catalogue/source_catalogue.json` (4 pre-selected docs).
- Ingestion command (existing): `scripts/ingest_document.py --file --url --title --publisher --published-at [--source-type]` → parse/chunk (`ingestion/pipelines/pdf_ingestion.ingest_pdf`, 1200-char chunks) → chunk selection (`ingestion/selectors/chunk_selector.py`) → Gemini batch extraction with resumable checkpoints in `datasets/checkpoints/<document_id>.json` (2 workers, batches ≤8 chunks/24k chars) → Neo4j persistence (`persist_document`). Note: the script does **not** update the registry itself; registration was done separately with the existing `register_document()` (same convention as pre-existing entries).
- Embedding command (existing): `scripts/test_neo4j_gemini.py --document-id <id>` → `retrieval/embedding_pipeline.embed_all_evidence(document_id=...)`, `gemini-embedding-001`, 768 dims, `EMBEDDING_RPM_LIMIT` default 12/min, retries/backoff, only `embedding IS NULL` rows, never overwrites.
- Neo4j initial state (live queries): 4575 nodes — claim 1449, evidence 1283, product 991, company 541, person 163, location 127, investment 11, source 10. Relationships: SUPPORTS 1418, EXTRACTED_FROM 1273, SUBJECT_OF 573, DEVELOPS 118, WORKS_FOR 53, others ≤24. All indexes ONLINE incl. `evidence_embedding_index` (VECTOR).
- Documents in Neo4j with evidence (`evidence.document_id`):
  | document_id (SHA-256) | title | evidence | embedded | remaining |
  |---|---|---|---|---|
  | `1a74c3d9…367c` | AI Index Report 2026 (Stanford HAI) | 858 | 858 | 0 |
  | `6e73620a…89b6a` | NIST AI 600-1 GenAI Profile | 375 | 58 | **317** |
  | `7688f888…9261` | NVIDIA Q3 FY27 investor presentation | 42 | 42 | 0 |
  | (no document_id, pre-existing seed/display sources) | — | 8 | 8 | 0 |
  Embedded vectors: 966, all 768-dim. Stanford backfill verified complete (matches Part 5); **NIST is the incomplete one (317 unembedded)** — it must not be counted as fully verified until backfilled.
- Registry discrepancies found (cross-checked registry vs checkpoints vs raw files vs Neo4j): Stanford AI Index 2026 was fully ingested/embedded in Neo4j with checkpoint (1075/1089 chunks selected, 0 failed) but **missing from `document_registry.json`**. Fixed by registering it with the existing `register_document()` (see §20). Registry also contains stale `DOC001/DOC002` (`downloaded`, files absent) and a failed dummy.pdf — left untouched.
- Checkpoints: only the two above (`1a74…` Stanford, `6e73…` NIST: 187 chunks, 0 failed).
- Raw files already present but **not ingested** (valid PDFs, hashes not in Neo4j/registry): `company_reports/alphabet_2025_annual_report.pdf` (Alphabet Form 10-K FY2025, 99 pp, 350k chars), `amd_2025_annual_report.pdf` (AMD 10-K FY2025, 154 pp), `meta_2025_annual_report.pdf` (Meta 10-K FY2025, 145 pp; PDF flagged RC4-encrypted but text extracts), `nvidia_2026_annual_report.pdf` (NVIDIA 2026 annual review/10-K, 175 pp). Non-PDF sidecars present: Microsoft `.docx`, TSMC `.html` (XBRL), plus broken sidecars — the existing pipeline is PDF-only (`parse_pdf` rejects non-.pdf), so these are **rejected for ingestion without architecture change** (see rejection log).
- **Rejected raw file**: `company_reports/amazon_2025_annual_report.pdf` is 146 bytes of nginx “404 Not Found” HTML misnamed `.pdf` — rejected (invalid PDF, 0 extractable text).
- Gemini probes (2026-12-12 ~15:xx UTC): generation model (`gemini-3.5-flash-lite`, `GEMINI_RPM_LIMIT=12`) responded OK. **Embedding daily quota exhausted**: `429 RESOURCE_EXHAUSTED … embed_content_free_tier_requests, limit: 1000, model: gemini-embedding-1.0 … per day limit exceeded`. Per Parts 5/7: no further embedding requests were hammered; existing embeddings untouched; NIST backlog (317) + any new-document embeddings are deferred to after the daily reset with exact resume commands (§22). Extraction on the separate generation model can still progress safely (checkpointed, existing PerDay handling in `llm_client.py` stops cleanly).
- Capacity reality: embedding free tier = 1000 req/day total. NIST backlog alone = 317. New documents must therefore be short/high-density to be verifiable within a day’s embedding budget; long 10-Ks (AMD/Meta/NVIDIA ≈ 800–1000+ evidence each at NIST’s ~5.9 evidence/page) would each consume ~a full day. Batch selection below prioritises short authoritative primary sources (per Part 3), plus at most the smallest already-downloaded 10-K.

## 2. Duplicate-check baseline

Existing identities checked for every candidate (SHA-256 + document_id + source `url`/`source_id` in Neo4j + registry + catalogue + checkpoint filenames): Stanford AI Index 2026 `1a74…`, NIST AI 600-1 `6e73…`, NVDA F3Q27 presentation `7688…`, catalogue-only IFR World Robotics 2026 & Verizon DBIR 2025 (not downloaded/ingested), pre-existing web sources SRC001–SRC006/SRC_TEST_001 (Anthropic/Microsoft/OpenAI announcements — not PDFs, not counted as ingested documents).

## 3. Batch 1 selection, downloads, ingestion, verification

Batch 1 = 7 candidates (≤11). All downloaded/validated (PDF parses, page count, extractable text, SHA-256 = document_id, duplicate check vs registry/Neo4j/catalogue/checkpoint hashes + titles/URLs — all new, no matches):

| # | Document | Publisher | Pages | Chars | document_id (SHA-256, first 12) | Source URL |
|---|---|---|---|---|---|---|
| 1 | World Robotics 2026: Executive Summary – Industrial Robots | International Federation of Robotics | 6 | 7,602 | `a6c2ab78c54f…` | https://ifr.org/img/worldrobotics/Executive_Summary_WR_2026_-_Industrial_Robots.pdf |
| 2 | GPT-4o System Card | OpenAI | 33 | 78,946 | `e2579ecb185c…` | https://cdn.openai.com/gpt-4o-system-card.pdf |
| 3 | Artificial Intelligence Risk Management Framework (AI RMF 1.0) | NIST | 48 | 106,478 | `7576edb531d9…` | https://nvlpubs.nist.gov/nistpubs/ai/NIST.AI.100-1.pdf |
| 4 | Gemini 2.5: Pushing the Frontier… | Google DeepMind | 73 | 224,577 | `b4cfe19f7eea…` | https://arxiv.org/pdf/2507.06261 |
| 5 | System Card: Claude Opus 4 & Claude Sonnet 4 | Anthropic | 120 | 229,609 | `48d4d98c5767…` | https://www-cdn.anthropic.com/4263b940cabb546aa0e3283f35b686f4f3b2ff47.pdf?pubDate=20250523 |
| 6 | 2025 Data Breach Investigations Report | Verizon Business | 117 | 270,069 | `6e0affcc3511…` | https://www.verizon.com/business/resources/T650/reports/2025-dbir-data-breach-investigations-report.pdf |
| 7 | Alphabet Inc. Form 10-K (FY ended 2025-12-31) | Alphabet Inc. | 99 | 350,344 | `9953e8d2e70b…` (pre-downloaded locally) | https://www.sec.gov/Archives/edgar/data/1652044/000165204426000018/goog-20251231.htm (SEC accession 0001652044-26-000018; local PDF is the Workiva rendering of this filing — registrant/period/file no. 001-37580 verified identical) |

Ingestion ran sequentially via the existing pipeline (`ingest_and_persist`), one process at a time. Outcome:

| # | Extraction (checkpoint) | Persisted to Neo4j | Evidence (Neo4j) | Embeddings |
|---|---|---|---|---|
| 1 IFR | 11/11 chunks, 0 failed | ✅ source created | 25, all `EXTRACTED_FROM` source, 25 `SUPPORTS` | 0/25 — pending (daily embed quota exhausted) |
| 2 GPT-4o | 81/84 selected, 0 failed | ✅ | 14, provenance ✅, 17 SUPPORTS | 0/14 pending |
| 3 NIST AI RMF | 122/126 selected, 0 failed | ✅ | 13, provenance ✅ | 0/13 pending |
| 4 Gemini 2.5 | 211/222 selected, 0 failed | ✅ | 25, provenance ✅ | 0/25 pending |
| 5 Anthropic Claude 4 | **PAUSED at 232/276 chunks** — generation `PerDay` quota exhausted mid-document; existing code saved checkpoint and stopped cleanly. Not persisted (correct: persist only after all chunks). Registry status `downloaded`. | ❌ not yet | — | — |
| 6 DBIR 2025 | Downloaded + validated; not started (batch stopped at #5 quota pause) | ❌ | — | — |
| 7 Alphabet 10-K | Pre-downloaded (local) + validated; not started | ❌ | — | — |

No extraction failures were silently marked complete. Transient 503s during Gemini 2.5 were handled by the existing retry/circuit logic. A few relationship writes were skipped by the existing writer for unresolved chunk entities (normal existing behaviour).

## 4. Rejection / duplicate log

- `amazon_2025_annual_report.pdf` — invalid: 146-byte nginx 404 HTML, not a PDF. Rejected; file left as-is.
- `microsoft_2026_annual_report.docx`, `tsmc_2025_annual_report.html`, `*.html` sidecars (several are SEC “undeclared automated tool” block pages) — existing pipeline is PDF-only; converting formats would be an architecture change. Rejected for this run; PDFs must be obtained from the publisher instead.
- `test_document.pdf` — 1-page parser test fixture; not a knowledge document. Excluded.
- Stanford AI Index **2025** (or any earlier edition) — version-duplicate of ingested 2026 edition; rejected if considered.
- AMD / Meta / NVIDIA 2025–26 annual reports (local PDFs, valid) — deferred, not rejected on quality: each is 145–175 pp and would consume ~a full day of the 1000/day embedding quota; queued after batch 1 completes.
- GPT-4o System Card via arXiv (2410.21276) — same document as the OpenAI CDN original; only the CDN original was ingested (no mirror duplicate).

## 5. Final state (Part 10 items 1–22)

1. **Initial state:** §1 above (4575 nodes, 3564 relationships, 3 PDF documents with evidence, NIST 317 unembedded, Stanford missing from registry).
2. **Final document count:** 7 PDF documents now have sources+evidence in Neo4j (3 pre-existing + 4 new fully persisted). **Fully verified (extraction+persist+provenance+embeddings complete): 2** — Stanford AI Index 2026 (858/858) and NVIDIA Q3 FY27 presentation (42/42). NIST AI 600-1: persisted, embeddings 58/375. New batch-1 docs: persisted, embeddings pending (77 total). Anthropic: extraction paused. Target 50–60 **not reached** — stopped on genuine daily-quota limits (both models), per instructions, rather than lowering quality or hammering APIs.
3. **Newly downloaded (this run):** IFR, DBIR, NIST AI 100-1, GPT-4o card, Anthropic Claude 4 card, Gemini 2.5 report (6 PDFs into `datasets/raw/{infrastructure_reports,model_reports}/` + `datasets/raw/NIST.AI.100-1.pdf`). Alphabet 10-K was already local.
4. **Newly registered:** Stanford (registry gap fix) + IFR, GPT-4o, NIST AI RMF, Gemini 2.5 (`processed`), Anthropic (`downloaded`, paused). Registry file is gitignored local data (`datasets/processed/*`).
5. **Successfully ingested+persisted (new):** IFR WR2026, GPT-4o System Card, NIST AI RMF 1.0, Gemini 2.5 report.
6. **Rejected:** §4 (Amazon 404 file, non-PDF sidecars, test fixture, version/mirror duplicates).
7. **Source URLs:** §3 table.
8. **Pages processed (new, persisted):** 160 (6+33+48+73); Anthropic 120 pp parsed, extraction paused.
9. **Chunks generated (new):** IFR 11, GPT-4o 84, NIST RMF 126, Gemini 222 (selected 11/81/122/211); Anthropic 278 total, 232 extracted.
10. **Entities extracted:** per existing persistence logs (e.g. Gemini 710 entity mentions; IFR 40). Net new entity nodes after canonical dedup: product +165, company +47, person +217, location +14 (see §13).
11. **Claims extracted (new nodes):** +80 claims (1449→1529).
12. **Evidence records created (new):** +77 (1283→1360): IFR 25, GPT-4o 14, NIST RMF 13, Gemini 25.
13. **Relationships created (new):** +281 (3564→3845): SUPPORTS +80, EXTRACTED_FROM +77, SUBJECT_OF +51, DEVELOPS +32, PART_OF +16, OBJECT_OF +9, HEADQUARTERED_IN +6, OUTPERFORMS +4, WORKS_FOR +3, PARTNERS_WITH +2, COMPETES_WITH +1. Node totals now: claim 1529, evidence 1360, product 1156, company 588, person 380, location 141, source 14, investment 11 (5196 nodes).
14. **Embeddings generated (this run):** 0 new (daily quota already exhausted at first probe; 1 probe request only). Pre-existing 966 vectors untouched/un-overwritten.
15. **Remaining unembedded:** 394 = NIST 600-1 317 + IFR 25 + GPT-4o 14 + NIST RMF 13 + Gemini 25.
16. **Neo4j counts:** §13.
17. **Vector index:** `evidence_embedding_index` ONLINE, all 966 stored vectors 768-dim (verified by query). Index not modified.
18. **Retrieval verification:** Graph/provenance retrieval verified live by Cypher for all 4 new docs (source→evidence `EXTRACTED_FROM` = evidence count per doc; evidence→claim `SUPPORTS` present). Vector/hybrid retrieval for new docs becomes available only after their embeddings are generated post-reset (existing vectors for Stanford/NVDA unchanged).
19. **Failed/incomplete:** Anthropic Claude 4 card — extraction paused 232/276 (generation PerDay quota), checkpoint `datasets/checkpoints/48d4d98c…json` resumable, not persisted. DBIR + Alphabet — downloaded/validated only. NIST 600-1 + 4 new docs — embedding-incomplete (above). No document was marked complete on failure.
20. **Code/configuration files modified:** **None.** No code, config, schema, or `.env` changes. Files changed by this work: this report (`docs/AURIX_EXPANSION_REPORT_2026-12-12.md`, new/untracked), `datasets/processed/document_registry.json` (gitignored), new raw PDFs (gitignored), new checkpoints IFR/GPT-4o/NIST-RMF/Gemini/Anthropic (untracked per `datasets/checkpoints` tracking — check `git status`). Temporary driver/verify scripts were kept outside the repo (`/tmp/kilo`, copied to container `/tmp` only).
21. **Remaining issues:** (a) Daily Gemini generation + embedding quotas are the binding constraint for 50–60 verified docs (embeddings 1000/day cap; evidence yield per doc is low — 13–25 persisted evidence/doc in this batch — so post-reset embedding of the 394 backlog fits within one day). (b) Anthropic/DBIR/Alphabet ingestion must resume after generation-quota reset. (c) Pre-existing: registry stale `DOC001/DOC002` entries; a credentials-bearing Neo4j connection text file sits in the repo root (pre-existing, untouched — recommend the owner remove it from version control and rotate those credentials; values deliberately not reproduced here). (d) Non-PDF local files (Microsoft .docx, TSMC .html) cannot be ingested by the existing PDF-only pipeline.
22. **Exact resume commands** (container `aurix-app`, after daily quota reset; sequential, one at a time; `PYTHONPATH=/app` required):
    - Embed NIST backlog: `docker exec -e PYTHONPATH=/app -w /app aurix-app python3 scripts/test_neo4j_gemini.py --document-id 6e73620ab6b64e90ef2c04bf0e0d6246185a2f4b1b13cab0df494496cff89b6a`
    - Embed batch-1 docs (repeat per id): `… --document-id a6c2ab78c54fcbe01f6b4cabf16ad0eda9674e71d9516b8659c7dde546ba31d5` / `e2579ecb185cbc13bac39f9dbf25e1917f78e1ea5a3a5023165c6614fb5db724` / `7576edb531d9848825814ee88e28b1795d3a84b435b4b797d3670eafdc4a89f1` / `b4cfe19f7eea7b0308cb0282127ef4821bb8f1d1e270e7a6f398b30fe57d41cb`
    - Resume Anthropic (checkpoint auto-resumes at chunk 233): `docker exec -e PYTHONPATH=/app -w /app aurix-app python3 scripts/ingest_document.py --file datasets/raw/model_reports/anthropic_claude_opus4_sonnet4_system_card.pdf --url 'https://www-cdn.anthropic.com/4263b940cabb546aa0e3283f35b686f4f3b2ff47.pdf?pubDate=20250523' --title 'System Card: Claude Opus 4 & Claude Sonnet 4' --publisher Anthropic --published-at 2025-05` then update registry `48d4d98c5767…` to `processed` and embed `--document-id 48d4d98c5767d02308ba68b595e344c4fd53fbef11f0f9ac351e8752a9129764`.
    - DBIR: `… ingest_document.py --file datasets/raw/infrastructure_reports/verizon_dbir_2025.pdf --url 'https://www.verizon.com/business/resources/T650/reports/2025-dbir-data-breach-investigations-report.pdf' --title '2025 Data Breach Investigations Report' --publisher 'Verizon Business' --published-at 2025 --source-type industry_report`
    - Alphabet: `… ingest_document.py --file datasets/raw/company_reports/alphabet_2025_annual_report.pdf --url 'https://www.sec.gov/Archives/edgar/data/1652044/000165204426000018/goog-20251231.htm' --title 'Alphabet Inc. Form 10-K (fiscal year ended December 31, 2025)' --publisher 'Alphabet Inc.' --published-at 2026-02`
    - A post-reset resume was also scheduled in this session for 2026-12-13 08:30 UTC (cron `wku_26b1daa3e001ZuoOEjuCSzgxfB`).

