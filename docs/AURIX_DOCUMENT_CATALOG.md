# AURIX Document Catalog

**Catalog Date:** 2026-12-16 (UTC)
**Total PDFs in `datasets/raw/`:** 47
**Target:** 50-60 fully ingested documents
**Gemini API Quota:** EXHAUSTED — all ingestion/embedding blocked until quota reset

---

## Legend

| Status | Meaning |
|--------|---------|
| `VERIFIED` | Fully ingested, extracted, persisted, embedded (0 unembedded) |
| `PARTIAL` | Extracted and persisted, but has unembedded evidence (blocked by quota) |
| `PENDING` | Registered in document registry, PDF in raw/, not yet ingested |
| `DOWNLOADED` | PDF downloaded, not yet registered or ingested |
| `TEST` | Test/seed file, not part of knowledge base |

---

## Category A — Company Financials (10-Ks, Annual Reports)

| # | File | Publisher | Status | Topic |
|---|------|-----------|--------|-------|
| A1 | `company_reports/alphabet_2025_annual_report.pdf` | Alphabet Inc. | VERIFIED | AI company / financial |
| A2 | `company_reports/amd_2025_annual_report.pdf` | AMD | VERIFIED | Semiconductors / AI chips |
| A3 | `company_reports/meta_2025_annual_report.pdf` | Meta Platforms, Inc. | VERIFIED | AI company / social |
| A4 | `company_reports/nvidia_2025_10k.pdf` | NVIDIA Corp. | PARTIAL | AI chips / datacenter (13 unembedded) |
| A5 | `NVDA-F3Q27-Quarterly-Presentation.pdf` | NVIDIA Corp. | VERIFIED | Investor presentation |
| A6 | `company_reports/amazon_2025_10k.pdf` | Amazon.com, Inc. | PENDING | Cloud / AI company |
| A7 | `company_reports/amazon_2025_annual_report.pdf` | Amazon.com, Inc. | DOWNLOADED | Cloud / AI company |
| A8 | `company_reports/intel_2025_10k.pdf` | Intel Corp. | PENDING | Semiconductors / AI chips |
| A9 | `company_reports/microsoft_2025_10k.pdf` | Microsoft Corp. | PENDING | AI company / cloud |
| A10 | `company_reports/salesforce_2025_10k.pdf` | Salesforce, Inc. | PENDING | Enterprise AI / CRM |
| A11 | `company_reports/tsmc_2025_20f.pdf` | TSMC | PENDING | Semiconductor manufacturing |
| A12 | `company_reports/nvidia_2026_annual_report.pdf` | NVIDIA Corp. | DOWNLOADED | AI chips / datacenter |
| A13 | `company_reports/broadcom_2025_10k.pdf` | Broadcom Inc. | DOWNLOADED | Semiconductors / infrastructure |
| A14 | `adbe-10k-fy25-final.pdf` | Adobe Inc. | DOWNLOADED | Creative software / AI |
| A15 | `cisco_2025_10k.pdf` | Cisco Systems, Inc. | DOWNLOADED | Networking / AI infrastructure |
| A16 | `oracle_2025_10k.pdf` | Oracle Corp. | DOWNLOADED | Enterprise software / cloud |

**Category A total: 16 documents**

---

## Category B — AI Research / Model Technical Reports / System Cards

| # | File | Publisher | Status | Topic |
|---|------|-----------|--------|-------|
| B1 | `model_reports/openai_gpt4o_system_card.pdf` | OpenAI | VERIFIED | GPT-4o system card |
| B2 | `model_reports/openai_gpt5_system_card.pdf` | OpenAI | VERIFIED | GPT-5 system card |
| B3 | `model_reports/openai_o3_o4mini_system_card.pdf` | OpenAI | VERIFIED | o3 / o4-mini system card |
| B4 | `model_reports/anthropic_claude_opus4_sonnet4_system_card.pdf` | Anthropic | VERIFIED | Claude Opus 4 & Sonnet 4 |
| B5 | `model_reports/anthropic_claude_sonnet45_system_card.pdf` | Anthropic | VERIFIED | Claude Sonnet 4.5 |
| B6 | `model_reports/google_gemini_2_5_report.pdf` | Google DeepMind | VERIFIED | Gemini 2.5 technical report |
| B7 | `model_reports/google_gemini_3_pro_model_card.pdf` | Google DeepMind | VERIFIED | Gemini 3 Pro model card |
| B8 | `model_reports/anthropic_claude_opus45_system_card.pdf` | Anthropic | DOWNLOADED | Claude Opus 4.5 system card |
| B9 | `deepseek_v3_technical_report.pdf` | DeepSeek-AI | DOWNLOADED | DeepSeek-V3 MoE (671B params) |
| B10 | `deepseek_r1_technical_report.pdf` | DeepSeek-AI | DOWNLOADED | DeepSeek-R1 reasoning model |
| B11 | `qwen25_technical_report.pdf` | Qwen Team | DOWNLOADED | Qwen2.5 technical report |
| B12 | `llama3_herd_of_models.pdf` | Meta AI | DOWNLOADED | Llama 3 / 3.1 (405B) |
| B13 | `Mistral_Large_3_-_Technical_Documentation_for_Downstream_Providers.pdf` | Mistral AI | DOWNLOADED | Mistral Large 3 tech doc |
| B14 | `nvidia_blackwell_arch_tech_brief.pdf` | NVIDIA | DOWNLOADED | Blackwell GPU architecture |

**Category B total: 14 documents**

---

## Category C — AI Safety / Governance / Standards

