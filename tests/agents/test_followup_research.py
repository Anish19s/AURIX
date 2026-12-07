from agents.followup_research import conduct_followup_research


def test_conduct_followup_research(monkeypatch):
    calls = []

    def mock_search(driver, client, question):
        calls.append(question)
        return {
            "query": question,
            "evidences": [{"text": f"Evidence for {question}"}]
        }

    monkeypatch.setattr(
        "agents.followup_research.search_company_knowledge",
        mock_search
    )

    gap_analysis = {
        "gaps": [
            {
                "gap_id": "G1",
                "research_question": "What are NVIDIA's partnerships?"
            },
            {
                "gap_id": "G2",
                "research_question": "What is NVIDIA's financial performance?"
            }
        ]
    }

    result = conduct_followup_research("driver", "client", gap_analysis)

    assert len(calls) == 2
    assert calls == [
        "What are NVIDIA's partnerships?",
        "What is NVIDIA's financial performance?"
    ]

    assert len(result["final_results"]) == 2
    assert result["final_results"][0]["gap_id"] == "G1"
    assert result["final_results"][1]["gap_id"] == "G2"


def test_followup_research_with_no_gaps(monkeypatch):
    def mock_search(*args, **kwargs):
        raise AssertionError("Search should not be called")

    monkeypatch.setattr(
        "agents.followup_research.search_company_knowledge",
        mock_search
    )

    result = conduct_followup_research(
        "driver",
        "client",
        {"gaps": []}
    )

    assert result == {"final_results": []}
