"""Focused tests for the citation-to-retrieval-channel diagnostic.

Verifies that citations in a final report are classified by the
retrieval_methods carried on their underlying evidence record, using the
existing graph/vector channel classification.  Observational only: no
retrieval, ranking, prompt, synthesis, or citation-validation behaviour is
changed or exercised beyond the diagnostic itself.
"""

from agents.research_orchestrator import trace_citation_channels


def _evidence(eid, methods, text="some evidence text"):
    return {
        "evidence_id": eid,
        "retrieval_methods": methods,
        "text": text,
    }


def _task(result):
    return {"task_id": "t1", "result": result}


def test_graph_only_citation_classified_as_graph():
    report = "NVIDIA partners with Infineon [evidence_graph1]."
    retrieval_res = {
        "completed_tasks": [
            _task(
                {
                    "evidences": [_evidence("evidence_graph1", ["entity"])],
                    "claims": {},
                }
            )
        ]
    }
    result = trace_citation_channels(report, retrieval_res, {})
    assert result["summary"]["graph_only_cited"] == ["evidence_graph1"]
    assert result["summary"]["vector_only_cited"] == []
    assert result["summary"]["overlapping_cited"] == []
    assert result["summary"]["unclassified"] == []
    assert result["citations"]["evidence_graph1"]["channels"] == ["graph"]
    assert result["citations"]["evidence_graph1"]["retrieval_methods"] == ["entity"]


def test_vector_only_citation_classified_as_vector():
    report = "NVIDIA data center revenue grew [evidence_vector1]."
    retrieval_res = {
        "completed_tasks": [
            _task(
                {
                    "evidences": [_evidence("evidence_vector1", ["vector"])],
                    "claims": {},
                }
            )
        ]
    }
    result = trace_citation_channels(report, retrieval_res, {})
    assert result["summary"]["vector_only_cited"] == ["evidence_vector1"]
    assert result["summary"]["graph_only_cited"] == []
    assert result["summary"]["overlapping_cited"] == []
    assert result["summary"]["unclassified"] == []
    assert result["citations"]["evidence_vector1"]["channels"] == ["vector"]


def test_overlapping_citation_classified_as_both_channels():
    report = "NVIDIA partners with Infineon [evidence_both]."
    retrieval_res = {
        "completed_tasks": [
            _task(
                {
                    "evidences": [_evidence("evidence_both", ["entity", "vector"])],
                    "claims": {},
                }
            )
        ]
    }
    result = trace_citation_channels(report, retrieval_res, {})
    # Overlapping citation appears in both graph_cited and vector_cited.
    assert "evidence_both" in result["summary"]["graph_cited"]
    assert "evidence_both" in result["summary"]["vector_cited"]
    assert result["summary"]["overlapping_cited"] == ["evidence_both"]
    assert result["summary"]["graph_only_cited"] == []
    assert result["summary"]["vector_only_cited"] == []
    assert result["summary"]["unclassified"] == []
    assert set(result["citations"]["evidence_both"]["channels"]) == {"graph", "vector"}


def test_unclassified_citation_when_evidence_missing():
    report = "Some claim [evidence_unknown]."
    result = trace_citation_channels(report, {"completed_tasks": []}, {})
    assert result["summary"]["unclassified"] == ["evidence_unknown"]
    assert result["citations"]["evidence_unknown"]["resolved"] is False
    assert result["citations"]["evidence_unknown"]["channels"] == []


def test_unclassified_citation_when_no_retrieval_methods():
    report = "Some claim [evidence_bare]."
    retrieval_res = {
        "completed_tasks": [
            _task(
                {
                    "evidences": [_evidence("evidence_bare", [])],
                    "claims": {},
                }
            )
        ]
    }
    result = trace_citation_channels(report, retrieval_res, {})
    assert result["summary"]["unclassified"] == ["evidence_bare"]


def test_claim_citation_traced_to_evidence_channel():
    report = "Some claim [claim_cl1]."
    retrieval_res = {
        "completed_tasks": [
            _task(
                {
                    "evidences": [_evidence("evidence_for_cl1", ["multi_hop"])],
                    "claims": {
                        "claim_cl1": {
                            "claim_id": "claim_cl1",
                            "evidence_id": "evidence_for_cl1",
                            "description": "NVIDIA partners with Infineon",
                        }
                    },
                }
            )
        ]
    }
    result = trace_citation_channels(report, retrieval_res, {})
    assert result["summary"]["graph_only_cited"] == ["claim_cl1"]
    assert result["citations"]["claim_cl1"]["channels"] == ["graph"]
    assert result["citations"]["claim_cl1"]["retrieval_methods"] == ["multi_hop"]


def test_claim_sentence_mapped_for_single_citation():
    report = "NVIDIA partners with Infineon [evidence_graph1] and more text."
    retrieval_res = {
        "completed_tasks": [
            _task(
                {
                    "evidences": [_evidence("evidence_graph1", ["keyword"])],
                    "claims": {},
                }
            )
        ]
    }
    result = trace_citation_channels(report, retrieval_res, {})
    sentence = result["citations"]["evidence_graph1"]["claim_sentence"]
    assert sentence is not None
    assert "NVIDIA partners with Infineon" in sentence
    assert "[evidence_graph1]" not in sentence


def test_multiple_citations_each_classified_independently():
    report = "Graph fact [evidence_g]. Vector fact [evidence_v]. Both fact [evidence_b]."
    retrieval_res = {
        "completed_tasks": [
            _task(
                {
                    "evidences": [
                        _evidence("evidence_g", ["entity"]),
                        _evidence("evidence_v", ["vector"]),
                        _evidence("evidence_b", ["keyword", "vector"]),
                    ],
                    "claims": {},
                }
            )
        ]
    }
    result = trace_citation_channels(report, retrieval_res, {})
    assert result["summary"]["graph_only_cited"] == ["evidence_g"]
    assert result["summary"]["vector_only_cited"] == ["evidence_v"]
    assert result["summary"]["overlapping_cited"] == ["evidence_b"]
    assert result["summary"]["unclassified"] == []
    assert result["summary"]["total_citations"] == 3
