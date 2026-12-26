"""Deterministic tests for requirement sufficiency metadata and retrieval fallback.

No LLM calls: exercises pure logic in
``backend.core.research_adapter._link_requirements_to_evidence`` and the
per-task isolation in ``agents.research_executor``.
"""
import pytest

from backend.core.research_adapter import _link_requirements_to_evidence
from agents.research_executor import execute_research_plan


def _ev(eid, title="Src", url="https://src.com", text="content"):
    return {
        "evidence_id": eid,
        "text": text,
        "source_title": title,
        "source_url": url,
        "citation_index": 1,
    }


def _req(rid, description="d"):
    return {"req_id": rid, "description": description, "category": "financial"}


def test_requirement_with_evidence_and_no_gaps_is_adequately_covered():
    reqs = [_req("R1")]
    req_to_evidence = {"R1": {"e1"}}
    evidences = [_ev("e1")]
    linked = _link_requirements_to_evidence(reqs, req_to_evidence, None, None, evidences)
    assert linked[0]["coverage_status"] == "adequately_covered"
    assert linked[0]["evidence_ids"] == ["e1"]
    assert linked[0]["sufficiency"]["evidence_count"] == 1
    assert linked[0]["sufficiency"]["has_sufficient_metadata"] is True


def test_requirement_with_gaps_is_partially_covered():
    reqs = [_req("R1")]
    req_to_evidence = {"R1": {"e1"}}
    gap_analysis = {"gaps": [{"gap_id": "G1", "req_id": "R1", "task_id": "T1"}]}
    linked = _link_requirements_to_evidence(
        reqs, req_to_evidence, gap_analysis, {"final_results": []}, [_ev("e1")]
    )
    assert linked[0]["coverage_status"] == "partially_covered"
    assert linked[0]["gap_ids"] == ["G1"]


def test_requirement_gap_but_no_evidence_is_insufficiently_supported():
    reqs = [_req("R1")]
    req_to_evidence = {}  # no evidence linked
    gap_analysis = {"gaps": [{"gap_id": "G1", "req_id": "R1", "task_id": "T1"}]}
    linked = _link_requirements_to_evidence(
        reqs, req_to_evidence, gap_analysis, {"final_results": []}, []
    )
    assert linked[0]["coverage_status"] == "insufficiently_supported"
    assert linked[0]["sufficiency"]["evidence_count"] == 0


def test_requirement_no_evidence_no_gaps_is_not_researched():
    reqs = [_req("R1")]
    linked = _link_requirements_to_evidence(reqs, {}, None, None, [])
    assert linked[0]["coverage_status"] == "not_researched"
    assert linked[0]["sufficiency"]["evidence_count"] == 0


def test_sufficiency_flags_duplicate_missing_source_invalid_url_empty_content():
    reqs = [_req("R1")]
    req_to_evidence = {"R1": {"e1", "e2", "e3", "e4"}}
    evidences = [
        _ev("e1", url="https://good.com", text="ok"),          # good
        _ev("e2", url="https://good.com", text="ok"),          # same URL (distinct source still 1)
        _ev("e3", url="ftp://bad.com", text="ok"),             # invalid URL
        _ev("e4", url="https://good.com", text="   "),         # empty content
    ]
    linked = _link_requirements_to_evidence(reqs, req_to_evidence, None, None, evidences)
    suff = linked[0]["sufficiency"]
    assert suff["evidence_count"] == 4
    assert suff["distinct_source_count"] == 1  # only https://good.com counts
    assert suff["missing_or_invalid_url_count"] == 1  # e3
    assert suff["empty_content_count"] == 1  # e4
    assert suff["has_sufficient_metadata"] is False


def test_sufficiency_missing_source_attribution():
    reqs = [_req("R1")]
    req_to_evidence = {"R1": {"e1"}}
    evidences = [_ev("e1", title=None, url="https://good.com", text="ok")]
    linked = _link_requirements_to_evidence(reqs, req_to_evidence, None, None, evidences)
    assert linked[0]["sufficiency"]["missing_source_attribution_count"] == 1
    assert linked[0]["sufficiency"]["has_sufficient_metadata"] is False


def test_duplicate_evidence_ids_counted():
    reqs = [_req("R1")]
    req_to_evidence = {"R1": {"e1"}}
    evidences = [_ev("e1"), _ev("e1")]  # duplicate id
    linked = _link_requirements_to_evidence(reqs, req_to_evidence, None, None, evidences)
    assert linked[0]["sufficiency"]["duplicate_evidence_count"] == 1


def test_requirement_without_req_id_not_linked():
    reqs = [{"description": "no id", "category": "other"}]
    linked = _link_requirements_to_evidence(reqs, {"X": {"e1"}}, None, None, [_ev("e1")])
    assert linked[0]["coverage_status"] == "not_researched"
    assert linked[0]["evidence_ids"] == []


# ---------------------------------------------------------------------------
# Retrieval fallback: per-task isolation preserves successful results.
# ---------------------------------------------------------------------------

def test_execute_research_plan_isolates_failures_and_preserves_results(monkeypatch):
    calls = {"n": 0}

    def fake_search(driver, client, question, **kwargs):
        calls["n"] += 1
        if question == "boom":
            raise RuntimeError("Neo4j unavailable")
        return {
            "evidences": [{"evidence_id": f"E{calls['n']}", "text": "ok",
                           "expanded_context": {"sources": [], "claims": []},
                           "retrieval_methods": ["vector"]}],
            "claims": {},
        }

    plan = {"research_tasks": [
        {"task_id": "T1", "question": "ok1", "entities": ["NVIDIA"]},
        {"task_id": "T2", "question": "boom", "entities": ["AMD"]},
        {"task_id": "T3", "question": "ok3", "entities": ["Intel"]},
    ]}

    monkeypatch.setattr("agents.research_executor.search_entity_knowledge", fake_search)
    result = execute_research_plan("driver", "client", plan)

    by_id = {t["task_id"]: t for t in result["completed_tasks"]}
    assert set(by_id) == {"T1", "T2", "T3"}
    assert by_id["T2"]["error"] == "Neo4j unavailable"
    assert by_id["T2"]["result"]["evidences"] == []
    assert len(by_id["T1"]["result"]["evidences"]) == 1
    assert len(by_id["T3"]["result"]["evidences"]) == 1


