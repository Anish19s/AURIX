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
                "result": {
                    "evidences": [
                        {"evidence_id": "evidence_002", "text": "NVIDIA has AI partnerships."}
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
    assert captured["model"] == "gemini-2.5-flash"
    assert "Analyse NVIDIA's AI business" in captured["prompt"]
    assert "evidence_001" in captured["prompt"]
    assert "evidence_002" in captured["prompt"]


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

    assert str(initial) in captured["prompt"]
    assert str(followup) in captured["prompt"]
