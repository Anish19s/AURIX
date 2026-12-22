from unittest.mock import MagicMock

from agents.gap_analyzer import analyze_research_gaps
from agents.prompt_budget import (
    GAP_PROMPT_MAX_TOKENS,
    GROQ_GAP_PROMPT_MAX_TOKENS,
    GROQ_PLANNER_PROMPT_MAX_TOKENS,
    GROQ_RERANK_MAX_CANDIDATES,
    GROQ_RERANK_PROMPT_MAX_TOKENS,
    GROQ_SEMANTIC_PROMPT_MAX_TOKENS,
    GROQ_SYNTHESIS_PROMPT_MAX_TOKENS,
    PLANNER_PROMPT_MAX_TOKENS,
    RERANK_MAX_CANDIDATES,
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
    rerank_prompt = build_rerank_prompt("Query", evidences[:15])
    assert estimate_tokens(rerank_prompt) <= RERANK_PROMPT_MAX_TOKENS
    assert "EVD014" in rerank_prompt

    # Candidate cap keeps prompt size bounded even for very large candidate sets.
    huge = [
        {"evidence_id": f"H{i:03d}", "text": "passage" * 500, "score": 0.5}
        for i in range(5000)
    ]
    huge_prompt = build_rerank_prompt("Query", huge)
    assert estimate_tokens(huge_prompt) <= RERANK_PROMPT_MAX_TOKENS
    assert "H000" in huge_prompt
    assert "H4999" not in huge_prompt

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


def test_synthesis_prompt_keeps_more_evidence_after_limit_increase():
    initial = {
        "completed_tasks": [
            {
                "task_id": f"T{i}",
                "question": f"Q{i}",
                "result": {
                    "evidences": [
                        {
                            "evidence_id": f"EVD{i:02d}-{j:02d}",
                            "text": f"Evidence text for task {i} item {j}.",
                            "expanded_context": {
                                "sources": [
                                    {
                                        "source_title": f"Source {i}-{j}",
                                        "source_url": f"https://example.com/t{i}/e{j}",
                                    }
                                ]
                            },
                        }
                        for j in range(6)
                    ],
                    "claims": {},
                },
            }
            for i in range(1)
        ]
    }

    prompt = build_synthesis_prompt(
        "Compare NVIDIA and AMD", initial, {"final_results": []}, research_mode="hybrid"
    )

    # With the raised per-task evidence budget (8), all 6 evidences should
    # survive compaction for this single task.
    assert "EVD00-00" in prompt
    assert "EVD00-05" in prompt
    assert estimate_tokens(prompt) <= SYNTHESIS_PROMPT_MAX_TOKENS


def test_synthesis_prompt_contains_comparative_analysis_instructions():
    prompt = build_synthesis_prompt(
        "NVIDIA vs AMD AI accelerator competition",
        {"completed_tasks": []},
        {"final_results": []},
        research_mode="hybrid",
    )

    assert "side-by-side analysis" in prompt.lower() or "comparative" in prompt.lower()
    assert "strengths" in prompt.lower()
    assert "weaknesses" in prompt.lower()
    assert "NVIDIA vs AMD AI accelerator competition" in prompt


def test_groq_prompt_budget_smaller_than_gemini():
    """Groq provider must receive a smaller prompt budget than Gemini."""
    from agents.prompt_budget import (
        GROQ_GAP_PROMPT_MAX_TOKENS,
        GROQ_PLANNER_PROMPT_MAX_TOKENS,
        GROQ_RERANK_PROMPT_MAX_TOKENS,
        GROQ_SEMANTIC_PROMPT_MAX_TOKENS,
        GROQ_SYNTHESIS_PROMPT_MAX_TOKENS,
        GAP_PROMPT_MAX_TOKENS,
        PLANNER_PROMPT_MAX_TOKENS,
        RERANK_PROMPT_MAX_TOKENS,
        SEMANTIC_PROMPT_MAX_TOKENS,
        SYNTHESIS_PROMPT_MAX_TOKENS,
    )

    # Groq budgets must be strictly smaller than Gemini budgets.
    assert GROQ_PLANNER_PROMPT_MAX_TOKENS < PLANNER_PROMPT_MAX_TOKENS
    assert GROQ_GAP_PROMPT_MAX_TOKENS < GAP_PROMPT_MAX_TOKENS
    assert GROQ_SYNTHESIS_PROMPT_MAX_TOKENS < SYNTHESIS_PROMPT_MAX_TOKENS
    assert GROQ_RERANK_PROMPT_MAX_TOKENS < RERANK_PROMPT_MAX_TOKENS
    assert GROQ_SEMANTIC_PROMPT_MAX_TOKENS < SEMANTIC_PROMPT_MAX_TOKENS

    # Groq synthesis budget must fit under Groq's ~7000 input-token limit.
    assert GROQ_SYNTHESIS_PROMPT_MAX_TOKENS <= 5000


def test_build_synthesis_prompt_groq_smaller_than_gemini():
    """The same inputs must produce a smaller prompt for Groq than Gemini."""
    initial = {
        "completed_tasks": [
            {
                "task_id": "T1",
                "question": "What is NVIDIA's Blackwell architecture?",
                "result": {
                    "evidences": [
                        {
                            "evidence_id": "EVD001",
                            "text": "Blackwell is NVIDIA's next-gen GPU architecture." * 50,
                            "expanded_context": {
                                "sources": [
                                    {
                                        "source_title": "NVIDIA Blog",
                                        "source_url": "https://nvidia.com/blog/blackwell",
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

    gemini_prompt = build_synthesis_prompt(
        "Compare NVIDIA and AMD", initial, {"final_results": []},
        research_mode="hybrid", provider="gemini",
    )
    groq_prompt = build_synthesis_prompt(
        "Compare NVIDIA and AMD", initial, {"final_results": []},
        research_mode="hybrid", provider="groq",
    )

    groq_tokens = estimate_tokens(groq_prompt)
    gemini_tokens = estimate_tokens(gemini_prompt)

    assert groq_tokens < gemini_tokens
    assert groq_tokens <= GROQ_SYNTHESIS_PROMPT_MAX_TOKENS
    # Evidence IDs and source URLs must still be preserved for Groq.
    assert "EVD001" in groq_prompt
    assert "https://nvidia.com/blog/blackwell" in groq_prompt


def test_build_gap_prompt_groq_smaller_than_gemini():
    """Gap analysis prompt must be smaller for Groq."""
    results = {
        "completed_tasks": [
            {
                "task_id": "T1",
                "question": "NVIDIA partnerships?",
                "result": {
                    "evidences": [
                        {
                            "evidence_id": "EVD001",
                            "text": "NVIDIA partners with TSMC." * 100,
                            "expanded_context": {
                                "sources": [
                                    {
                                        "source_title": "TSMC News",
                                        "source_url": "https://tsmc.com/news",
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

    gemini_prompt = build_gap_prompt("Query", results, provider="gemini")
    groq_prompt = build_gap_prompt("Query", results, provider="groq")

    assert estimate_tokens(groq_prompt) < estimate_tokens(gemini_prompt)
    assert estimate_tokens(groq_prompt) <= GROQ_GAP_PROMPT_MAX_TOKENS
    assert "EVD001" in groq_prompt


def test_build_rerank_prompt_groq_fewer_candidates():
    """Reranker must send fewer candidates to Groq and fit within its budget."""
    evidences = [
        {"evidence_id": f"E{i:03d}", "text": f"Passage {i}" * 20}
        for i in range(50)
    ]

    gemini_prompt = build_rerank_prompt("Query", evidences, provider="gemini")
    groq_prompt = build_rerank_prompt("Query", evidences, provider="groq")

    groq_tokens = estimate_tokens(groq_prompt)
    gemini_tokens = estimate_tokens(gemini_prompt)

    # Groq budget is smaller and Groq prompt must fit within it.
    assert GROQ_RERANK_MAX_CANDIDATES < RERANK_MAX_CANDIDATES
    assert GROQ_RERANK_PROMPT_MAX_TOKENS < RERANK_PROMPT_MAX_TOKENS
    assert groq_tokens <= GROQ_RERANK_PROMPT_MAX_TOKENS
    assert gemini_tokens <= RERANK_PROMPT_MAX_TOKENS
    # Groq sends fewer candidates: fewer evidence IDs in the prompt.
    groq_ids = [line for line in groq_prompt.split("\n") if line.startswith("[E")]
    gemini_ids = [line for line in gemini_prompt.split("\n") if line.startswith("[E")]
    assert len(groq_ids) <= len(gemini_ids)


def test_build_planner_prompt_groq_smaller_than_gemini():
    """Planner prompt must fit within Groq's smaller budget."""
    big_query = "Compare everything about AI companies " * 500

    gemini_prompt = build_planner_prompt(big_query, provider="gemini")
    groq_prompt = build_planner_prompt(big_query, provider="groq")

    # Both are trimmed to fit their respective budgets; Groq budget is smaller.
    assert GROQ_PLANNER_PROMPT_MAX_TOKENS < PLANNER_PROMPT_MAX_TOKENS
    assert estimate_tokens(groq_prompt) <= GROQ_PLANNER_PROMPT_MAX_TOKENS
    assert estimate_tokens(gemini_prompt) <= PLANNER_PROMPT_MAX_TOKENS
    assert "User's query:" in groq_prompt


def test_build_semantic_prompt_groq_smaller_than_gemini():
    """Semantic validation prompt must be smaller for Groq."""
    report = "NVIDIA leads in AI chips [evidence_001]. AMD is second [evidence_002]." * 100
    sources = {
        "evidence": {
            "evidence_001": "NVIDIA Blackwell details.",
            "evidence_002": "AMD Instinct details.",
        },
        "claims": {},
        "web_sources": {},
    }

    gemini_prompt = build_semantic_prompt(report, sources, provider="gemini")
    groq_prompt = build_semantic_prompt(report, sources, provider="groq")

    assert estimate_tokens(groq_prompt) < estimate_tokens(gemini_prompt)
    assert estimate_tokens(groq_prompt) <= GROQ_SEMANTIC_PROMPT_MAX_TOKENS
