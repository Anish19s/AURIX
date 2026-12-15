# AURIX Ingestion Final Report

**Report Date:** 2026-12-15 (UTC)
**Target:** 30 fully verified documents
**Current verified:** 20 fully verified + 1 pending embeddings (NVIDIA)

---

## 1. Executive Summary

- 20 documents previously verified (fully ingested, embedded, 0 unembedded)
- NVIDIA 2025 10-K (document_id: `b67bd67a64488a54886de001c788bc5059a965fc6ef5b4d8b71624951e13df8e`): extraction and persistence complete, 147/160 evidence embedded, **13 unembedded — blocked by Gemini daily quota**
- 8 additional candidate documents downloaded, verified non-duplicate, and registered in document registry — pending ingestion (blocked by Gemini daily quota)
- **Total possible: 29 verified documents** (20 + NVIDIA + 8 candidates). **1 more document needed to reach 30.**

---

## 2. Neo4j Database State (Actual)

| Metric | Value |
|--------|-------|
| Total source nodes | 28 (21 document sources + 7 seed/test) |
| Total evidence nodes | 2,687 |
| Total claim nodes | 2,965 |
| Embedded evidence | 2,674 |
| Unembedded evidence | 13 (all NVIDIA) |
| Documents with evidence | 21 |

---

## 3. Per-Document Status

### 20 Fully Verified Documents

| # | SHA-256 Prefix | Title | Publisher | Evidence | Embedded |
|---|---------------|-------|-----------|----------|----------|
| 1 | 1a74c3d9eb4b76 | AI Index Report 2026 | Stanford HAI | 858 | 858 |
| 2 | 6e73620ab6b64e | NIST AI 600-1 GenAI Profile | NIST | 375 | 375 |
| 3 | 457ef30095d64b | Meta Platforms 10-K FY2025 | Meta | 301 | 301 |
| 4 | b38e61bfeb17c6 | AMD 10-K FY2025 | AMD | 250 | 250 |
| 5 | 9953e8d2e70b18 | Alphabet 10-K FY2025 | Alphabet | 188 | 188 |
| 6 | 6e0affcc351127 | Verizon DBIR 2025 | Verizon | 104 | 104 |
| 7 | d5d1ce28fea101 | Claude Sonnet 4.5 System Card | Anthropic | 79 | 79 |
| 8 | 48d4d98c5767d0 | Claude Opus 4 & Sonnet 4 System Card | Anthropic | 78 | 78 |
| 9 | f9f9c72d08cba8 | GPT-5 System Card | OpenAI | 73 | 73 |
| 10 | 7688f8881a6226 | NVIDIA Q3 FY27 Investor Presentation | NVIDIA | 42 | 42 |
| 11 | a6c2ab78c54fcb | World Robotics 2026 | IFR | 25 | 25 |
| 12 | b4cfe19f7eea7b | Gemini 2.5 Report | Google DeepMind | 25 | 25 |
| 13 | a387a4977db70d | NIST AI 100-4 Synthetic Content | NIST | 21 | 21 |
| 14 | 32d7ca19fff2ed | OpenAI o3/o4-mini System Card | OpenAI | 20 | 20 |
| 15 | 4811fb6ad73f9c | NIST AI 100-2 Adversarial ML | NIST | 20 | 20 |
| 16 | 07e6d804c2df1b | Anthropic Economic Index | Anthropic | 16 | 16 |
| 17 | e2579ecb185cbc | GPT-4o System Card | OpenAI | 14 | 14 |
| 18 | 7576edb531d984 | NIST AI RMF 1.0 | NIST | 13 | 13 |
| 19 | 9a1734bc3aa310 | Gemini 3 Pro Model Card | Google DeepMind | 9 | 9 |
| 20 | d879f9b54c6068 | EU GPAI Code of Practice | European Commission | 8 | 8 |

### Document 21: NVIDIA 2025 10-K (IN PROGRESS)

| Field | Value |
|-------|-------|
| Document ID | `b67bd67a64488a54886de001c788bc5059a965fc6ef5b4d8b71624951e13df8e` |
| File | `datasets/raw/company_reports/nvidia_2025_10k.pdf` |
| SHA-256 | Matches document_id ✅ |
| Publisher | NVIDIA Corporation |
| Published | 2025-03 |
| Total chunks | 556 |
| Selected chunks | 523 |
| Skipped chunks | 33 (all legitimate: very_short_chunk or duplicate_chunk) |
| Completed chunks | 523/523 (100%) |
| Failed chunks | 0 |
| Source node | EXISTS ✅ |
| Evidence records | 160 ✅ |
| Claims | 183, all supported by evidence ✅ |
| Provenance links (EXTRACTED_FROM) | 160 ✅ |
| Evidence-claim links (SUPPORTS) | 183 ✅ |
| Duplicate evidence | 0 ✅ |
| Embedded evidence | 147/160 |
| Unembedded evidence | 13 |
| Registry | REGISTERED ✅ |
| **Status** | **BLOCKED: 13 embeddings pending Gemini daily quota** |

---

## 4. Registered Candidates (Pending Ingestion)

