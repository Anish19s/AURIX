# AURIX Ingestion Audit

## Audit Date: 2026-12-15 (UTC)

## 1. Independent Audit of Reported Baseline

The expansion report claims 20 fully verified documents. Independent Neo4j audit confirms:

| Check | Result |
|-------|--------|
| Total nodes in Neo4j | 9,569 |
| Total relationships | 7,272 |
| Labels | company, product, location, person, investment, source, evidence, claim (all lowercase) |
| Documents with evidence in Neo4j | **20** |
| Total evidence nodes | 2,527 |
| Total embedded evidence | 2,527 (100%, 0 unembedded) |
| All embeddings 768-dim | Yes |
| Unsupported claims | 0 |
| Source nodes | 27 (20 doc sources + 7 seed) |

## 2. Per-Document Verification Status

All 20 documents: source node exists, evidence persisted, EXTRACTED_FROM provenance complete (links = evidence count per doc), all evidence embedded 768-dim, 0 unsupported claims.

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

**Verified starting count: 20 fully verified documents.** ✅ Report confirmed.

## 3. NVIDIA 2025 10K Checkpoint (b67bd67a...)

- Raw file: `datasets/raw/company_reports/nvidia_2025_10k.pdf` — SHA-256 matches document_id ✅
- Checkpoint exists at `datasets/checkpoints/b67bd67a...json`
- Selection: 556 total chunks, 523 selected, 33 skipped
- Completed: 336 chunks
- Failed: 8 chunks (all 503 UNAVAILABLE temporary errors on pages 71-73)
- Pending (never attempted): 179 chunks
- Neo4j records: ZERO (no source, evidence, or claim records)
- Registry: NOT registered

**Action required:** Resume extraction (retry 8 failed + process 179 pending), persist to Neo4j, generate embeddings, verify.

## 4. Topic Coverage Analysis (20 docs)

**Well covered:** AI models (OpenAI×3, Anthropic×3, Google×2), AI safety (NIST×4), Regulation (EU×1), Robotics (IFR×1), Cybersecurity (Verizon×1), Semiconductors (NVIDIA, AMD), Cloud (Alphabet, Meta)

**Underrepresented / missing:**
- Open-source AI ecosystem (0 docs)
- Energy & environmental impact (0 docs)
- Global AI landscape — China, India, Middle East (0 docs)
- AI applications — healthcare, education, manufacturing, scientific discovery (0 docs)
- Company diversity: Microsoft, Amazon, TSMC, Intel, Salesforce not represented
- NIST overrepresented (4 of 20 docs)

## 5. Plan

Phase 1: Resume and complete NVIDIA 2025 10K (brings total to 21)
Phase 2: Add ~10 diverse documents targeting gaps (open-source, energy, China, healthcare, more semiconductor companies)
Target: 30+ fully verified documents