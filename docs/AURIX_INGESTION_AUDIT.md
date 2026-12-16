# AURIX Ingestion Audit

## Audit Date: 2026-12-16 (UTC)

## 1. Independent Audit of Reported Baseline

The expansion report claims 20 fully verified documents. Independent Neo4j audit confirms:

| Check | Result |
|-------|--------|
| Documents with evidence in Neo4j | **20** |
| Total evidence nodes | 2,687 |
| Total embedded evidence | 2,674 |
| Total unembedded evidence | 13 (all NVIDIA) |
| Source nodes (document sources) | 21 |
| Source nodes (including 7 seed/test) | 28 |

## 2. Per-Document Verification Status

### 20 Fully Verified Documents

Documents in Neo4j (SHA-256 prefix → evidence count):

1. 1a74c3d9eb4b76 — Stanford AI Index 2026 — 858
2. 6e73620ab6b64e — NIST AI 600-1 GenAI Profile — 375
3. 457ef30095d64b — Meta Platforms 10-K FY2025 — 301
4. b38e61bfeb17c6 — AMD 10-K FY2025 — 250
5. 9953e8d2e70b18 — Alphabet 10-K FY2025 — 188
6. 6e0affcc351127 — Verizon DBIR 2025 — 104
7. d5d1ce28fea101 — Anthropic Claude Sonnet 4.5 — 79
8. 48d4d98c5767d0 — Anthropic Claude Opus 4 & Sonnet 4 — 78
9. f9f9c72d08cba8 — OpenAI GPT-5 System Card — 73
10. 7688f8881a6226 — NVIDIA Q3 FY27 Investor Presentation — 42
11. a6c2ab78c54fcb — IFR World Robotics 2026 — 25
12. b4cfe19f7eea7b — Gemini 2.5 Report — 25
13. a387a4977db70d — NIST AI 100-4 Synthetic Content — 21
14. 32d7ca19fff2ed — OpenAI o3/o4-mini System Card — 20
15. 4811fb6ad73f9c — NIST AI 100-2 Adversarial ML — 20
16. 07e6d804c2df1b — Anthropic Economic Index — 16
17. e2579ecb185cbc — OpenAI GPT-4o System Card — 14
18. 7576edb531d984 — NIST AI RMF 1.0 — 13
19. 9a1734bc3aa310 — Gemini 3 Pro Model Card — 9
20. d879f9b54c6068 — EU GPAI Code of Practice — 8

**Verified count: 20 fully verified documents.** ✅ All evidence embedded 768-dim, 0 unembedded.

## 3. Document 21: NVIDIA 2025 10-K (IN PROGRESS — BLOCKED BY QUOTA)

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
| Registry | REGISTERED ✅ |
| Embedded evidence | 147/160 |
| Unembedded evidence | 13 |
| **Status** | **BLOCKED: 13 embeddings pending Gemini daily quota** |

## 4. Registered Candidates (Pending Ingestion — BLOCKED BY QUOTA)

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

## 5. Document 30 (NEEDED — Candidate Identified)

**Recommended:** OECD "Benefits of AI openness" (2026-05-18)
- URL: `https://www.oecd.org/content/dam/oecd/en/publications/reports/2026/05/benefits-of-ai-openness_40eaff39/746e8c9a-en.pdf`
- Publisher: OECD
- Topic: Open-source AI ecosystem (fills the open-source AI gap)
- Type: Official OECD publication (primary source)

## 6. Blocker: Gemini Daily Quota

**Status:** EXHAUSTED (as of 2026-12-16 03:55 UTC)

- Embedding pipeline: `EmbeddingDailyQuotaExceeded` on all calls
- Extraction pipeline: Would fail on all Gemini calls
- No API calls can be made until quota resets

**Action:** Do NOT repeatedly retry. Wait for daily quota reset (typically midnight Pacific ≈ 08:00 UTC).

## 7. Resume Instructions

When Gemini daily quota resets:

**Step 1:** Embed NVIDIA's 13 remaining evidence records:
```bash
python3 scripts/test_neo4j_gemini.py --document-id b67bd67a64488a54886de001c788bc5059a965fc6ef5b4d8b71624951e13df8e
```

**Step 2:** Verify NVIDIA complete (all 8 criteria):
1. Source record exists ✅
2. 160 evidence records persisted ✅
3. Evidence provenance correct ✅ (160 EXTRACTED_FROM links)
4. Claims and relationships valid ✅ (183 claims, all SUPPORTS-linked)
5. All eligible evidence embedded (after Step 1)
6. No unresolved failures ✅ (0 failed chunks)
7. Registry and checkpoint consistent ✅
8. No duplicates ✅

**Step 3:** Ingest 8 registered candidates (one at a time):
```bash
python3 scripts/ingest_document.py \
  --file <path> --url <url> --title <title> \
  --publisher <publisher> --published-at <date> \
  --document-id <sha256>
```
Then embed each:
```bash
python3 scripts/test_neo4j_gemini.py --document-id <sha256>
```

**Step 4:** Download and ingest document 30 (OECD Benefits of AI openness).

**Step 5:** Final verification across all 30 documents.