def test_execute_research_plan_all_success_has_no_errors(monkeypatch):
    def fake_search(driver, client, question, **kwargs):
        return {
            "evidences": [{"evidence_id": "E1", "text": "ok",
                           "expanded_context": {"sources": [], "claims": []},
                           "retrieval_methods": ["vector"]}],
            "claims": {},
        }

    plan = {"research_tasks": [
        {"task_id": "T1", "question": "q1", "entities": ["NVIDIA"]},
        {"task_id": "T2", "question": "q2", "entities": ["AMD"]},
    ]}
    monkeypatch.setattr("agents.research_executor.search_entity_knowledge", fake_search)
    result = execute_research_plan("driver", "client", plan)
    assert all(t["error"] is None for t in result["completed_tasks"])
    assert all(len(t["result"]["evidences"]) == 1 for t in result["completed_tasks"])


# ---------------------------------------------------------------------------
# Fix 2: Deterministic web rescue regression tests
# ---------------------------------------------------------------------------


def _make_gap(gap_id, req_id, question, missing_area="missing"):
    return {
        "gap_id": gap_id,
        "req_id": req_id,
        "task_id": f"T{gap_id[1:]}" if gap_id.startswith("G") else "T1",
        "research_question": question,
        "missing_area": missing_area,
        "priority": 1,
    }


def test_rescue_triggers_for_insufficient_gaps(monkeypatch):
    """Gaps with no follow-up evidence trigger a web rescue search."""
    from agents.research_orchestrator import _rescue_insufficient_gaps

    search_calls = []

    def fake_search(query, max_results=5):
        search_calls.append(query)
        return {"results": [{"url": "https://example.com/rescue", "title": "Rescue",
                             "content": "rescue content", "score": 0.9}], "error": None}

    monkeypatch.setattr("agents.web_search.search_web", fake_search)

    gap_analysis = {"gaps": [_make_gap("G1", "R1", "What is NVIDIA's revenue?")]}
    followup_results = {"final_results": [
        {
            "gap_id": "G1",
            "verification": {"verified": False, "status": "insufficiently_supported"},
            "result": {"evidences": []},
        }
    ]}

    rescue = _rescue_insufficient_gaps(gap_analysis, followup_results)

    assert len(rescue) == 1
    assert search_calls == ["What is NVIDIA's revenue?"]
    assert rescue[0]["verification"]["status"] == "adequately_covered"
    assert len(rescue[0]["evidences"]) == 1


def test_rescue_skips_for_adequate_gaps(monkeypatch):
    """Gaps with adequate follow-up evidence do NOT trigger a web rescue."""
    from agents.research_orchestrator import _rescue_insufficient_gaps

    search_calls = []

    def fake_search(query, max_results=5):
        search_calls.append(query)
        return {"results": [], "error": None}

    monkeypatch.setattr("agents.web_search.search_web", fake_search)

    gap_analysis = {"gaps": [_make_gap("G1", "R1", "What is NVIDIA's revenue?")]}
    followup_results = {"final_results": [
        {
            "gap_id": "G1",
            "verification": {"verified": True, "status": "adequately_covered"},
            "result": {"evidences": [{"evidence_id": "E1", "text": "ok"}]},
        }
    ]}

    rescue = _rescue_insufficient_gaps(gap_analysis, followup_results)

    assert rescue == []
    assert search_calls == []


def test_rescue_skips_when_no_gaps(monkeypatch):
    """No gaps means no web rescue."""
    from agents.research_orchestrator import _rescue_insufficient_gaps

    search_calls = []

    def fake_search(query, max_results=5):
        search_calls.append(query)
        return {"results": [], "error": None}

    monkeypatch.setattr("agents.web_search.search_web", fake_search)

    gap_analysis = {"gaps": []}
    followup_results = {"final_results": []}

    rescue = _rescue_insufficient_gaps(gap_analysis, followup_results)

    assert rescue == []
    assert search_calls == []


def test_rescue_dedupes_questions(monkeypatch):
    """Duplicate gap questions are not searched twice."""
    from agents.research_orchestrator import _rescue_insufficient_gaps

    search_calls = []

    def fake_search(query, max_results=5):
        search_calls.append(query)
        return {"results": [{"url": "https://example.com/x", "title": "X",
                             "content": "content", "score": 0.8}], "error": None}

    monkeypatch.setattr("agents.web_search.search_web", fake_search)

    gap_analysis = {"gaps": [
        _make_gap("G1", "R1", "What is NVIDIA's revenue?"),
        _make_gap("G2", "R2", "What is NVIDIA's revenue?"),  # duplicate question
    ]}
    followup_results = {"final_results": [
        {
            "gap_id": "G1",
            "verification": {"verified": False, "status": "insufficiently_supported"},
            "result": {"evidences": []},
        },
        {
            "gap_id": "G2",
            "verification": {"verified": False, "status": "insufficiently_supported"},
            "result": {"evidences": []},
        },
    ]}

    rescue = _rescue_insufficient_gaps(gap_analysis, followup_results)

    assert len(rescue) == 1
    assert search_calls == ["What is NVIDIA's revenue?"]
