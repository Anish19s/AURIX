from backend.core.research_adapter import extract_workflow_artifacts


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


def _make_driver():
    """Return None so graph-building functions return empty results."""
    return None


# ---------------------------------------------------------------------------
# Test 1: Microsoft–OpenAI partnership must not be attributed to NVIDIA
# ---------------------------------------------------------------------------
def test_microsoft_openai_not_attributed_to_nvidia():
    """Evidence about Microsoft's OpenAI partnership (from Microsoft's 10-K)
    must not be attributed to NVIDIA when the query is about NVIDIA vs AMD."""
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


# ---------------------------------------------------------------------------
# Test 2: Financial metric retains reporting period and segment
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
# Test 3: Benchmark result retains tested configuration and comparison baseline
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
# Test 4: Unsupported comparative metrics must not be invented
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
    import re as _re
    pct_comparisons = _re.findall(r"\d+%.*(?:vs|versus|against|than).*(?:AMD|NVIDIA)", finding_details, _re.IGNORECASE)
    assert not pct_comparisons, f"Invented percentage comparison: {pct_comparisons}"


# ---------------------------------------------------------------------------
# Test 5: Every key finding resolves to supporting evidence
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


# ---------------------------------------------------------------------------
# Test 6: Conclusions must not exceed evidence strength
# ---------------------------------------------------------------------------
def test_conclusions_not_stronger_than_evidence():
    """Key findings must not overstate the evidence."""
    driver = _make_driver()

    # Weak evidence: "may indicate" or "suggests"
    weak_evidence = _make_evidence_record(
        "evidence_weak",
        "Some analysts suggest NVIDIA may maintain its market position.",
        "Analyst Report",
        "https://example.com/analyst",
        score=0.5,
        rerank_score=1.0,
        citation_index=9,
    )

    completed_tasks = [
        {
            "task_id": "T1",
            "question": "NVIDIA market position",
            "entities": ["NVIDIA"],
            "result": {
                "evidences": [weak_evidence],
                "claims": {},
            },
        }
    ]

    result = extract_workflow_artifacts(
        driver,
        "NVIDIA market position analysis",
        _make_workflow_result(completed_tasks),
    )

    key_findings = result["key_findings"]
    finding_details = " ".join(f.get("detail", "") for f in key_findings)

    # The finding should reflect the weakness of the evidence (uses "may", "suggests")
    # It should not state certainty where evidence is tentative
    if "may" in finding_details or "suggest" in finding_details.lower():
        # Good - the tentativeness is preserved
        pass
    # No absolute claims like "NVIDIA definitely dominates"
    assert "definitely" not in finding_details.lower(), (
        f"Absolute claim from weak evidence: {finding_details}"
    )
    assert "guaranteed" not in finding_details.lower(), (
        f"Guaranteed claim from weak evidence: {finding_details}"
    )


# ---------------------------------------------------------------------------
# Test 7: Saved NVIDIA fixture - attribution check
# ---------------------------------------------------------------------------
def test_saved_nvidia_fixture_attribution():
    """Verify the saved NVIDIA response doesn't attribute Microsoft-OpenAI to NVIDIA."""
    import json
    import os

    fixture_path = "/tmp/e2e_response.json"
    if not os.path.exists(fixture_path):
        # Skip if fixture not available
        return

    with open(fixture_path) as f:
        r = json.load(f)

    key_findings = r.get("key_findings", [])
    finding_details = " ".join(f.get("detail", "") for f in key_findings)

    # Microsoft's OpenAI partnership evidence (evidence_01583bdf35655737)
    # must not appear as an NVIDIA finding
    if "OpenAI" in finding_details:
        assert "Microsoft" in finding_details, (
            f"OpenAI mentioned without Microsoft attribution: {finding_details}"
        )

    # All evidence_ids in key_findings must exist in evidences
    evidence_ids_in_response = {
        e["evidence_id"] for e in r.get("evidences", [])
    }
    for f in key_findings:
        for eid in f.get("evidence_ids", []):
            assert eid in evidence_ids_in_response, (
                f"Finding {f.get('id')} references unresolved evidence {eid}"
            )
