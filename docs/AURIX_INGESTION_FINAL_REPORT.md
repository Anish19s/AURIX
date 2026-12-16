# AURIX Ingestion Final Report

**Report Date:** 2026-12-16 (UTC)
**Target:** 30 fully verified documents
**Current verified:** 20 fully verified + 1 pending embeddings (NVIDIA)

---

## 1. Executive Summary

- 20 documents previously verified (fully ingested, embedded, 0 unembedded)
- NVIDIA 2025 10-K (document_id: `b67bd67a64488a54886de001c788bc5059a965fc6ef5b4d8b71624951e13df8e`): extraction and persistence complete, 147/160 evidence embedded, **13 unembedded — blocked by Gemini daily quota**
- 8 additional candidate documents downloaded, verified non-duplicate, and registered in document registry — pending ingestion (blocked by Gemini daily quota)
- **Total possible: 29 verified documents** (20 + NVIDIA + 8 candidates). **1 more document needed to reach 30.** OECD "Benefits of AI openness" identified as candidate #30.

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
| Skipped chunks | 33 (all legitimate) |
| Completed chunks | 523/523 (100%) |
| Failed chunks | 0 |
| Source node | EXISTS ✅ |
| Evidence records | 160 ✅ |
| Claims | 183, all supported ✅ |
| Provenance links (EXTRACTED_FROM) | 160 ✅ |
| Evidence-claim links (SUPPORTS) | 183 ✅ |
| Duplicate evidence | 0 ✅ |
| Registry | REGISTERED ✅ |
| Embedded evidence | 147/160 |
| Unembedded evidence | 13 |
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

### Document 30 (NEEDED)

**Recommended:** OECD "Benefits of AI openness" (2026-05-18)
- URL: `https://www.oecd.org/content/dam/oecd/en/publications/reports/2026/05/benefits-of-ai-openness_40eaff39/746e8c9a-en.pdf`
- Publisher: OECD
- Topic: Open-source AI ecosystem (fills the open-source AI gap)

---

## 5. Blocker: Gemini Daily Quota

**Status:** EXHAUSTED

All remaining work requires Gemini API calls:
- 13 NVIDIA evidence embeddings
- 8 new document extractions + embeddings
- 1 additional document (document 30) extraction + embedding

Do NOT repeatedly retry. Wait for daily quota reset.

---

## 6. Resume Instructions

When Gemini quota resets, execute in order:

```bash
# Step 1: Embed NVIDIA's 13 remaining evidence records
python3 scripts/test_neo4j_gemini.py --document-id b67bd67a64488a54886de001c788bc5059a965fc6ef5b4d8b71624951e13df8e

# Step 2: Verify NVIDIA (160/160 embedded, 0 unembedded)

# Step 3: For each of 8 candidates, ingest + embed:
python3 scripts/ingest_document.py --file <path> --url <url> --title <title> \
  --publisher <publisher> --published-at <date> --document-id <sha256>
python3 scripts/test_neo4j_gemini.py --document-id <sha256>

# Step 4: Download and ingest document 30 (OECD Benefits of AI openness)

# Step 5: Final verification across all 30 documents
```

---

## 7. Files Modified

- `docs/AURIX_INGESTION_AUDIT.md` — Current state + resume instructions
- `docs/AURIX_INGESTION_FINAL_REPORT.md` — This report
- `datasets/processed/document_registry.json` — Added NVIDIA + 8 candidate entries (32 total)

---

## 8. No Data Lost

All existing Neo4j data, checkpoints, embeddings, and registry entries preserved. No destructive operations performed.