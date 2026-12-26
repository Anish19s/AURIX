
from agents.research_orchestrator import run_research_workflow


def test_research_workflow_with_gaps(monkeypatch):
    from agents import research_orchestrator as ro
    monkeypatch.setattr(
        ro,
        "verify_citation_support",
        lambda *args: {
            "results": [],
            "supported": [],
            "unsupported": [],
            "uncertain": [],
        },
    )
    calls = []

    def mock_planner(client, query):
        calls.append("planner")
        return {"research_tasks": [{"task_id": "T1"}]}

    def mock_executor(driver, client, plan):
        calls.append("executor")
        return {
            "completed_tasks": [
                {
                    "result": {
                        "evidences": [
                            {"evidence_id": "evidence_001"}
                        ],
                        "claims": {
                            "claim_001": {"description": "Test claim"}
                        }
                    }
                }
            ]
        }

    def mock_gap_analyzer(client, query, results, **kwargs):
        calls.append("gap_analyzer")
        return {"gaps": [{"gap_id": "G1"}]}

    def mock_followup(driver, client, gaps):
        calls.append("followup")
        return {
            "final_results": [
                {
                    "gap_id": "G1",
                    "task_id": "T1",
                    "result": {
                        "results": [
                            {"url": "https://example.com/source"}
                        ]
                    },
                    "error": None
                }
            ]
        }

    captured = {}

    def mock_synthesizer(
    client, query, initial, followup, research_mode="hybrid", **kwargs
    ):
        calls.append("synthesizer")
        captured["followup"] = followup
        return (
            "NVIDIA produces GPUs [evidence_001]. "
            "Claim [claim_001]. "
            "Source: https://example.com/source"
        )

    monkeypatch.setattr(ro, "research_planner", mock_planner)
    monkeypatch.setattr(ro, "execute_research_plan", mock_executor)
    monkeypatch.setattr(ro, "analyze_research_gaps", mock_gap_analyzer)
    monkeypatch.setattr(ro, "conduct_followup_research", mock_followup)
    monkeypatch.setattr(ro, "synthesize_research", mock_synthesizer)

    result = run_research_workflow(None, None, "Analyse NVIDIA")

    assert calls == [
        "planner", "executor", "gap_analyzer",
        "followup", "synthesizer"
    ]
    assert result["final_report"].startswith("NVIDIA produces GPUs")
    assert result["citation_validation"]["valid"] is True
    assert result["followup_results"]["final_results"]
    assert captured["followup"]["final_results"][0]["error"] is None


def test_research_workflow_without_gaps(monkeypatch):
    from agents import research_orchestrator as ro
    monkeypatch.setattr(
        ro,
        "verify_citation_support",
        lambda *args: {
            "results": [],
            "supported": [],
            "unsupported": [],
            "uncertain": [],
        },
    )
    calls = []

    monkeypatch.setattr(
        ro, "research_planner",
        lambda client, query: {"research_tasks": []}
    )
    monkeypatch.setattr(
        ro, "execute_research_plan",
        lambda driver, client, plan: {"completed_tasks": []}
    )
    monkeypatch.setattr(
        ro, "analyze_research_gaps",
        lambda client, query, results, **kwargs: {"gaps": []}
    )

    def mock_followup(*args):
        calls.append("followup")
        return {"final_results": []}

    monkeypatch.setattr(ro, "conduct_followup_research", mock_followup)
    monkeypatch.setattr(
        ro, "synthesize_research",
        lambda client, query, initial, followup, research_mode="hybrid", **kwargs: "Final report"
    )

    result = run_research_workflow(None, None, "Test query")

    assert calls == []
    assert result["followup_results"] == {"final_results": []}
    assert result["final_report"] == "Final report"
    assert result["citation_validation"]["valid"] is False
    assert len(result["citation_validation"]["uncited_sentences"]) > 0



