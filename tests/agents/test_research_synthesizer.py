from agents.research_synthesizer import synthesize_research


def test_synthesize_research(monkeypatch):
    captured = {}

    class MockResponse:
        text = "NVIDIA's AI business report [evidence_001]"

    class MockModels:
        def generate_content(self, model, contents,config=None):
            captured["model"] = model
            captured["prompt"] = contents
            return MockResponse()

    class MockClient:
        models = MockModels()

    initial_results = {
        "completed_tasks": [
            {
                "task_id": "T1",
                "result": {
                    "evidences": [
                        {"evidence_id": "evidence_001", "text": "NVIDIA produces GPUs."}
                    ]
                }
            }
        ]
    }

    followup_results = {
    "final_results": [
        {
            "gap_id": "G1",
            "task_id": "T1",
            "research_question": "What are NVIDIA's partnerships?",
            "result": {
                "results": [
                        {
                            "title": "NVIDIA Partnerships",
                            "url": "https://example.com/nvidia",
                            "content": "NVIDIA has AI partnerships.",
                            "score": 0.95
                        }
                    ]
                }
            }
        ]
    }

    result = synthesize_research(
        MockClient(),
        "Analyse NVIDIA's AI business",
        initial_results,
        followup_results
    )

    assert result == "NVIDIA's AI business report [evidence_001]"
    assert captured["model"] == "gemini-3.5-flash-lite"
    assert "Analyse NVIDIA's AI business" in captured["prompt"]
    assert "evidence_001" in captured["prompt"]
    assert "https://example.com/nvidia" in captured["prompt"]
    assert "NVIDIA Partnerships" in captured["prompt"]
 
def test_synthesizer_receives_both_research_results():
    captured = {}

    class MockResponse:
        text = "Final report"

    class MockModels:
        def generate_content(self, model, contents,config=None):
            captured["prompt"] = contents
            return MockResponse()

    class MockClient:
        models = MockModels()

    initial = {"completed_tasks": [{"task_id": "T1"}]}
    followup = {"final_results": [{"gap_id": "G1"}]}

    synthesize_research(MockClient(), "Test query", initial, followup)

    assert "T1" in captured["prompt"]
    assert "G1" in captured["prompt"]
    assert "Test query" in captured["prompt"]
    # Prompts must stay compact; raw research dumps must not leak into the
    # synthesis prompt even when they exceed the prompt budget.
    assert str(initial) not in captured["prompt"]
    assert str(followup) not in captured["prompt"]

def test_synthesizer_handles_unavailable_tavily_results(monkeypatch):
    captured = {}

    class MockResponse:
        text = "Report based on internal evidence [evidence_001]"

    def mock_generate(client, prompt, config=None, model=None, **kwargs):
        captured["prompt"] = prompt
        return MockResponse()

    monkeypatch.setattr(
        "agents.research_synthesizer.generate_content_with_failover",
        mock_generate
    )

    initial = {
        "completed_tasks": [
            {
                "task_id": "T1",
                "result": {
                    "evidences": [
                        {
                            "evidence_id": "evidence_001",
                            "text": "NVIDIA produces GPUs."
                        }
                    ]
                }
            }
        ]
    }

    followup = {
        "final_results": [
            {
                "gap_id": "G1",
                "result": {"results": []},
                "error": "Tavily API unavailable"
            }
        ]
    }

    result = synthesize_research(
        None,
        "Analyse NVIDIA",
        initial,
        followup
    )

    assert result == "Report based on internal evidence [evidence_001]"
    assert "evidence_001" in captured["prompt"]
    assert "Tavily API unavailable" in captured["prompt"]
    assert "results" in captured["prompt"]


def test_synthesis_with_insufficient_evidence_acknowledges_limitation():
    """When evidence is empty, the synthesis prompt must not fabricate claims."""
    captured = {}

    class MockResponse:
        text = "Insufficient evidence is available to answer this question."

    class MockModels:
        def generate_content(self, model, contents, config=None, **kwargs):
            captured["prompt"] = contents
            return MockResponse()

    class MockClient:
        models = MockModels()

    initial = {"completed_tasks": []}
    followup = {"final_results": []}

    result = synthesize_research(
        MockClient(),
        "What is the revenue of AcmeWidgets Corp in Q3 2024?",
        initial,
        followup,
    )

    assert result == "Insufficient evidence is available to answer this question."
    # The prompt must contain the insufficiency guidance.
    assert "insufficient" in captured["prompt"].lower()
    assert "acknowledge" in captured["prompt"].lower()
    # No evidence passages or source URLs should appear when evidence is empty.
    assert "Text for task" not in captured["prompt"]
    assert "https://" not in captured["prompt"]