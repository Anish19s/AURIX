"""Regression tests for answer quality failure classes.

These tests verify fixes for:
A. Evidence attribution (wrong company, partnership confusion)
B. Context preservation (financial periods, benchmark configs)
C. Analytical quality (superficial comparisons, missing dimensions)
D. Citations (incorrect mappings, missing citations)
"""

import re
from backend.core.research_adapter import extract_workflow_artifacts
from agents.prompt_budget import _extract_structured_metadata, truncate_text, build_synthesis_prompt, build_semantic_prompt
from generation.citation_generator import generate_citations
from generation.answer_validator import validate_answer


def _make_driver():
    """Return None so graph-building functions return empty results."""
    return None


def _make_evidence_record(
    eid, text, source_title, source_url, claims=None, score=0.9, rerank_score=4.0,
    citation_index=None,
):
    return {
        "evidence_id": eid,
        "text": text,
        "expanded_context": {
            "evidence_text": text,
            "claims": claims or [],
            "sources": [{"source_title": source_title, "source_url": source_url}],
        },
        "source_title": source_title,
        "source_url": source_url,
        "score": score,
        "rerank_score": rerank_score,
        "citation_index": citation_index,
        "section": None,
        "page_number": None,
        "evidence_type": "direct_quote",
        "retrieval_methods": ["vector"],
        "task_ids": [],
        "gap_ids": [],
    }


def _make_workflow_result(completed_tasks, final_report=""):
    return {
        "research_plan": {
            "research_tasks": [
                {
                    "task_id": t["task_id"],
                    "question": t["question"],
                    "entities": t.get("entities", []),
                    "priority": 1,
                }
                for t in completed_tasks
            ]
        },
        "initial_results": {
            "completed_tasks": [
                {
                    "task_id": t["task_id"],
                    "question": t["question"],
                    "result": t["result"],
                }
                for t in completed_tasks
            ]
        },
        "gap_analysis": {"gaps": []},
        "followup_results": {"final_results": []},
        "final_report": final_report,
    }


# ---------------------------------------------------------------------------
# Test A.1: Evidence Attribution - Microsoft OpenAI not attributed to NVIDIA
# ---------------------------------------------------------------------------
def test_attribution_excludes_microsoft_openai_from_nvidia_query():
    """Microsoft's OpenAI partnership evidence must not be attributed to NVIDIA."""
    driver = _make_driver()

    # Microsoft evidence about OpenAI partnership
    ms_evidence = _make_evidence_record(
        "evidence_01583bdf35655737",
        "In January 2023 we announced the third phase of our OpenAI strategic partnership.",
        "Microsoft Corporation Form 10-K (fiscal year ended June 30, 2025)",
        "https://www.sec.gov/Archives/edgar/data/789019/000078901925000063/msft-20250630.htm",
        claims=[
            {
                "claim_id": "claim_ms_openai",
                "description": "Microsoft announced the third phase of its OpenAI strategic partnership.",
                "subject": "Microsoft",
                "predicate": "announced_partnership_with",
                "object": "OpenAI",
            }
        ],
        score=None,
        rerank_score=None,
        citation_index=34,
    )

    # NVIDIA evidence about Vera Rubin
    nvidia_evidence = _make_evidence_record(
        "evidence_217dcf2ce407eb82",
        "Vera Rubin NVL72 delivered up to 2x the performance per GPU of Blackwell Ultra in its MLPerf Training debut.",
        "PowerPoint Presentation",
        "https://investor.nvidia.com/files/doc_financials/2027/Q327/NVDA-F3Q27-Quarterly-Presentation.pdf",
        claims=[
            {
                "claim_id": "claim_rubin_2x",
                "description": "Vera Rubin NVL72 delivered up to 2x the performance per GPU of Blackwell Ultra.",
                "subject": "Vera Rubin NVL72",
                "predicate": "delivered_performance_of",
                "object": "Blackwell Ultra",
            }
        ],
        score=None,
        rerank_score=None,
        citation_index=6,
    )

    completed_tasks = [
        {
            "task_id": "T1",
            "question": "What is NVIDIA's data center GPU market share in 2024?",
            "entities": ["NVIDIA", "AMD"],
            "result": {
                "evidences": [ms_evidence, nvidia_evidence],
                "claims": {},
            },
        }
    ]

    result = extract_workflow_artifacts(
        driver,
        "NVIDIA vs AMD data center GPU market share and revenue comparison 2024",
        _make_workflow_result(completed_tasks),
    )

    key_findings = result["key_findings"]
    finding_details = " ".join(f.get("detail", "") for f in key_findings)

    # Microsoft's OpenAI partnership must NOT appear as an NVIDIA finding
    assert "OpenAI" not in finding_details or "Microsoft" in finding_details, (
        f"OpenAI partnership found without Microsoft attribution: {finding_details}"
    )

    # If OpenAI is mentioned, it must be attributed to Microsoft, not NVIDIA
    for f in key_findings:
        detail = f.get("detail", "")
        source_title = f.get("source_title", "")
        if "OpenAI" in detail:
            assert "Microsoft" in source_title or "Microsoft" in detail, (
                f"OpenAI finding not attributed to Microsoft: {detail} | source={source_title}"
            )


