from unittest.mock import MagicMock

from agents.gap_analyzer import analyze_research_gaps
from agents.prompt_budget import (
    GAP_PROMPT_MAX_TOKENS,
    PLANNER_PROMPT_MAX_TOKENS,
    RERANK_PROMPT_MAX_TOKENS,
    SEMANTIC_PROMPT_MAX_TOKENS,
    SYNTHESIS_PROMPT_MAX_TOKENS,
    build_gap_prompt,
    build_planner_prompt,
    build_rerank_prompt,
    build_semantic_prompt,
    build_synthesis_prompt,
    estimate_tokens,
)


def _large_results():
    tasks = []
    for i in range(20):
        evidences = [
            {
                "evidence_id": f"EVD{i:03d}-{j:02d}",
                "text": "A" * 5000,
                "expanded_context": {
                    "sources": [
                        {
                            "source_title": f"Source {i}",
                            "source_url": f"https://example.com/{i}",
                        }
                    ]
                },
            }
            for j in range(10)
        ]
        claims = {
            f"CLM{i:03d}-{j:02d}": {
                "claim_id": f"CLM{i:03d}-{j:02d}",
                "description": "B" * 2000,
                "predicate": "PARTNERS_WITH",
                "subject": "A",
                "object": "B",
            }
            for j in range(5)
        }
        tasks.append(
            {
                "task_id": f"T{i:02d}",
                "question": f"Question {i}",
                "result": {"evidences": evidences, "claims": claims},
            }
        )
    return {"completed_tasks": tasks}


def _large_followup():
    return {
        "final_results": [
            {
                "gap_id": f"G{i:02d}",
                "task_id": f"T{i:02d}",
                "research_question": f"Follow-up {i}",
                "result": {
                    "results": [
                        {
                            "title": f"Web {i}",
                            "url": f"https://example.com/web/{i}",
                            "content": "C" * 5000,
                            "score": 0.9,
                        }
                    ]
                },
            }
            for i in range(10)
        ]
    }


def test_gap_prompt_bounded_and_preserves_ids():
    results = _large_results()
    prompt = build_gap_prompt("Broad query", results)

    assert estimate_tokens(prompt) <= GAP_PROMPT_MAX_TOKENS
    assert "T00" in prompt
    assert "T19" in prompt
    assert "EVD000-00" in prompt
    assert "EVD019-09" in prompt
    assert "https://example.com/19" in prompt
    # The full 50 KB-per-evidence corpus must not be duplicated.
    assert "A" * 5000 not in prompt
    assert prompt.count("A") < 20000


def test_synthesis_prompt_bounded_and_preserves_citations():
    initial = _large_results()
    followup = _large_followup()
    prompt = build_synthesis_prompt(
        "Broad query",
        initial,
        followup,
        research_mode="hybrid",
    )

    assert estimate_tokens(prompt) <= SYNTHESIS_PROMPT_MAX_TOKENS
    assert "EVD000-00" in prompt
    assert "EVD019-09" in prompt
    assert "https://example.com/web/9" in prompt
    assert "CLM019-04" in prompt


def test_planner_prompt_bounded_with_huge_query():
    prompt = build_planner_prompt("Q" * 100000)
    assert estimate_tokens(prompt) <= PLANNER_PROMPT_MAX_TOKENS
    assert "User's query:" in prompt


def test_rerank_and_semantic_prompts_bounded():
    evidences = [
        {
            "evidence_id": f"EVD{i:03d}",
            "text": "A" * 5000,
        }
        for i in range(50)
    ]
    rerank_prompt = build_rerank_prompt("Query", evidences)
    assert estimate_tokens(rerank_prompt) <= RERANK_PROMPT_MAX_TOKENS
    assert "EVD049" in rerank_prompt

    sources = {
        "evidence": {f"EVD{i:03d}": "X" * 5000 for i in range(50)},
        "claims": {},
        "web_sources": {
            "https://example.com/1": {
                "title": "One",
                "content": "Y" * 5000,
            }
        },
    }
    semantic_prompt = build_semantic_prompt("R" * 50000, sources)
    assert estimate_tokens(semantic_prompt) <= SEMANTIC_PROMPT_MAX_TOKENS
    assert "EVD049" in semantic_prompt
    assert "https://example.com/1" in semantic_prompt


def test_gap_analyzer_uses_bounded_prompt():
    client = MagicMock()
    client.models.generate_content.return_value.text = '{"gaps": []}'

    analyze_research_gaps(client, "Query", _large_results())

    prompt = client.models.generate_content.call_args.kwargs["contents"]
    assert estimate_tokens(prompt) <= GAP_PROMPT_MAX_TOKENS
    assert "EVD019-09" in prompt