def test_research_workflow_detects_fabricated_citations(monkeypatch):
    from agents import research_orchestrator as ro
    monkeypatch.setattr(
        ro,
        "verify_citation_support",
        lambda *args: {
            "results": [],
            "supported": [],
            "unsupported": [],
            "uncertain": [],
        },
    )
    monkeypatch.setattr(
        ro, "research_planner",
        lambda client, query: {"research_tasks": [{"task_id": "T1"}]}
    )
    monkeypatch.setattr(
        ro, "execute_research_plan",
        lambda driver, client, plan: {
            "completed_tasks": [
                {
                    "result": {
                        "evidences": [
                            {"evidence_id": "evidence_001"}
                        ],
                        "claims": {
                            "claim_001": {"description": "Test claim"}
                        }
                    }
                }
            ]
        }
    )
    monkeypatch.setattr(
        ro, "analyze_research_gaps",
        lambda client, query, results, **kwargs: {"gaps": []}
    )
    monkeypatch.setattr(
        ro, "synthesize_research",
        lambda client, query, initial, followup, research_mode="hybrid", **kwargs: (
            "NVIDIA claim [evidence_999] [claim_999]. "
            "Revenue increased by 30%."
    )
)

    result = run_research_workflow(None, None, "Analyse NVIDIA")

    assert result["final_report"] == (
        "NVIDIA claim [evidence_999] [claim_999]. "
        "Revenue increased by 30%."
    )
    assert result["citation_validation"]["valid"] is False
    assert "evidence_999" in result["citation_validation"]["invalid_evidence_ids"]
    assert "claim_999" in result["citation_validation"]["invalid_claim_ids"]
    assert result["citation_validation"]["citation_coverage_valid"] is False
    assert len(result["citation_validation"]["uncited_sentences"]) > 0

def test_research_workflow_web_only(monkeypatch):
    from agents import research_orchestrator as ro
    monkeypatch.setattr(
        ro,
        "verify_citation_support",
        lambda *args: {
            "results": [],
            "supported": [],
            "unsupported": [],
            "uncertain": [],
        },
    )
    calls = {}
    web_results = {
        "completed_tasks": [{
            "task_id": "T1",
            "question": "NVIDIA AI products",
            "result": {
                "results": [{
                    "url": "https://example.com/nvidia",
                    "title": "NVIDIA AI",
                    "content": "NVIDIA develops AI infrastructure."
                }]
            },
            "error": None
        }]
    }

    monkeypatch.setattr(
        ro, "research_planner",
        lambda client, query: {"research_tasks": [{"task_id": "T1"}]}
    )

    def mock_web_executor(plan):
        calls["web_executor"] = True
        return web_results

    def mock_gap_analyzer(client, query, results, **kwargs):
        return {"gaps": []}

    def mock_synthesizer(
        client, query, initial, followup, research_mode="hybrid", **kwargs
    ):
        calls["research_mode"] = research_mode
        calls["initial_results"] = initial
        return "NVIDIA develops AI infrastructure https://example.com/nvidia"

    monkeypatch.setattr(ro, "execute_web_research_plan", mock_web_executor)
    monkeypatch.setattr(ro, "analyze_research_gaps", mock_gap_analyzer)
    monkeypatch.setattr(ro, "synthesize_research", mock_synthesizer)
    monkeypatch.setattr(
    ro,
    "verify_citation_support",
    lambda *args: {
        "results": [],
        "supported": [],
        "unsupported": [],
        "uncertain": [],
    },
)
    result = run_research_workflow(
        None, None, "Analyse NVIDIA", research_mode="web_only"
    )

    assert calls["web_executor"] is True
    assert calls["research_mode"] == "web_only"
    assert calls["initial_results"] == web_results
    assert result["research_mode"] == "web_only"
    assert result["citation_validation"]["valid"] is True


def test_citation_traces_map_inline_citations_to_sources(monkeypatch):
    from agents import research_orchestrator as ro

    monkeypatch.setattr(
        ro,
        "verify_citation_support",
        lambda *args: {
            "results": [],
            "supported": [],
            "unsupported": [],
            "uncertain": [],
        },
    )

    monkeypatch.setattr(
        ro, "research_planner",
        lambda client, query: {"research_tasks": [{"task_id": "T1"}]},
    )
    monkeypatch.setattr(
        ro, "execute_research_plan",
        lambda driver, client, plan: {
            "completed_tasks": [
                {
                    "task_id": "T1",
                    "result": {
                        "evidences": [
                            {
                                "evidence_id": "evidence_001",
                                "text": "NVIDIA produces GPUs.",
                                "expanded_context": {
                                    "sources": [
                                        {
                                            "source_title": "NVIDIA Report",
                                            "source_url": "https://nvidia.com/report",
                                        }
                                    ]
                                },
                            }
                        ],
                        "claims": {},
                    },
                }
            ]
        },
    )
    monkeypatch.setattr(
        ro, "analyze_research_gaps",
        lambda client, query, results, **kwargs: {"gaps": []},
    )
    monkeypatch.setattr(
        ro, "synthesize_research",
        lambda client, query, initial, followup, research_mode="hybrid", **kwargs: (
            "NVIDIA produces GPUs [evidence_001]."
        ),
    )

    result = run_research_workflow(None, None, "Analyse NVIDIA")

    traced = result["citation_validation"]["uncited_source_map"]
    assert "evidence_001" in traced
    assert traced["evidence_001"]["resolved"] is True
    assert traced["evidence_001"]["source_title"] == "NVIDIA Report"
    assert traced["evidence_001"]["source_url"] == "https://nvidia.com/report"