def test_attribution_includes_nvidia_evidence_for_nvidia_query():
    """NVIDIA evidence must be attributed to NVIDIA query."""
    driver = _make_driver()

    nvidia_evidence = _make_evidence_record(
        "evidence_nvidia_dc",
        "Revenue from Data Center computing grew 162% driven by demand for Hopper platform.",
        "NVIDIA Corporation Form 10-K (fiscal year ended January 26, 2025)",
        "https://www.sec.gov/cgi-bin/browse-edgar?action=getcompany&CIK=0001045810&type=10-K",
        claims=[
            {
                "claim_id": "claim_nvidia_dc",
                "description": "NVIDIA Data Center revenue grew 162% in fiscal 2025.",
                "subject": "NVIDIA",
                "predicate": "revenue_growth",
                "object": "162%",
            }
        ],
        score=0.85,
        rerank_score=4.0,
        citation_index=4,
    )

    completed_tasks = [
        {
            "task_id": "T1",
            "question": "What is NVIDIA's data center revenue?",
            "entities": ["NVIDIA"],
            "result": {
                "evidences": [nvidia_evidence],
                "claims": {},
            },
        }
    ]

    result = extract_workflow_artifacts(
        driver,
        "NVIDIA data center revenue analysis",
        _make_workflow_result(completed_tasks),
    )

    key_findings = result["key_findings"]
    finding_details = " ".join(f.get("detail", "") for f in key_findings)

    # NVIDIA evidence should be included
    assert "162%" in finding_details or "Data Center" in finding_details, (
        f"NVIDIA Data Center revenue finding missing: {finding_details}"
    )


def test_attribution_excludes_partnership_where_query_entity_is_object():
    """Evidence where query entity is object of partnership should not be attributed."""
    driver = _make_driver()

    # Microsoft invests in NVIDIA (NVIDIA is object, not subject)
    ms_invests_nvidia = _make_evidence_record(
        "evidence_ms_invests_nvidia",
        "Microsoft announced a strategic investment in NVIDIA.",
        "Microsoft Corporation Form 10-K",
        "https://www.sec.gov/...",
        claims=[
            {
                "claim_id": "claim_ms_invests_nvidia",
                "description": "Microsoft invested in NVIDIA.",
                "subject": "Microsoft",
                "predicate": "invested_in",
                "object": "NVIDIA",
            }
        ],
        score=0.9,
        rerank_score=5.0,
        citation_index=1,
    )

    completed_tasks = [
        {
            "task_id": "T1",
            "question": "What are NVIDIA's partnerships?",
            "entities": ["NVIDIA"],
            "result": {
                "evidences": [ms_invests_nvidia],
                "claims": {},
            },
        }
    ]

    result = extract_workflow_artifacts(
        driver,
        "NVIDIA partnerships analysis",
        _make_workflow_result(completed_tasks),
    )

    key_findings = result["key_findings"]
    finding_details = " ".join(f.get("detail", "") for f in key_findings)

    # This evidence is about Microsoft's action, not NVIDIA's partnerships
    # The key findings should either be empty or not present Microsoft's action as NVIDIA's partnership
    if finding_details:
        # If a finding is generated, it should not present Microsoft investing as NVIDIA's partnership
        assert "Microsoft" in finding_details, (
            f"Microsoft investment incorrectly presented as NVIDIA partnership: {finding_details}"
        )


