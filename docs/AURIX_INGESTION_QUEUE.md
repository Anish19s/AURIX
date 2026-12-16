# AURIX Ingestion Queue

**Queue Date:** 2026-12-16 (UTC)
**Gemini API Quota:** EXHAUSTED — do not run ingestion until quota resets (typically midnight Pacific ≈ 08:00 UTC)
**Execution Order:** Sequential, one document at a time. Do not batch.

---

## Phase 0 — Complete NVIDIA 10-K (BLOCKED — 13 unembedded embeddings)

This must complete before any new document ingestion. NVIDIA extraction/persistence is 100% done; only 13 embeddings remain.

```bash
# Step 0.1: Embed NVIDIA's 13 remaining evidence records
python3 scripts/test_neo4j_gemini.py \
  --document-id b67bd67a64488a54886de001c788bc5059a965fc6ef5b4d8b71624951e13df8e

# Step 0.2: Verify NVIDIA complete (all 8 criteria from audit)
# Expected: 160/160 embedded, 0 unembedded, 0 failed chunks
```

---

## Phase 1 — Ingest 8 Registered PENDING Candidates

These are already registered in `document_registry.json` with SHA-256 IDs. PDFs exist in `datasets/raw/`. Each needs: extraction → persistence → embedding.

| Order | File | Publisher | Document ID (SHA-256 prefix) | Topic |
|-------|------|-----------|------------------------------|-------|
| 1 | `company_reports/microsoft_2025_10k.pdf` | Microsoft Corp. | `afc63690...` | AI company / financial |
| 2 | `company_reports/amazon_2025_10k.pdf` | Amazon.com, Inc. | `2fc39243...` | Cloud / AI company |
| 3 | `company_reports/salesforce_2025_10k.pdf` | Salesforce, Inc. | `2659583a...` | Enterprise AI |
| 4 | `company_reports/tsmc_2025_20f.pdf` | TSMC | `923117ac...` | Semiconductors |
| 5 | `infrastructure_reports/iea_energy_ai_2025.pdf` | IEA | `b287871d...` | Energy / environmental |
| 6 | `infrastructure_reports/oecd_ai_science_2023.pdf` | OECD | `90b6de48...` | AI applications / science |
| 7 | `infrastructure_reports/oecd_sti_outlook_2025.pdf` | OECD | `feb4da12...` | AI policy / global |
| 8 | `company_reports/intel_2025_10k.pdf` | Intel Corp. | `4925fb2e...` | Semiconductors |

**Per-document commands:**

```bash
# Replace <...> with actual values from document_registry.json
python3 scripts/ingest_document.py \
  --file datasets/raw/<file> \
  --url <source_url> \
  --title <title> \
  --publisher <publisher> \
  --published-at <date> \
  --document-id <sha256>

python3 scripts/test_neo4j_gemini.py --document-id <sha256>
```

---

## Phase 2 — Ingest 17 NEWLY DOWNLOADED Documents

These PDFs are in `datasets/raw/` but NOT yet registered in `document_registry.json`. Each needs: SHA-256 computation → registry registration → extraction → persistence → embedding.

13 directly downloaded in this session:

| Order | File | Publisher | Source URL | Topic | Priority |
|-------|------|-----------|------------|-------|----------|
| 1 | `adbe-10k-fy25-final.pdf` | Adobe Inc. | Adobe investor relations PDF | Creative software / AI | High |
| 2 | `cisco_2025_10k.pdf` | Cisco Systems, Inc. | Cisco investor relations cloudfront PDF | Networking / AI infrastructure | High |
| 3 | `oracle_2025_10k.pdf` | Oracle Corp. | Oracle investor relations cloudfront PDF | Enterprise software / cloud | High |
| 4 | `deepseek_v3_technical_report.pdf` | DeepSeek-AI | `https://arxiv.org/pdf/2412.19437` | MoE LLM (671B) | High |
| 5 | `deepseek_r1_technical_report.pdf` | DeepSeek-AI | `https://arxiv.org/pdf/2501.12948` | Reasoning model | High |
| 6 | `qwen25_technical_report.pdf` | Qwen Team | `https://arxiv.org/pdf/2412.15115` | Foundation model | High |
| 7 | `llama3_herd_of_models.pdf` | Meta AI | `https://arxiv.org/pdf/2407.21783` | Llama 3 / 3.1 (405B) | High |
| 8 | `Mistral_Large_3_-_Technical_Documentation_for_Downstream_Providers.pdf` | Mistral AI | legal.mistral.ai PDF | Mistral Large 3 | Medium |
| 9 | `nvidia_blackwell_arch_tech_brief.pdf` | NVIDIA | NVIDIA CDN PDF | Blackwell GPU architecture | Medium |
| 10 | `hai_ai_index_report_2025.pdf` | Stanford HAI | Stanford HAI PDF | AI industry adoption | Medium |
| 11 | `eu_ai_act_2024.pdf` | EU | EUR-Lex OJ PDF | AI regulation / governance | Medium |
| 12 | `Frontier_AI_Trends_Report_-_AI_Security_Institute.pdf` | UK AISI | AISI S3 PDF | AI safety trends | Medium |
| 13 | `international_scientific_report_on_the_safety_of_advanced_ai_interim_report.pdf` | Intl Panel | UK gov assets PDF | Intl AI safety (interim) | Medium |