def test_citation_traces_mark_unresolved_citations(monkeypatch):
    from agents import research_orchestrator as ro

    monkeypatch.setattr(
        ro,
        "verify_citation_support",
        lambda *args: {
            "results": [],
            "supported": [],
            "unsupported": [],
            "uncertain": [],
        },
    )

    monkeypatch.setattr(
        ro, "research_planner",
        lambda client, query: {"research_tasks": [{"task_id": "T1"}]},
    )
    monkeypatch.setattr(
        ro, "execute_research_plan",
        lambda driver, client, plan: {
            "completed_tasks": [
                {
                    "task_id": "T1",
                    "result": {
                        "evidences": [
                            {
                                "evidence_id": "evidence_001",
                                "text": "NVIDIA produces GPUs.",
                                "expanded_context": {"sources": []},
                            }
                        ],
                        "claims": {},
                    },
                }
            ]
        },
    )
    monkeypatch.setattr(
        ro, "analyze_research_gaps",
        lambda client, query, results, **kwargs: {"gaps": []},
    )
    monkeypatch.setattr(
        ro, "synthesize_research",
        lambda client, query, initial, followup, research_mode="hybrid", **kwargs: (
            "NVIDIA claim [evidence_999]."
        ),
    )

    result = run_research_workflow(None, None, "Analyse NVIDIA")

    traced = result["citation_validation"]["uncited_source_map"]
    assert "evidence_999" in traced
    assert traced["evidence_999"]["resolved"] is False
    assert traced["evidence_999"]["source_url"] is None


def test_citation_traces_resolve_claim_citations_to_sources(monkeypatch):
    from agents import research_orchestrator as ro

    monkeypatch.setattr(
        ro,
        "verify_citation_support",
        lambda *args: {
            "results": [],
            "supported": [],
            "unsupported": [],
            "uncertain": [],
        },
    )

    monkeypatch.setattr(
        ro, "research_planner",
        lambda client, query: {"research_tasks": [{"task_id": "T1"}]},
    )
    monkeypatch.setattr(
        ro, "execute_research_plan",
        lambda driver, client, plan: {
            "completed_tasks": [
                {
                    "task_id": "T1",
                    "result": {
                        "evidences": [
                            {
                                "evidence_id": "evidence_001",
                                "text": "NVIDIA produces GPUs.",
                                "expanded_context": {"sources": []},
                            }
                        ],
                        "claims": {
                            "claim_001": {
                                "claim_id": "claim_001",
                                "description": "NVIDIA partners with TSMC.",
                                "source_title": "TSMC Announcement",
                                "source_url": "https://tsmc.com/news",
                            }
                        },
                    },
                }
            ]
        },
    )
    monkeypatch.setattr(
        ro, "analyze_research_gaps",
        lambda client, query, results, **kwargs: {"gaps": []},
    )
    monkeypatch.setattr(
        ro, "synthesize_research",
        lambda client, query, initial, followup, research_mode="hybrid", **kwargs: (
            "NVIDIA partners with TSMC [claim_001]."
        ),
    )

    result = run_research_workflow(None, None, "Analyse NVIDIA")

    traced = result["citation_validation"]["uncited_source_map"]
    assert "claim_001" in traced
    assert traced["claim_001"]["resolved"] is True
    assert traced["claim_001"]["source_title"] == "TSMC Announcement"
    assert traced["claim_001"]["source_url"] == "https://tsmc.com/news"


# ---------------------------------------------------------------------------
# Stage 3 Fix 4: Answer evaluation integration (diagnostic-only)
# ---------------------------------------------------------------------------