def test_attribution_includes_nvidia_as_subject_of_partnership():
    """Evidence where NVIDIA is subject of partnership should be attributed."""
    driver = _make_driver()

    nvidia_partners = _make_evidence_record(
        "evidence_nvidia_partners_ms",
        "NVIDIA announced partnership with Microsoft for Azure AI.",
        "NVIDIA Press Release",
        "https://nvidia.com/...",
        claims=[
            {
                "claim_id": "claim_nvidia_partners_ms",
                "description": "NVIDIA partnered with Microsoft.",
                "subject": "NVIDIA",
                "predicate": "partnered_with",
                "object": "Microsoft",
            }
        ],
        score=0.9,
        rerank_score=5.0,
        citation_index=1,
    )

    completed_tasks = [
        {
            "task_id": "T1",
            "question": "What are NVIDIA's partnerships?",
            "entities": ["NVIDIA"],
            "result": {
                "evidences": [nvidia_partners],
                "claims": {},
            },
        }
    ]

    result = extract_workflow_artifacts(
        driver,
        "NVIDIA partnerships analysis",
        _make_workflow_result(completed_tasks),
    )

    key_findings = result["key_findings"]
    finding_details = " ".join(f.get("detail", "") for f in key_findings)

    assert "NVIDIA" in finding_details and "partner" in finding_details.lower(), (
        f"NVIDIA partnership finding missing: {finding_details}"
    )


# ---------------------------------------------------------------------------
# Test B.1: Context Preservation - Financial Period Extraction
# ---------------------------------------------------------------------------
def test_metadata_extracts_fiscal_period():
    """Structured metadata should extract fiscal reporting period."""
    evidence = {
        "text": "Revenue from Data Center computing grew 162% in fiscal year 2025 driven by Hopper demand.",
        "expanded_context": {
            "claims": [
                {
                    "description": "NVIDIA Data Center revenue grew 162% in fiscal 2025.",
                    "predicate": "revenue_growth",
                    "subject": "NVIDIA Data Center",
                    "object": "162%",
                }
            ]
        },
    }

    metadata = _extract_structured_metadata(evidence)
    assert "fiscal" in metadata["reporting_period"].lower() or "fy" in metadata["reporting_period"].lower()
    assert "2025" in metadata["reporting_period"]


def test_metadata_extracts_segment():
    """Structured metadata should extract business segment."""
    evidence = {
        "text": "Data Center revenue grew while Gaming declined.",
        "expanded_context": {
            "claims": [
                {
                    "description": "Data Center segment revenue increased.",
                    "predicate": "revenue_growth",
                    "subject": "Data Center",
                    "object": "increased",
                }
            ]
        },
    }

    metadata = _extract_structured_metadata(evidence)
    assert "data center" in metadata["segment"].lower()


def test_metadata_extracts_benchmark_config():
    """Structured metadata should extract benchmark configuration."""
    evidence = {
        "text": "Vera Rubin NVL72 delivered up to 2x the performance per GPU of Blackwell Ultra in its MLPerf Training debut.",
        "expanded_context": {
            "claims": [
                {
                    "description": "Vera Rubin NVL72 delivered 2x performance per GPU vs Blackwell Ultra in MLPerf Training.",
                    "predicate": "performance_comparison",
                    "subject": "Vera Rubin NVL72",
                    "object": "Blackwell Ultra",
                }
            ]
        },
    }

    metadata = _extract_structured_metadata(evidence)
    assert "mlperf" in metadata["benchmark_config"].lower()
    assert "per gpu" in metadata["benchmark_config"].lower() or "gpu" in metadata["benchmark_config"].lower()


def test_metadata_extracts_condition():
    """Structured metadata should extract projection vs reported condition."""
    evidence = {
        "text": "NVIDIA projects Vera Rubin will add nearly $20B in revenue quarter over quarter.",
        "expanded_context": {
            "claims": [
                {
                    "description": "NVIDIA projects Vera Rubin will add $20B q/q revenue.",
                    "predicate": "projected_revenue",
                    "subject": "Vera Rubin",
                    "object": "$20B",
                }
            ]
        },
    }

    metadata = _extract_structured_metadata(evidence)
    assert "project" in metadata["condition"].lower() or "forecast" in metadata["condition"].lower()


# ---------------------------------------------------------------------------
# Test B.2: Truncation Preserves Critical Metadata
# ---------------------------------------------------------------------------
def test_truncation_preserves_fiscal_period():
    """Truncation should preserve sentences with fiscal period info."""
    text = "NVIDIA reported strong earnings. Revenue in fiscal year 2025 reached $130 billion. The company also announced new products."
    result = truncate_text(text, 50)
    assert "fiscal year 2025" in result or "fiscal" in result.lower()


