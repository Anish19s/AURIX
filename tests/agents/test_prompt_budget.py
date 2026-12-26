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
    _is_comparative_query,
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
    assert "Q" * 1000 in prompt  # Query text should be present (possibly truncated)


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
    """Groq and Gemini start with equal evidence allocation; for inputs small
    enough to fit both budgets, prompts are identical. For larger inputs,
    Groq's reducer cascade produces a smaller prompt within its 5,000-token
    ceiling while Gemini keeps more context."""
    initial = {
        "completed_tasks": [
            {
                "task_id": f"T{i}",
                "question": f"Question {i}",
                "result": {
                    "evidences": [
                        {
                            "evidence_id": f"EVD{i:02d}-{j:02d}",
                            "text": f"Evidence text for task {i} item {j}. " * 40,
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
            for i in range(3)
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

    # Both fit within their respective token ceilings.
    assert gemini_tokens <= SYNTHESIS_PROMPT_MAX_TOKENS
    assert groq_tokens <= GROQ_SYNTHESIS_PROMPT_MAX_TOKENS
    # Groq's initial evidence allocation now matches Gemini (12/1500/30).
    # Groq's reducer may fire due to its smaller token ceiling.
    if gemini_tokens > GROQ_SYNTHESIS_PROMPT_MAX_TOKENS:
        assert groq_tokens < gemini_tokens
    # Evidence IDs and source URLs must still be preserved for Groq.
    assert "EVD00-00" in groq_prompt
    assert "https://example.com/t0/e0" in groq_prompt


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
    assert big_query[:200] in groq_prompt or "Compare everything" in groq_prompt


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


def test_planner_detects_comparative_query():
    """Comparative queries should be detected and routed to comparison planning."""
    query = "Compare OpenAI, Anthropic and Google DeepMind"
    assert _is_comparative_query(query) is True


def test_planner_detects_versus_query():
    query = "NVIDIA versus AMD in AI accelerators"
    assert _is_comparative_query(query) is True


def test_planner_detects_non_comparative_query():
    query = "What is NVIDIA's Blackwell architecture?"
    assert _is_comparative_query(query) is False


def test_planner_generates_comparison_tasks():
    """Comparative query should produce entities, dimensions and comparison tasks."""
    query = "Compare OpenAI, Anthropic and Google DeepMind across foundation models, enterprise adoption and cloud infrastructure."
    prompt = build_planner_prompt(query)
    assert "COMPARATIVE QUERY DETECTED" in prompt
    assert "entities" in prompt.lower()
    assert "dimensions" in prompt.lower()
    assert query in prompt


def test_planner_standard_query_unchanged():
    """Non-comparative queries should still use the standard planner prompt."""
    query = "What is NVIDIA's Blackwell architecture?"
    prompt = build_planner_prompt(query)
    assert "COMPARATIVE QUERY DETECTED" not in prompt
    assert query in prompt


def test_synthesis_includes_comparison_targets():
    """Synthesis prompt should include entities and dimensions for comparative queries."""
    initial = {"completed_tasks": []}
    followup = {"final_results": []}
    prompt = build_synthesis_prompt(
        "Compare NVIDIA and AMD",
        initial,
        followup,
        entities=["NVIDIA", "AMD"],
        comparison_dimensions=["performance", "enterprise adoption"],
        is_comparative=True,
    )
    assert "COMPARISON TARGETS" in prompt
    assert "NVIDIA" in prompt
    assert "AMD" in prompt
    assert "performance" in prompt
    assert "enterprise adoption" in prompt


def test_synthesis_preserves_evidence_beyond_top_8():
    """More than 8 evidence items per task should be available when budget allows."""
    initial = {
        "completed_tasks": [
            {
                "task_id": "T1",
                "question": "NVIDIA products",
                "result": {
                    "evidences": [
                        {
                            "evidence_id": f"EVD{i:03d}",
                            "text": f"Evidence text for item {i} with details about NVIDIA.",
                            "expanded_context": {
                                "sources": [
                                    {
                                        "source_title": f"Source {i}",
                                        "source_url": f"https://example.com/src{i}",
                                    }
                                ]
                            },
                        }
                        for i in range(12)
                    ],
                    "claims": {},
                },
            }
        ]
    }
    prompt = build_synthesis_prompt(
        "NVIDIA products", initial, {"final_results": []}, provider="gemini"
    )
    # 12 evidences should be included (budget allows 12 per task for Gemini)
    assert "EVD000" in prompt
    assert "EVD011" in prompt


def test_synthesis_groq_smaller_than_gemini_with_comparison():
    """Groq synthesis prompt should be smaller than Gemini for large comparative
    inputs where Groq's reducer cascade fires but Gemini's does not."""
    initial = {
        "completed_tasks": [
            {
                "task_id": f"T{i}",
                "question": f"NVIDIA vs AMD performance {i}",
                "result": {
                    "evidences": [
                        {
                            "evidence_id": f"EVD{i:02d}-{j:02d}",
                            "text": f"NVIDIA Blackwell architecture details for item {j}. " * 50,
                            "expanded_context": {
                                "sources": [
                                    {
                                        "source_title": "NVIDIA Blog",
                                        "source_url": "https://nvidia.com/blog/blackwell",
                                    }
                                ]
                            },
                        }
                        for j in range(6)
                    ],
                    "claims": {},
                },
            }
            for i in range(3)
        ]
    }
    gemini_prompt = build_synthesis_prompt(
        "Compare NVIDIA and AMD",
        initial,
        {"final_results": []},
        entities=["NVIDIA", "AMD"],
        comparison_dimensions=["performance"],
        is_comparative=True,
        provider="gemini",
    )
    groq_prompt = build_synthesis_prompt(
        "Compare NVIDIA and AMD",
        initial,
        {"final_results": []},
        entities=["NVIDIA", "AMD"],
        comparison_dimensions=["performance"],
        is_comparative=True,
        provider="groq",
    )

    groq_tokens = estimate_tokens(groq_prompt)
    gemini_tokens = estimate_tokens(gemini_prompt)

    assert gemini_tokens <= SYNTHESIS_PROMPT_MAX_TOKENS
    assert groq_tokens <= GROQ_SYNTHESIS_PROMPT_MAX_TOKENS
    # For large inputs, Groq's reducer fires due to its smaller ceiling.
    if gemini_tokens > GROQ_SYNTHESIS_PROMPT_MAX_TOKENS:
        assert groq_tokens < gemini_tokens
    assert "NVIDIA" in groq_prompt
    assert "EVD00-00" in groq_prompt


def test_gap_prompt_includes_comparative_coverage_check():
    """Gap prompt for comparative queries should check entity-dimension coverage."""
    results = {"completed_tasks": []}
    prompt = build_gap_prompt(
        "Compare NVIDIA and AMD",
        results,
        entities=["NVIDIA", "AMD"],
        comparison_dimensions=["performance", "enterprise adoption"],
        is_comparative=True,
    )
    assert "COMPARATIVE COVERAGE CHECK" in prompt
    assert "NVIDIA" in prompt
    assert "AMD" in prompt
    assert "performance" in prompt
    assert "enterprise adoption" in prompt


def test_gap_prompt_standard_query_unchanged():
    """Non-comparative gap prompt should not include coverage check."""
    results = {"completed_tasks": []}
    prompt = build_gap_prompt("What is NVIDIA's revenue?", results)
    assert "COMPARATIVE COVERAGE CHECK" not in prompt


def test_synthesis_requires_evidence_grounding():
    """Synthesis prompt should require claims to be tied to specific evidence IDs."""
    prompt = build_synthesis_prompt(
        "Test query",
        {"completed_tasks": []},
        {"final_results": []},
        max_tokens=20000,  # Large budget to avoid trimming for this check
    )
    assert "Cite the specific evidence ID" in prompt
    assert "distinguish documented facts from analytical inference" in prompt
    assert "evidence is insufficient" in prompt.lower()
    assert "[evidence_001]" in prompt


def test_synthesis_omits_evidence_with_record():
    """When evidence exceeds budget, omitted IDs should be recorded."""
    initial = {
        "completed_tasks": [
            {
                "task_id": "T1",
                "question": "Test",
                "result": {
                    "evidences": [
                        {
                            "evidence_id": f"EVD{i:03d}",
                            "text": f"Evidence {i}" * 200,
                        }
                        for i in range(15)
                    ],
                    "claims": {},
                },
            }
        ]
    }
    # Groq budget allows only 6 evidence items per task
    prompt = build_synthesis_prompt(
        "Test query", initial, {"final_results": []}, provider="groq"
    )
    assert "Omitted evidence IDs:" in prompt


# ---------------------------------------------------------------------------
# Stage 3 Fix 1: Groq/Gemini synthesis budget alignment tests
# ---------------------------------------------------------------------------

def test_groq_and_gemini_same_initial_evidence_allocation():
    """Groq and Gemini now start synthesis with identical max_evidence,
    max_evidence_chars and max_claims (12/1500/30). Only the token ceiling
    differs (Groq 5,000 vs Gemini 16,000)."""
    from agents.prompt_budget import (
        GROQ_SYNTHESIS_PROMPT_MAX_TOKENS, SYNTHESIS_PROMPT_MAX_TOKENS,
    )
    assert GROQ_SYNTHESIS_PROMPT_MAX_TOKENS == 5000
    assert SYNTHESIS_PROMPT_MAX_TOKENS == 16000

    # Small input: both providers produce the same prompt (fits within both
    # budgets since Groq's initial data is now aligned with Gemini's).
    initial = {
        "completed_tasks": [
            {
                "task_id": "T1",
                "question": "NVIDIA Blackwell",
                "result": {
                    "evidences": [
                        {
                            "evidence_id": "EVD001",
                            "text": "Blackwell is NVIDIA's GPU architecture.",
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
    gemini_prompt = build_synthesis_prompt(
        "Q", initial, {"final_results": []}, provider="gemini",
    )
    groq_prompt = build_synthesis_prompt(
        "Q", initial, {"final_results": []}, provider="groq",
    )
    assert estimate_tokens(gemini_prompt) == estimate_tokens(groq_prompt)
    assert estimate_tokens(groq_prompt) <= GROQ_SYNTHESIS_PROMPT_MAX_TOKENS


def test_groq_reducer_preserves_entity_diversity():
    """When Groq's reducer fires, evidence diversity across entities is
    preserved (best-per-entity selection in _task_section)."""
    initial = {
        "completed_tasks": [
            {
                "task_id": "T1",
                "question": "Multi-entity query",
                "result": {
                    "evidences": [
                        {
                            "evidence_id": f"EVD{i:03d}",
                            "text": f"Evidence about {entity} item {j}. " * 30,
                            "expanded_context": {
                                "sources": [
                                    {
                                        "source_title": f"{entity} Corp",
                                        "source_url": f"https://{entity.lower()}.com/e{j}",
                                    }
                                ]
                            },
                        }
                        for j in range(4)
                    ],
                    "claims": {},
                },
            }
            for i, entity in enumerate(["NVIDIA", "AMD", "Intel", "Google"])
        ]
    }
    groq_prompt = build_synthesis_prompt(
        "Multi-entity query", initial, {"final_results": []}, provider="groq",
    )
    assert estimate_tokens(groq_prompt) <= GROQ_SYNTHESIS_PROMPT_MAX_TOKENS
    # All four entities should be represented (best-per-entity selection).
    assert "NVIDIA Corp" in groq_prompt
    assert "AMD Corp" in groq_prompt
    assert "Intel Corp" in groq_prompt
    assert "Google Corp" in groq_prompt


def test_groq_prompt_reducer_cascade_fits_budget():
    """Groq's reducer cascade eventually produces a prompt within its
    5,000-token ceiling even with very large inputs."""
    from agents.prompt_budget import GROQ_SYNTHESIS_PROMPT_MAX_TOKENS
    initial = {
        "completed_tasks": [
            {
                "task_id": f"T{i}",
                "question": f"Query {i}",
                "result": {
                    "evidences": [
                        {
                            "evidence_id": f"EVD{i:03d}-{j:02d}",
                            "text": f"Substantial evidence text {i}-{j}. " * 100,
                            "expanded_context": {
                                "sources": [
                                    {
                                        "source_title": f"Source {i}-{j}",
                                        "source_url": f"https://example.com/s{i}-e{j}",
                                    }
                                ]
                            },
                        }
                        for j in range(10)
                    ],
                    "claims": {},
                },
            }
            for i in range(10)
        ]
    }
    groq_prompt = build_synthesis_prompt(
        "Large query", initial, {"final_results": []}, provider="groq",
    )
    assert estimate_tokens(groq_prompt) <= GROQ_SYNTHESIS_PROMPT_MAX_TOKENS
    assert "EVD000-00" in groq_prompt  # Priority evidence preserved


if __name__ == "__main__":
    import pytest
    pytest.main([__file__, "-v"])


# ---------------------------------------------------------------------------
# Stage 3 Fix 2: Requirement-aware evidence allocation in synthesis
# ---------------------------------------------------------------------------

def test_synthesis_requirement_aware_evidence_allocation():
    """Each requirement with linked evidence gets at least one evidence item
    in synthesis context, even when evidence is spread across multiple tasks."""
    initial = {
        "completed_tasks": [
            {
                "task_id": "T1",
                "question": "Requirement 1",
                "req_ids": ["R1"],
                "result": {
                    "evidences": [
                        {
                            "evidence_id": "EVD-R1-01",
                            "text": "Evidence for requirement 1 about NVIDIA hardware.",
                            "expanded_context": {
                                "sources": [
                                    {
                                        "source_title": "NVIDIA Blog",
                                        "source_url": "https://nvidia.com/blog/hw",
                                    }
                                ]
                            },
                        },
                        {
                            "evidence_id": "EVD-R1-02",
                            "text": "More evidence for requirement 1.",
                            "expanded_context": {
                                "sources": [
                                    {
                                        "source_title": "NVIDIA Blog",
                                        "source_url": "https://nvidia.com/blog/hw2",
                                    }
                                ]
                            },
                        },
                    ],
                    "claims": {},
                },
            },
            {
                "task_id": "T2",
                "question": "Requirement 2",
                "req_ids": ["R2"],
                "result": {
                    "evidences": [
                        {
                            "evidence_id": "EVD-R2-01",
                            "text": "Evidence for requirement 2 about CUDA ecosystem.",
                            "expanded_context": {
                                "sources": [
                                    {
                                        "source_title": "NVIDIA Docs",
                                        "source_url": "https://docs.nvidia.com/cuda",
                                    }
                                ]
                            },
                        },
                    ],
                    "claims": {},
                },
            },
        ]
    }
    requirements = [
        {"req_id": "R1", "description": "NVIDIA GPU hardware", "category": "technical", "entities": ["NVIDIA"]},
        {"req_id": "R2", "description": "CUDA software ecosystem", "category": "strategic", "entities": ["NVIDIA"]},
    ]

    gemini_prompt = build_synthesis_prompt(
        "NVIDIA analysis", initial, {"final_results": []},
        requirements=requirements, provider="gemini",
    )
    groq_prompt = build_synthesis_prompt(
        "NVIDIA analysis", initial, {"final_results": []},
        requirements=requirements, provider="groq",
    )

    # Both providers must include evidence for both requirements.
    assert "EVD-R1-01" in gemini_prompt
    assert "EVD-R2-01" in gemini_prompt
    assert "EVD-R1-01" in groq_prompt
    assert "EVD-R2-01" in groq_prompt
    assert estimate_tokens(gemini_prompt) <= SYNTHESIS_PROMPT_MAX_TOKENS
    assert estimate_tokens(groq_prompt) <= GROQ_SYNTHESIS_PROMPT_MAX_TOKENS


def test_synthesis_requirement_without_evidence_not_fabricated():
    """Requirements with no linked evidence are not fabricated; only
    existing evidence IDs appear in synthesis context."""
    initial = {
        "completed_tasks": [
            {
                "task_id": "T1",
                "question": "Known topic",
                "req_ids": ["R1"],
                "result": {
                    "evidences": [
                        {
                            "evidence_id": "EVD-R1-01",
                            "text": "Real evidence for requirement 1.",
                            "expanded_context": {
                                "sources": [
                                    {
                                        "source_title": "Source A",
                                        "source_url": "https://source-a.com",
                                    }
                                ]
                            },
                        },
                    ],
                    "claims": {},
                },
            },
            {
                "task_id": "T2",
                "question": "Unknown topic",
                "req_ids": ["R2"],
                "result": {
                    "evidences": [],
                    "claims": {},
                },
            },
        ]
    }
    requirements = [
        {"req_id": "R1", "description": "Known topic evidence", "category": "technical", "entities": ["NVIDIA"]},
        {"req_id": "R2", "description": "Unknown topic no evidence", "category": "strategic", "entities": ["AMD"]},
    ]

    prompt = build_synthesis_prompt(
        "Mixed query", initial, {"final_results": []},
        requirements=requirements, provider="groq",
    )
    assert estimate_tokens(prompt) <= GROQ_SYNTHESIS_PROMPT_MAX_TOKENS
    # R1 evidence must appear
    assert "EVD-R1-01" in prompt
    # R2 has no evidence - nothing fabricated; no fake evidence IDs for R2
    assert "EVD-R2-01" not in prompt


def test_synthesis_required_evidence_survives_reducer():
    """Required evidence survives even when the reducer cascade fires due to
    Groq's small token ceiling."""
    initial = {
        "completed_tasks": [
            {
                "task_id": f"T{i}",
                "question": f"Query {i}",
                "req_ids": [f"R{i}"],
                "result": {
                    "evidences": [
                        {
                            "evidence_id": f"EVD-R{i}-01",
                            "text": f"Evidence for requirement {i}. " * 80,
                            "expanded_context": {
                                "sources": [
                                    {
                                        "source_title": f"Source {i}",
                                        "source_url": f"https://source{i}.com",
                                    }
                                ]
                            },
                        },
                        {
                            "evidence_id": f"EVD-R{i}-02",
                            "text": f"Extra evidence for requirement {i}. " * 80,
                            "expanded_context": {
                                "sources": [
                                    {
                                        "source_title": f"Source {i}",
                                        "source_url": f"https://source{i}.com/2",
                                    }
                                ]
                            },
                        },
                    ],
                    "claims": {},
                },
            }
            for i in range(5)
        ]
    }
    requirements = [
        {"req_id": f"R{i}", "description": f"Requirement {i}", "category": "technical", "entities": ["NVIDIA"]}
        for i in range(5)
    ]

    groq_prompt = build_synthesis_prompt(
        "Large query", initial, {"final_results": []},
        requirements=requirements, provider="groq",
    )
    assert estimate_tokens(groq_prompt) <= GROQ_SYNTHESIS_PROMPT_MAX_TOKENS
    # All 5 required evidence IDs must survive even under Groq's reducer.
    for i in range(5):
        assert f"EVD-R{i}-01" in groq_prompt, f"Required evidence EVD-R{i}-01 missing from Groq prompt"
