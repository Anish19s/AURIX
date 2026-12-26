"""Deterministic tests for synthesis-context evidence selection and the
entity-denial validation (no LLM calls)."""
from agents.prompt_budget import _evidence_line, _task_section
from generation.numbered_citations import validate_report_entity_denials


def _ev(eid, source_title, text, score):
    return {
        "evidence_id": eid,
        "source_title": source_title,
        "text": text,
        "score": score,
        "retrieval_methods": ["vector"],
        "expanded_context": {"claims": [], "sources": [{"source_title": source_title}]},
    }


def test_task_section_includes_evidence_across_entities():
    """Relevant per-entity evidence is not discarded before synthesis: the
    context includes the best evidence for each entity within budget."""
    task = {
        "task_id": "T1",
        "question": "Anthropic partnerships across NVIDIA/Microsoft/Amazon",
        "entities": ["Anthropic", "NVIDIA", "Microsoft", "Amazon"],
        "result": {
            "evidences": [
                _ev("E_low_nv", "NVIDIA 10-K", "nvidia low", 1.0),
                _ev("E_amz", "Amazon Press", "amazon compute deal", 8.0),
                _ev("E_ms", "Microsoft News", "microsoft partnership", 7.0),
                _ev("E_high", "Anthropic Blog", "anthropic top", 9.0),
            ],
            "claims": {},
        },
    }
    section = _task_section(task, 0, max_evidence=10, max_evidence_chars=400, max_claims=5)
    for eid in ("E_high", "E_amz", "E_ms", "E_low_nv"):
        assert eid in section, f"{eid} (entity evidence) was dropped from synthesis context"


def test_evidence_line_labels_entity():
    """Each evidence line states its entity so the synthesizer cannot mis-attribute
    an Intel-sourced snippet to NVIDIA (or any other company)."""
    ev = {
        "evidence_id": "evidence_0001",
        "text": "A compute deal was announced.",
        "expanded_context": {
            "claims": [{
                "claim_id": "C1", "predicate": "partnership",
                "subject": "Amazon", "object": "Anthropic",
                "description": "A compute deal was announced.",
            }],
            "sources": [{"source_title": "Amazon Press"}],
        },
        "retrieval_methods": ["vector"],
    }
    line = _evidence_line(ev, 500)
    # The line states the claim subject (Amazon) and object explicitly rather
    # than folding everything into a single ambiguous "entity=" label, and it
    # flags that no firm source issuer could be attributed.
    assert "subject=Amazon" in line
    assert "object=Anthropic" in line
    assert "attribution_ambiguous=source issuer unknown" in line
    assert "entity=common stock" not in line


def test_evidence_line_generic_subject_not_treated_as_entity():
    """A generic claim subject (e.g. 'common stock') must not be presented as
    the evidence entity; the source issuer and counterparty are stated instead."""
    ev = {
        "evidence_id": "evidence_464d8511c59a2bdc",
        "source_title": "Intel Corporation Form 10-K",
        "text": "We issued 215 million shares of our common stock to NVIDIA.",
        "retrieval_methods": ["vector"],
        "expanded_context": {
            "claims": [{
                "claim_id": "claim_d9d922712a319fc6",
                "predicate": "shares issued to NVIDIA",
                "subject": "common stock",
                "object": "215 million shares",
                "status": "pending_verification",
            }],
        },
    }
    line = _evidence_line(ev, 500)
    assert "issuer=Intel" in line
    assert "subject=generic" in line
    assert "object=215 million shares" in line
    assert "counterparty=NVIDIA" in line
    # The generic subject must never appear as the entity label.
    assert "entity=common stock" not in line


def test_denial_flagged_only_when_entity_has_evidence():
    report = "Amazon evidence was not retrieved for this query."
    assert validate_report_entity_denials(report, [_ev("E1", "Amazon Press", "amazon deal", 5.0)])
    # No evidence for NVIDIA -> no false positive.
    assert validate_report_entity_denials(
        "NVIDIA evidence was not retrieved.",
        [_ev("E1", "Amazon Press", "amazon deal", 5.0)],
    ) == []

from generation.numbered_citations import consolidate_generic_limitation_fillers


def test_consolidator_collapses_repeated_generic_fillers_to_one_note():
    report = (
        "## A\nFinding A [1].\n"
        "Evidence not retrieved.\n"
        "## B\nFinding B [2].\n"
        "Information not available in retrieved evidence.\n"
        "## C\nFinding C [3].\n"
    )
    out = consolidate_generic_limitation_fillers(report)
    assert out.count("_Note: Some requested information") == 1
    assert "evidence not retrieved" not in out.lower()
    assert "information not available" not in out.lower()
    # The actual findings are preserved.
    assert "Finding A [1]" in out and "Finding B [2]" in out and "Finding C [3]" in out


def test_consolidator_preserves_specific_limitations_and_removes_exact_dupes():
    report = (
        "## A\nNVIDIA R&D was not retrieved in FY2024.\n"
        "## B\nNVIDIA R&D was not retrieved in FY2024.\n"  # exact duplicate
        "## C\nAnthropic stake undisclosed.\n"
    )
    out = consolidate_generic_limitation_fillers(report)
    # The number-specific limitation is kept (not collapsed) but its duplicate removed.
    assert out.count("NVIDIA R&D was not retrieved in FY2024.") == 1
    assert "Anthropic stake undisclosed." in out


def test_consolidator_noop_when_no_generic_filler():
    report = "## A\nFinding A [1].\n## B\nFinding B [2].\n"
    assert consolidate_generic_limitation_fillers(report) == report


def test_synthesis_prompt_has_depth_guidance_and_no_brevity_mandate():
    """The synthesis prompt encourages depth per requirement while explicitly
    forbidding padding/invented detail (protects answer quality)."""
    from agents.prompt_budget import build_synthesis_prompt

    prompt = build_synthesis_prompt(
        "Compare Vera Rubin NVL72 and Blackwell Ultra.",
        {"completed_tasks": []},
        {"final_results": []},
        research_mode="hybrid",
        entities=["NVIDIA"],
        is_comparative=True,
        comparison_dimensions=["performance", "revenue"],
        requirements=[{"req_id": "R1", "description": "Compare performance", "category": "technology"}],
    )
    assert "DEPTH AND ANALYTICAL GUIDANCE" in prompt
    assert "core finding" in prompt.lower()
    assert "implications" in prompt.lower()
    # Anti-padding / anti-fabrication guards present.
    assert "do not pad" in prompt.lower()
    assert "invent detail" in prompt.lower()
    assert "never invent" in prompt.lower()
    # No "keep it brief"/"one sentence" mandate that would cap depth.
    assert "keep it brief" not in prompt.lower()
    assert "one sentence" not in prompt.lower()