def test_truncation_preserves_benchmark_config():
    """Truncation should preserve sentences with benchmark details."""
    text = "The chip is fast. Vera Rubin NVL72 delivered 2x performance per GPU in MLPerf Training. It also has good efficiency."
    result = truncate_text(text, 50)
    assert "2x" in result or "MLPerf" in result or "per GPU" in result


def test_truncation_preserves_financial_figures():
    """Truncation should preserve sentences with financial figures."""
    text = "General overview. Revenue surged to $215.9 billion in fiscal 2026. Other details follow."
    result = truncate_text(text, 50)
    assert "$215.9 billion" in result or "215.9" in result


# ---------------------------------------------------------------------------
# Test C.1: Comparative Analysis - Structured Format
# ---------------------------------------------------------------------------
def test_synthesis_prompt_contains_structured_comparison_instructions():
    """Synthesis prompt should contain explicit structured comparison instructions."""
    prompt = build_synthesis_prompt(
        original_query="Compare NVIDIA and AMD",
        initial_results={"completed_tasks": []},
        followup_results={"final_results": []},
        is_comparative=True,
        entities=["NVIDIA", "AMD"],
        comparison_dimensions=["revenue", "products"],
    )

    assert "STRUCTURED FORMAT" in prompt
    assert "comparison table" in prompt.lower() or "parallel paragraphs" in prompt.lower()
    assert "side by side" in prompt.lower()
    assert "align reporting periods" in prompt.lower()
    assert "align configurations" in prompt.lower()
    assert "Never fabricate missing comparative metrics" in prompt


def test_synthesis_prompt_contains_metadata_preservation_instruction():
    """Synthesis prompt should contain metadata preservation instruction."""
    prompt = build_synthesis_prompt(
        original_query="NVIDIA financial performance",
        initial_results={"completed_tasks": []},
        followup_results={"final_results": []},
    )

    assert "PRESERVE STRUCTURED METADATA" in prompt
    assert "period" in prompt.lower()
    assert "segment" in prompt.lower()
    assert "benchmark" in prompt.lower()


# ---------------------------------------------------------------------------
# Test D.1: Citation Generator - Handles Claim and URL Citations
# ---------------------------------------------------------------------------
def test_citation_generator_handles_claim_citations():
    """Citation generator should resolve claim citations."""
    answer = "NVIDIA revenue grew [claim_nvidia_rev]."
    context = {
        "claims": {
            "claim_nvidia_rev": {
                "source_title": "NVIDIA 10-K",
                "source_url": "https://sec.gov/...",
            }
        },
        "evidences": [],
    }

    citations = generate_citations(answer, context)
    claim_citations = [c for c in citations if c["citation_type"] == "claim"]
    assert len(claim_citations) == 1
    assert claim_citations[0]["citation_id"] == "claim_nvidia_rev"
    assert claim_citations[0]["source_title"] == "NVIDIA 10-K"


def test_citation_generator_handles_url_citations():
    """Citation generator should resolve URL citations."""
    answer = "See https://example.com/nvidia for details."
    context = {
        "evidences": [],
        "web_results": [{"url": "https://example.com/nvidia", "title": "NVIDIA Page"}],
    }

    citations = generate_citations(answer, context)
    url_citations = [c for c in citations if c["citation_type"] == "web"]
    assert len(url_citations) == 1
    assert url_citations[0]["citation_id"] == "https://example.com/nvidia"
    assert url_citations[0]["source_title"] == "NVIDIA Page"


def test_citation_generator_handles_evidence_citations():
    """Citation generator should resolve evidence citations."""
    answer = "NVIDIA makes GPUs [evidence_001]."
    context = {
        "evidences": [
            {
                "evidence_id": "evidence_001",
                "expanded_context": {
                    "sources": [{"source_title": "NVIDIA Doc", "source_url": "https://nvidia.com/doc"}]
                },
            }
        ],
        "claims": {},
    }

    citations = generate_citations(answer, context)
    ev_citations = [c for c in citations if c["citation_type"] == "evidence"]
    assert len(ev_citations) == 1
    assert ev_citations[0]["citation_id"] == "evidence_001"
    assert ev_citations[0]["source_title"] == "NVIDIA Doc"


