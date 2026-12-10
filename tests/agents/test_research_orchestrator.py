from agents.research_orchestrator import run_research_workflow


def test_research_workflow_with_gaps(monkeypatch):
    from agents import research_orchestrator as ro

    calls = []

    def mock_planner(client, query):
        calls.append("planner")
        return {"research_tasks": [{"task_id": "T1"}]}

    def mock_executor(driver, client, plan):
        calls.append("executor")
        return {"completed_tasks": []}

    def mock_gap_analyzer(client, query, results):
        calls.append("gap_analyzer")
        return {"gaps": [{"gap_id": "G1"}]}

    def mock_followup(driver, client, gaps):
        calls.append("followup")
        return {
            "final_results": [
                {
                    "gap_id": "G1",
                    "task_id": "T1",
                    "result": {"results": []},
                    "error": "Tavily API unavailable"
                }
            ]
        }
    captured = {}
    def mock_synthesizer(client, query, initial, followup):
        calls.append("synthesizer")
        captured["followup"] = followup
        return "Final research report"
        
    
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
    assert result["final_report"] == "Final research report"
    assert result["followup_results"]["final_results"]
    assert captured["followup"]["final_results"][0]["error"] == "Tavily API unavailable"

def test_research_workflow_without_gaps(monkeypatch):
    from agents import research_orchestrator as ro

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
        lambda client, query, results: {"gaps": []}
    )

    def mock_followup(*args):
        calls.append("followup")
        return {"final_results": []}

    monkeypatch.setattr(ro, "conduct_followup_research", mock_followup)
    monkeypatch.setattr(
        ro, "synthesize_research",
        lambda client, query, initial, followup: "Final report"
    )

    result = run_research_workflow(None, None, "Test query")

    assert calls == []
    assert result["followup_results"] == {"final_results": []}
    assert result["final_report"] == "Final report"