4 already in raw subdirectories (not yet registered):

| Order | File | Publisher | Source URL | Topic | Priority |
|-------|------|-----------|------------|-------|----------|
| 14 | `company_reports/amazon_2025_annual_report.pdf` | Amazon.com, Inc. | Amazon IR page | Cloud / AI company | Medium |
| 15 | `company_reports/nvidia_2026_annual_report.pdf` | NVIDIA Corp. | NVIDIA IR page | AI chips / datacenter | Medium |
| 16 | `company_reports/broadcom_2025_10k.pdf` | Broadcom Inc. | Broadcom IR page (403 on direct URL — retry alternate) | Semiconductors | Medium |
| 17 | `model_reports/anthropic_claude_opus45_system_card.pdf` | Anthropic | Anthropic CDN | Claude Opus 4.5 | Medium |

**Per-document commands:**

```bash
# Step 1: Compute SHA-256
sha256sum datasets/raw/<file>

# Step 2: Register in document_registry.json (add entry with document_id=sha256, file_name, source_url, title, publisher, published_at, source_type, processing_status="pending")

# Step 3: Ingest
python3 scripts/ingest_document.py \
  --file datasets/raw/<file> \
  --url <source_url> \
  --title <title> \
  --publisher <publisher> \
  --published-at <date> \
  --document-id <sha256>

# Step 4: Embed
python3 scripts/test_neo4j_gemini.py --document-id <sha256>
```

```bash
# Step 1: Compute SHA-256
sha256sum datasets/raw/<file>

# Step 2: Register in document_registry.json (add entry with document_id=sha256, file_name, source_url, title, publisher, published_at, source_type, processing_status="pending")

# Step 3: Ingest
python3 scripts/ingest_document.py \
  --file datasets/raw/<file> \
  --url <source_url> \
  --title <title> \
  --publisher <publisher> \
  --published-at <date> \
  --document-id <sha256>

# Step 4: Embed
python3 scripts/test_neo4j_gemini.py --document-id <sha256>
```

---

## Phase 3 — Additional Documents to Reach 50-60 Target

After Phase 2, we'll have ~43 unique documents. Need ~7-17 more. Candidates to identify and download:

| Candidate | Publisher | Source URL | Topic | Category Gap |
|-----------|-----------|------------|-------|--------------|
| OECD "Benefits of AI openness" | OECD | `https://www.oecd.org/content/dam/oecd/en/publications/reports/2026/05/benefits-of-ai-openness_40eaff39/746e8c9a-en.pdf` | Open-source AI ecosystem | C (open-source gap) |
| Netflix 10-K FY2025 | Netflix | Blocked (451) — try alternate source | Streaming / AI recommendations | A (consumer AI) |
| Broadcom 10-K FY2025 | Broadcom | Blocked (403) — try alternate source | Semiconductors / infrastructure | A |
| SAP 20-F FY2025 | SAP | Blocked (403) — try SEC EDGAR | Enterprise software | A |
| Anthropic Economic Index (duplicate?) | Anthropic | Already have | — | — |

**Note:** Failed downloads (SAP, Broadcom, Netflix) should be retried via alternate sources (SEC EDGAR, company IR pages) before giving up.

---

## Resume Checklist (when quota resets)

```
[ ] Phase 0: NVIDIA 13 embeddings → verify 160/160 embedded
[ ] Phase 1: 8 PENDING candidates (Microsoft, Amazon, Salesforce, TSMC, IEA, OECD x2, Intel)
[ ] Phase 2: 17 DOWNLOADED documents (Adobe, Cisco, Oracle, DeepSeek-V3, DeepSeek-R1, Qwen2.5, Llama 3, Mistral Large 3, Blackwell, Stanford AI Index 2025, EU AI Act, UK AISI, Intl AI Safety Report, Amazon annual, NVIDIA 2026, Broadcom, Claude Opus 4.5)
[ ] Phase 3: Additional documents to reach 50-60 target
[ ] Final: Verify all documents have 0 unembedded evidence
```

**Critical:** Do NOT retry Gemini API calls while quota is exhausted. Each failed call wastes quota. Wait for the daily reset, then execute Phase 0 → Phase 1 → Phase 2 → Phase 3 in order.