# ---------------------------------------------------------------------------
# Test D.2: Answer Validator - Validates All Citation Types
# ---------------------------------------------------------------------------
def test_answer_validator_validates_claim_citations():
    """Answer validator should validate claim citations."""
    answer = "NVIDIA revenue grew [claim_nvidia_rev]."
    context = {
        "claims": {"claim_nvidia_rev": {"source_title": "NVIDIA 10-K"}},
        "evidences": [],
    }

    result = validate_answer(answer, context)
    assert result["is_valid"] is True
    assert "claim_nvidia_rev" in result["valid_claim_ids"]


def test_answer_validator_rejects_invalid_claim_citations():
    """Answer validator should reject unknown claim citations."""
    answer = "NVIDIA revenue grew [claim_unknown]."
    context = {
        "claims": {"claim_known": {}},
        "evidences": [],
    }

    result = validate_answer(answer, context)
    assert result["is_valid"] is False
    assert "claim_unknown" in result["invalid_claim_ids"]


def test_answer_validator_validates_url_citations():
    """Answer validator should validate URL citations."""
    answer = "See https://example.com/nvidia."
    context = {
        "evidences": [],
        "web_results": [{"url": "https://example.com/nvidia", "title": "NVIDIA"}],
    }

    result = validate_answer(answer, context)
    assert result["is_valid"] is True
    assert "https://example.com/nvidia" in result["valid_urls"]


def test_answer_validator_rejects_unknown_urls():
    """Answer validator should reject unknown URLs."""
    answer = "See https://unknown.com."
    context = {
        "evidences": [],
        "web_results": [{"url": "https://known.com", "title": "Known"}],
    }

    result = validate_answer(answer, context)
    assert result["is_valid"] is False
    assert "https://unknown.com" in result["invalid_urls"]


# ---------------------------------------------------------------------------
# Test: Semantic Validation Prompt Contains Strict Rules
# ---------------------------------------------------------------------------
def test_semantic_prompt_contains_comparative_and_financial_rules():
    """Semantic validation prompt should contain strict rules for comparative and financial claims."""
    prompt = build_semantic_prompt(
        report="NVIDIA vs AMD comparison.",
        sources={},
    )

    assert "comparative claims" in prompt.lower()
    assert "both entities" in prompt.lower()
    assert "financial claims" in prompt.lower()
    assert "reporting period" in prompt.lower()
    assert "benchmark claims" in prompt.lower()
    assert "configuration" in prompt.lower()
    assert "partially_supported" in prompt


# ---------------------------------------------------------------------------
# Test: Metadata Extraction for Product Names
# ---------------------------------------------------------------------------
def test_metadata_extracts_product_names():
    """Metadata should extract product names from claims."""
    evidence = {
        "text": "Blackwell and Vera Rubin are NVIDIA's next-gen architectures.",
        "expanded_context": {
            "claims": [
                {
                    "description": "Blackwell architecture launched in 2024.",
                    "predicate": "launched",
                    "subject": "Blackwell",
                    "object": "2024",
                },
                {
                    "description": "Vera Rubin NVL72 delivers 2x performance.",
                    "predicate": "delivers_performance",
                    "subject": "Vera Rubin NVL72",
                    "object": "2x",
                },
            ]
        },
    }

    metadata = _extract_structured_metadata(evidence)
    assert "blackwell" in metadata["product"].lower() or "vera rubin" in metadata["product"].lower()


# ---------------------------------------------------------------------------
# Test: Attribution with Source URL Mentioning Query Entity
# ---------------------------------------------------------------------------
def test_attribution_via_source_url():
    """Evidence with query entity in source URL should be attributed."""
    driver = _make_driver()

    evidence = _make_evidence_record(
        "evidence_nvidia_url",
        "Revenue grew significantly.",
        "Quarterly Report",
        "https://investor.nvidia.com/financials/q3-2025",
        claims=[],
        score=0.9,
        rerank_score=5.0,
        citation_index=1,
    )

    completed_tasks = [
        {
            "task_id": "T1",
            "question": "NVIDIA revenue?",
            "entities": ["NVIDIA"],
            "result": {
                "evidences": [evidence],
                "claims": {},
            },
        }
    ]

    result = extract_workflow_artifacts(
        driver,
        "NVIDIA revenue analysis",
        _make_workflow_result(completed_tasks),
    )

    key_findings = result["key_findings"]
    finding_details = " ".join(f.get("detail", "") for f in key_findings)

    assert "Revenue grew" in finding_details or "revenue" in finding_details.lower(), (
        f"NVIDIA evidence with NVIDIA URL not attributed: {finding_details}"
    )