def test_answer_evaluation_integrated_diagnostic_only(monkeypatch):
    """Answer evaluator is called after synthesis; scores stored in
    answer_evaluation; report content unchanged."""
    from agents import research_orchestrator as ro

    # Mock verify_citation_support to avoid semantic validation calls
    monkeypatch.setattr(
        ro,
        "verify_citation_support",
        lambda *args: {
            "results": [],
            "supported": [],
            "unsupported": [],
            "uncertain": [],
        },
    )

    calls = []

    def mock_planner(client, query):
        calls.append("planner")
        return {
            "research_tasks": [
                {
                    "task_id": "T1",
                    "question": "NVIDIA Blackwell",
                    "req_ids": ["R1"],
                    "entities": ["NVIDIA"],
                }
            ],
            "requirements": [
                {"req_id": "R1", "description": "Blackwell hardware details", "category": "technical"},
            ],
        }

    def mock_executor(driver, client, plan):
        calls.append("executor")
        return {
            "completed_tasks": [
                {
                    "task_id": "T1",
                    "question": "NVIDIA Blackwell",
                    "req_ids": ["R1"],
                    "result": {
                        "evidences": [
                            {
                                "evidence_id": "evidence_001",
                                "text": "NVIDIA Blackwell is a GPU architecture.",
                                "expanded_context": {
                                    "sources": [
                                        {
                                            "source_title": "NVIDIA Blog",
                                            "source_url": "https://nvidia.com/blog",
                                        }
                                    ]
                                },
                            }
                        ],
                        "claims": {},
                    },
                }
            ]
        }

    def mock_gap_analyzer(client, query, results, **kwargs):
        calls.append("gap_analyzer")
        return {"gaps": []}

    def mock_followup(driver, client, gaps):
        calls.append("followup")
        return {"final_results": []}

    eval_calls = []
    eval_result = {
        "relevance": 4,
        "groundedness": 4,
        "coverage": 3,
        "depth": 3,
        "completeness": 4,
        "weaknesses": ["Limited depth on financial metrics"],
        "explanation": "Good coverage of Blackwell.",
    }

    def mock_evaluator(client, query, context, answer):
        eval_calls.append((query, context, answer))
        return dict(eval_result)

    def mock_synthesizer(
        client, query, initial, followup, research_mode="hybrid", **kwargs
    ):
        calls.append("synthesizer")
        return "NVIDIA Blackwell is a GPU architecture [evidence_001]."

    monkeypatch.setattr(ro, "research_planner", mock_planner)
    monkeypatch.setattr(ro, "execute_research_plan", mock_executor)
    monkeypatch.setattr(ro, "analyze_research_gaps", mock_gap_analyzer)
    monkeypatch.setattr(ro, "conduct_followup_research", mock_followup)
    monkeypatch.setattr(ro, "synthesize_research", mock_synthesizer)
    monkeypatch.setattr(ro, "evaluate_answer", mock_evaluator)

    result = run_research_workflow(None, None, "Analyse NVIDIA Blackwell")

    # Evaluator was called exactly once
    assert len(eval_calls) == 1
    eval_query, eval_context, eval_answer = eval_calls[0]
    assert eval_query == "Analyse NVIDIA Blackwell"
    # Evaluation receives the report (possibly with coverage limitations
    # appended by the coverage validator, not by the evaluator itself)
    assert eval_answer.startswith("NVIDIA Blackwell is a GPU architecture [evidence_001].")
    assert "evidences" in eval_context
    assert "requirements" in eval_context
    assert eval_context["requirements"][0]["req_id"] == "R1"

    # Answer evaluation stored in output
    assert "answer_evaluation" in result
    assert result["answer_evaluation"]["relevance"] == 4
    assert result["answer_evaluation"]["groundedness"] == 4
    assert result["answer_evaluation"]["coverage"] == 3
    assert result["answer_evaluation"]["depth"] == 3
    assert result["answer_evaluation"]["completeness"] == 4
    assert result["answer_evaluation"]["weaknesses"] == ["Limited depth on financial metrics"]
    assert result["answer_evaluation"]["explanation"] == "Good coverage of Blackwell."

    # Report content from synthesizer unchanged by evaluation
    assert result["final_report"].startswith("NVIDIA Blackwell is a GPU architecture [evidence_001].")