| # | File | Publisher | Status | Topic |
|---|------|-----------|--------|-------|
| C1 | `NIST.AI.100-1.pdf` | NIST | VERIFIED | AI RMF 1.0 |
| C2 | `NIST.AI.100-2e2025.pdf` | NIST | VERIFIED | Adversarial ML taxonomy |
| C3 | `NIST.AI.100-4.pdf` | NIST | VERIFIED | Synthetic content risks |
| C4 | `NIST.AI.600-1.pdf` | NIST | VERIFIED | GenAI risk management profile |
| C5 | `eu_gpai_safety_security_chapter.pdf` | European Commission | VERIFIED | GPAI Code of Practice |
| C6 | `eu_ai_act_2024.pdf` | EU | DOWNLOADED | EU AI Act (Regulation 2024/1689) |
| C7 | `Frontier_AI_Trends_Report_-_AI_Security_Institute.pdf` | UK AISI | DOWNLOADED | Frontier AI trends (2025) |
| C8 | `international_scientific_report_on_the_safety_of_advanced_ai_interim_report.pdf` | Intl Scientific Panel | DOWNLOADED | Intl AI safety report (interim) |
| C9 | `anthropic_economic_index_paper.pdf` | Anthropic | VERIFIED | Economic tasks performed with AI |
| C10 | `verizon_dbir_2025.pdf` | Verizon Business | VERIFIED | Data breach investigations |

**Category C total: 10 documents**

---

## Category D — Industry Adoption / Global Landscape / Infrastructure

| # | File | Publisher | Status | Topic |
|---|------|-----------|--------|-------|
| D1 | `stanford_ai_index_2026.pdf` | Stanford HAI | VERIFIED | AI Index Report 2026 |
| D2 | `hai_ai_index_report_2025.pdf` | Stanford HAI | DOWNLOADED | AI Index Report 2025 |
| D3 | `infrastructure_reports/ifr_world_robotics_2026_executive_summary.pdf` | IFR | VERIFIED | World Robotics 2026 |
| D4 | `infrastructure_reports/iea_energy_ai_2025.pdf` | IEA | PENDING | Energy & AI / data centres |
| D5 | `infrastructure_reports/oecd_ai_science_2023.pdf` | OECD | PENDING | AI in science |
| D6 | `infrastructure_reports/oecd_sti_outlook_2025.pdf` | OECD | PENDING | STI Outlook 2025 |

**Category D total: 6 documents**

---

## Test / Seed Files

| # | File | Status |
|---|------|--------|
| T1 | `test_document.pdf` | TEST |

**Test total: 1 document**

---

## Summary by Status

| Status | Count |
|--------|-------|
| VERIFIED | 20 |
| PARTIAL | 1 (NVIDIA 10-K — 13 unembedded) |
| PENDING | 8 (registered, not yet ingested) |
| DOWNLOADED | 17 (PDF in raw/, not registered or ingested) |
| TEST | 1 (test_document.pdf) |
| **Total** | **47** |

**Note:** Some DOWNLOADED files may duplicate PENDING registry entries (e.g., `amazon_2025_annual_report.pdf` vs `amazon_2025_10k.pdf`). After dedup, ~43-45 unique documents. SHA-256 deduplication against registry confirmed all 13 directly downloaded files are non-duplicate.

**Gap to 50-60 target:** ~5-17 more unique documents needed (after dedup).

---

## Source URLs for DOWNLOADED Documents (for registry registration)

| File | Source URL |
|------|------------|
| `adbe-10k-fy25-final.pdf` | `https://www.adobe.com/cc-shared/assets/investor-relations/pdfs/adbe-10k-fy25-final.pdf` |
| `cisco_2025_10k.pdf` | `https://d18rn0p25nwr6d.cloudfront.net/CIK-0000858877/6c821d1a-cf4e-4310-9801-df9399aa701b.pdf` |
| `deepseek_r1_technical_report.pdf` | `https://arxiv.org/pdf/2501.12948` |
| `deepseek_v3_technical_report.pdf` | `https://arxiv.org/pdf/2412.19437` |
| `eu_ai_act_2024.pdf` | `https://eur-lex.europa.eu/legal-content/EN/TXT/PDF/?uri=OJ:L_202401689` |
| `Frontier_AI_Trends_Report_-_AI_Security_Institute.pdf` | `https://aisi.s3.eu-west-2.amazonaws.com/Frontier+AI+Trends+Report+-+AI+Security+Institute.pdf` |
| `hai_ai_index_report_2025.pdf` | `https://hai.stanford.edu/assets/files/hai_ai_index_report_2025.pdf?v=1763403967` |
| `international_scientific_report_on_the_safety_of_advanced_ai_interim_report.pdf` | `https://assets.publishing.service.gov.uk/media/6716673b96def6d27a4c9b24/international_scientific_report_on_the_safety_of_advanced_ai_interim_report.pdf` |
| `llama3_herd_of_models.pdf` | `https://arxiv.org/pdf/2407.21783` |
| `Mistral_Large_3_-_Technical_Documentation_for_Downstream_Providers.pdf` | `https://legal.mistral.ai/documents/Mistral%20Large%203%20-%20Technical%20Documentation%20for%20Downstream%20Providers.pdf` |
| `nvidia_blackwell_arch_tech_brief.pdf` | `https://dam-cdn.nvd.orangelogic.com/AssetLink/gl2l4l4812s5fw0p614s6i8bv6mi3vx5.pdf` |
| `oracle_2025_10k.pdf` | `https://d18rn0p25nwr6d.cloudfront.net/CIK-0001341439/7455eba6-bb80-41d3-96b7-12111eae648c.pdf` |
| `qwen25_technical_report.pdf` | `https://arxiv.org/pdf/2412.15115` |

**Failed downloads:** SAP 20-F (403), Broadcom 2025 10-K (403 on both URLs), Netflix 10-K (451)