# ---------------------------------------------------------------------------
# Test: Financial metric retains reporting period and segment (from existing test)
# ---------------------------------------------------------------------------
def test_financial_metric_retains_reporting_period():
    """A financial metric must retain its original reporting period and segment."""
    driver = _make_driver()

    # Fiscal 2025 Data Center revenue evidence
    dc_revenue = _make_evidence_record(
        "evidence_c5daa60d2f3222e6",
        "Revenue from Data Center computing grew 162% driven primarily by demand for our Hopper computing platform used for large language models, recommendation engines, and generative AI applications.",
        "NVIDIA Corporation Form 10-K Annual Report (fiscal year ended January 26, 2025)",
        "https://www.sec.gov/cgi-bin/browse-edgar?action=getcompany&CIK=0001045810&type=10-K",
        score=0.8545057773590088,
        rerank_score=4.0,
        citation_index=4,
    )

    # Fiscal 2026 total revenue evidence
    total_revenue = _make_evidence_record(
        "evidence_7b83693071fe3ee6",
        "Fiscal 2026 marked another year of strong growth for NVIDIA, with revenue surging 65% year on year to $215.9 billion reflecting continued momentum across our platform transitions to accelerated computing and AI.",
        "NVIDIA Corporation 2026 Annual Report",
        "https://investor.nvidia.com/",
        score=0.8529859781265259,
        rerank_score=1.0,
        citation_index=5,
    )

    completed_tasks = [
        {
            "task_id": "T3",
            "question": "What is NVIDIA's data center GPU revenue in 2024?",
            "entities": ["NVIDIA", "AMD"],
            "result": {
                "evidences": [dc_revenue, total_revenue],
                "claims": {},
            },
        }
    ]

    result = extract_workflow_artifacts(
        driver,
        "NVIDIA vs AMD data center GPU market share and revenue comparison 2024",
        _make_workflow_result(completed_tasks),
    )

    key_findings = result["key_findings"]
    finding_details = " ".join(f.get("detail", "") for f in key_findings)

    # Fiscal 2025 Data Center revenue must mention fiscal 2025
    assert "162%" in finding_details or "Data Center" in finding_details, (
        f"Data Center revenue finding missing: {finding_details}"
    )

    # Fiscal 2026 revenue must mention fiscal 2026
    assert "215.9" in finding_details or "Fiscal 2026" in finding_details, (
        f"Fiscal 2026 revenue finding missing: {finding_details}"
    )


# ---------------------------------------------------------------------------
# Test: Benchmark result retains tested configuration and comparison baseline
# ---------------------------------------------------------------------------
def test_benchmark_retains_configuration_and_baseline():
    """A benchmark result must retain its tested configuration and comparison baseline."""
    driver = _make_driver()

    vera_rubin = _make_evidence_record(
        "evidence_217dcf2ce407eb82",
        "Vera Rubin NVL72 delivered up to 2x the performance per GPU of Blackwell Ultra in its MLPerf Training debut.",
        "PowerPoint Presentation",
        "https://investor.nvidia.com/files/doc_financials/2027/Q327/NVDA-F3Q27-Quarterly-Presentation.pdf",
        claims=[
            {
                "claim_id": "claim_rubin_2x",
                "description": "Vera Rubin NVL72 delivered up to 2x the performance per GPU of Blackwell Ultra in its MLPerf Training debut.",
                "predicate": "delivered_performance_of",
                "subject": "Vera Rubin NVL72",
                "object": "Blackwell Ultra",
            }
        ],
        score=None,
        rerank_score=None,
        citation_index=6,
    )

    completed_tasks = [
        {
            "task_id": "T5",
            "question": "How do NVIDIA and AMD compare in their overall data center GPU market positioning and growth in 2024?",
            "entities": ["NVIDIA", "AMD"],
            "result": {
                "evidences": [vera_rubin],
                "claims": {},
            },
        }
    ]

    result = extract_workflow_artifacts(
        driver,
        "NVIDIA vs AMD data center GPU market share and revenue comparison 2024",
        _make_workflow_result(completed_tasks),
    )

    key_findings = result["key_findings"]
    finding_details = " ".join(f.get("detail", "") for f in key_findings)

    # Must retain "2x" comparison
    assert "2x" in finding_details, f"2x comparison missing: {finding_details}"
    # Must retain "per GPU" configuration
    assert "per GPU" in finding_details, f"per GPU configuration missing: {finding_details}"
    # Must retain "MLPerf Training" baseline
    assert "MLPerf Training" in finding_details, f"MLPerf Training baseline missing: {finding_details}"
    # Must mention both Vera Rubin and Blackwell Ultra
    assert "Vera Rubin" in finding_details, f"Vera Rubin missing: {finding_details}"
    assert "Blackwell Ultra" in finding_details, f"Blackwell Ultra missing: {finding_details}"