def test_answer_evaluation_failure_does_not_break_delivery(monkeypatch):
    """Evaluator raising an exception must not prevent report delivery."""
    from agents import research_orchestrator as ro

    monkeypatch.setattr(
        ro,
        "verify_citation_support",
        lambda *args: {
            "results": [],
            "supported": [],
            "unsupported": [],
            "uncertain": [],
        },
    )

    def mock_planner(client, query):
        return {
            "research_tasks": [
                {"task_id": "T1", "question": "NVIDIA Blackwell", "req_ids": ["R1"], "entities": ["NVIDIA"]}
            ],
            "requirements": [{"req_id": "R1", "description": "Blackwell hardware", "category": "technical"}],
        }

    def mock_executor(driver, client, plan):
        return {
            "completed_tasks": [
                {
                    "task_id": "T1",
                    "req_ids": ["R1"],
                    "result": {
                        "evidences": [
                            {
                                "evidence_id": "evidence_001",
                                "text": "NVIDIA Blackwell is a GPU architecture.",
                                "expanded_context": {
                                    "sources": [
                                        {
                                            "source_title": "NVIDIA Blog",
                                            "source_url": "https://nvidia.com/blog",
                                        }
                                    ]
                                },
                            }
                        ],
                        "claims": {},
                    },
                }
            ]
        }

    def mock_gap_analyzer(client, query, results, **kwargs):
        return {"gaps": []}

    def mock_followup(driver, client, gaps):
        return {"final_results": []}

    def mock_synthesizer(
        client, query, initial, followup, research_mode="hybrid", **kwargs
    ):
        return "NVIDIA Blackwell is a GPU architecture [evidence_001]."

    def failing_evaluator(client, query, context, answer):
        raise RuntimeError("Evaluator boom")

    monkeypatch.setattr(ro, "research_planner", mock_planner)
    monkeypatch.setattr(ro, "execute_research_plan", mock_executor)
    monkeypatch.setattr(ro, "analyze_research_gaps", mock_gap_analyzer)
    monkeypatch.setattr(ro, "conduct_followup_research", mock_followup)
    monkeypatch.setattr(ro, "synthesize_research", mock_synthesizer)
    monkeypatch.setattr(ro, "evaluate_answer", failing_evaluator)

    result = run_research_workflow(None, None, "Analyse NVIDIA Blackwell")

    # Report still delivered despite evaluator failure
    assert result["final_report"].startswith("NVIDIA Blackwell is a GPU architecture [evidence_001].")

    # Evaluation recorded as unavailable but report intact
    assert "answer_evaluation" in result
    assert result["answer_evaluation"]["status"] == "unavailable"
    assert "Evaluator boom" in result["answer_evaluation"]["error"]
    assert result["answer_evaluation"]["scores"] == {}
    assert result["answer_evaluation"]["weaknesses"] == []


def test_answer_evaluation_invalid_result_handled(monkeypatch):
    """Evaluator returning a non-dict is handled gracefully."""
    from agents import research_orchestrator as ro

    monkeypatch.setattr(
        ro,
        "verify_citation_support",
        lambda *args: {
            "results": [],
            "supported": [],
            "unsupported": [],
            "uncertain": [],
        },
    )

    def mock_planner(client, query):
        return {
            "research_tasks": [
                {"task_id": "T1", "question": "NVIDIA Blackwell", "req_ids": ["R1"], "entities": ["NVIDIA"]}
            ],
            "requirements": [{"req_id": "R1", "description": "Blackwell hardware", "category": "technical"}],
        }

    def mock_executor(driver, client, plan):
        return {
            "completed_tasks": [
                {
                    "task_id": "T1",
                    "req_ids": ["R1"],
                    "result": {
                        "evidences": [
                            {
                                "evidence_id": "evidence_001",
                                "text": "NVIDIA Blackwell is a GPU architecture.",
                                "expanded_context": {
                                    "sources": [
                                        {
                                            "source_title": "NVIDIA Blog",
                                            "source_url": "https://nvidia.com/blog",
                                        }
                                    ]
                                },
                            }
                        ],
                        "claims": {},
                    },
                }
            ]
        }

    def mock_gap_analyzer(client, query, results, **kwargs):
        return {"gaps": []}

    def mock_followup(driver, client, gaps):
        return {"final_results": []}

    def mock_synthesizer(
        client, query, initial, followup, research_mode="hybrid", **kwargs
    ):
        return "NVIDIA Blackwell is a GPU architecture [evidence_001]."

    def invalid_evaluator(client, query, context, answer):
        return "not a dict"

    monkeypatch.setattr(ro, "research_planner", mock_planner)
    monkeypatch.setattr(ro, "execute_research_plan", mock_executor)
    monkeypatch.setattr(ro, "analyze_research_gaps", mock_gap_analyzer)
    monkeypatch.setattr(ro, "conduct_followup_research", mock_followup)
    monkeypatch.setattr(ro, "synthesize_research", mock_synthesizer)
    monkeypatch.setattr(ro, "evaluate_answer", invalid_evaluator)

    result = run_research_workflow(None, None, "Analyse NVIDIA Blackwell")

    # Report still delivered
    assert result["final_report"].startswith("NVIDIA Blackwell is a GPU architecture [evidence_001].")

    # Invalid result handled gracefully
    assert "answer_evaluation" in result
    assert result["answer_evaluation"]["status"] == "invalid"
    assert result["answer_evaluation"]["scores"] == {}
    assert result["answer_evaluation"]["weaknesses"] == []