| # | File | Publisher | Pages | SHA-256 Prefix | Topic |
|---|------|-----------|-------|----------------|-------|
| 22 | `datasets/raw/company_reports/microsoft_2025_10k.pdf` | Microsoft Corporation | 159 | `afc63690...` | AI company / financial |
| 23 | `datasets/raw/company_reports/amazon_2025_10k.pdf` | Amazon.com, Inc. | 86 | `2fc39243...` | Cloud / AI company |
| 24 | `datasets/raw/company_reports/salesforce_2025_10k.pdf` | Salesforce, Inc. | 175 | `2659583a...` | Enterprise AI |
| 25 | `datasets/raw/company_reports/tsmc_2025_20f.pdf` | TSMC | 244 | `923117ac...` | Semiconductors |
| 26 | `datasets/raw/infrastructure_reports/iea_energy_ai_2025.pdf` | IEA | 94 | `b287871d...` | Energy / environmental |
| 27 | `datasets/raw/infrastructure_reports/oecd_ai_science_2023.pdf` | OECD | 300 | `90b6de48...` | AI applications / science |
| 28 | `datasets/raw/infrastructure_reports/oecd_sti_outlook_2025.pdf` | OECD | 251 | `feb4da12...` | AI policy / global |
| 29 | `datasets/raw/company_reports/intel_2025_10k.pdf` | Intel Corporation | 126 | `4925fb2e...` | Semiconductors |

All candidates verified: non-duplicate SHA-256, valid PDF, not already in Neo4j or registry.

### Document 30 (NEEDED)

One additional document needed to reach 30. Suggested: open-source AI ecosystem report, global AI landscape (China/India/Middle East), or AI governance document. Do NOT use `amazon_2025_annual_report.pdf` (redundant with Amazon 10-K) or `nvidia_2026_annual_report.pdf` (redundant with NVIDIA 10-K). `broadcom_2025_10k.pdf` is invalid (1-page "Access Denied").

---

## 5. Blocker: Gemini Daily Quota

**Status:** EXHAUSTED

- Embedding pipeline: `EmbeddingDailyQuotaExceeded` on first call
- Extraction pipeline: Would fail on first Gemini call
- No API calls can be made until quota resets

**Action:** Do NOT repeatedly retry. Wait for daily quota reset, then resume.

---

## 6. Resume Instructions

### Step 1: Embed NVIDIA's 13 remaining evidence records

```bash
cd /home/anishseth/AURIX
source .venv/bin/activate
export NEO4J_URI="neo4j+s://5e7d8b14.databases.neo4j.io"
export NEO4J_USERNAME="5e7d8b14"
export NEO4J_PASSWORD="1G4yuL5j5agI3_6bAaNlZD8hfdDMoWpHHVwKC96s0PA"
export GEMINI_API_KEY="<from .env>"

python3 scripts/test_neo4j_gemini.py --document-id b67bd67a64488a54886de001c788bc5059a965fc6ef5b4d8b71624951e13df8e
```

Expected result: 13 processed, 13 embedded, 0 remaining. Verify with Neo4j query:
```cypher
MATCH (e:evidence {document_id: 'b67bd67a64488a54886de001c788bc5059a965fc6ef5b4d8b71624951e13df8e'})
WHERE e.embedding IS NULL RETURN count(e)
```
Should return 0.

### Step 2: Verify NVIDIA complete

Check all 8 completion criteria:
1. Source record exists ✅ (already verified)
2. 160 evidence records persisted ✅ (already verified)
3. Evidence provenance correct ✅ (160 EXTRACTED_FROM links verified)
4. Claims and relationships valid ✅ (183 claims, all SUPPORTS-linked)
5. All eligible evidence embedded (pending Step 1)
6. No unresolved failures ✅ (0 failed chunks)
7. Registry and checkpoint consistent ✅ (registered, checkpoint matches)
8. No duplicates ✅ (0 duplicate evidence IDs)

### Step 3: Ingest candidate documents (one at a time)

For each candidate, run:
```bash
python3 scripts/ingest_document.py \
  --file <path> \
  --url <source_url> \
  --title <title> \
  --publisher <publisher> \
  --published-at <date> \
  --document-id <sha256>
```

Then embed:
```bash
python3 scripts/test_neo4j_gemini.py --document-id <sha256>
```

### Step 4: Find and ingest document 30

Find an authoritative document on an underrepresented topic (open-source AI, global AI landscape, AI governance) and ingest using the same pipeline.

### Step 5: Final verification

Run comprehensive verification across all 30 documents and produce final validation report.

---

## 7. Topic Coverage After Adding 8 Candidates

| Category | Before | After (29 docs) | Gap |
|----------|--------|-----------------|-----|
| Frontier AI models/labs | OpenAI×3, Anthropic×3, Google×2 | Same | None |
| AI companies/financial | NVIDIA, AMD, Alphabet, Meta | +Microsoft, Amazon, Salesforce, Intel | None |
| Semiconductors/chip mfg | NVIDIA, AMD | +TSMC, Intel | None |
| Cloud/data centres | Alphabet, Meta | +Amazon | None |
| Energy/environmental | 0 | +IEA | Partial |
| Robotics/industrial | IFR×1 | Same | None |
| AI safety/security | NIST×4 | Same | None |
| Regulation/governance | EU×1 | +OECD STI Outlook | Partial |
| AI economics/workforce | Anthropic Economic Index | Same | None |
| Open-source AI/global | 0 | Same | **Missing** |

**Document 30 should target: Open-source AI ecosystem or global AI landscape (China/India/Middle East).**

---

## 8. Files Modified

- `docs/AURIX_INGESTION_AUDIT.md` — Updated with NVIDIA status, candidate list, resume instructions
- `datasets/processed/document_registry.json` — Added NVIDIA + 8 candidate entries
- `docs/AURIX_INGESTION_FINAL_REPORT.md` — This report (new)

## 9. No Files Deleted or Data Lost

All existing Neo4j data, checkpoints, embeddings, and registry entries preserved. No destructive operations performed.