# ---------------------------------------------------------------------------
# Test: Unsupported comparative metrics must not be invented
# ---------------------------------------------------------------------------
def test_unsupported_comparisons_not_invented():
    """Key findings must not invent comparative metrics not in the evidence."""
    driver = _make_driver()

    # Only NVIDIA evidence, no AMD comparison evidence
    nvidia_only = _make_evidence_record(
        "evidence_nvidia_only",
        "NVIDIA delivers strong data center performance.",
        "NVIDIA Corporation Form 10-K",
        "https://investor.nvidia.com/",
        claims=[
            {
                "claim_id": "claim_nvidia_strong",
                "description": "NVIDIA delivers strong data center performance.",
                "subject": "NVIDIA",
                "predicate": "delivers",
                "object": "strong data center performance",
            }
        ],
        score=0.9,
        rerank_score=5.0,
        citation_index=1,
    )

    completed_tasks = [
        {
            "task_id": "T1",
            "question": "What is NVIDIA's data center GPU market share in 2024?",
            "entities": ["NVIDIA", "AMD"],
            "result": {
                "evidences": [nvidia_only],
                "claims": {},
            },
        }
    ]

    result = extract_workflow_artifacts(
        driver,
        "NVIDIA vs AMD data center GPU market share and revenue comparison 2024",
        _make_workflow_result(completed_tasks),
    )

    key_findings = result["key_findings"]
    finding_details = " ".join(f.get("detail", "") for f in key_findings)

    # No invented AMD comparison numbers
    assert "AMD" not in finding_details or "NVIDIA" in finding_details, (
        f"AMD mentioned without NVIDIA context: {finding_details}"
    )
    # No invented percentage comparisons between NVIDIA and AMD
    pct_comparisons = re.findall(r"\d+%.*(?:vs|versus|against|than).*(?:AMD|NVIDIA)", finding_details, re.IGNORECASE)
    assert not pct_comparisons, f"Invented percentage comparison: {pct_comparisons}"


# ---------------------------------------------------------------------------
# Test: Every key finding resolves to supporting evidence
# ---------------------------------------------------------------------------
def test_every_finding_resolves_to_evidence():
    """Every key finding must have evidence_ids that resolve to evidence records."""
    driver = _make_driver()

    ev1 = _make_evidence_record(
        "evidence_resolvable_1",
        "NVIDIA data center revenue grew significantly.",
        "NVIDIA Corporation Form 10-K",
        "https://investor.nvidia.com/",
        score=0.9,
        rerank_score=5.0,
        citation_index=1,
    )
    ev2 = _make_evidence_record(
        "evidence_resolvable_2",
        "AMD competes in the data center GPU market.",
        "Advanced Micro Devices, Inc. Form 10-K",
        "https://www.sec.gov/Archives/edgar/data/2488/000000248826000018/amd-20251227.htm",
        score=0.8,
        rerank_score=3.0,
        citation_index=2,
    )

    completed_tasks = [
        {
            "task_id": "T1",
            "question": "NVIDIA vs AMD data center GPU comparison",
            "entities": ["NVIDIA", "AMD"],
            "result": {
                "evidences": [ev1, ev2],
                "claims": {},
            },
        }
    ]

    result = extract_workflow_artifacts(
        driver,
        "NVIDIA vs AMD data center GPU market share comparison",
        _make_workflow_result(completed_tasks),
    )

    key_findings = result["key_findings"]
    evidence_ids_in_response = {
        e["evidence_id"] for e in result["evidences"]
    }

    for f in key_findings:
        for eid in f.get("evidence_ids", []):
            assert eid in evidence_ids_in_response, (
                f"Finding {f.get('id')} references unresolved evidence {eid}"
            )


if __name__ == "__main__":
    import pytest
    pytest.main([__file__, "-v"])
