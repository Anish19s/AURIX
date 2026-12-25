"""Real Tavily integration tests (gated on API key availability).

These exercise the ACTUAL search provider (not mocks). They are skipped when
TAVILY_API_KEY is absent or the provider is unreachable, so they do not break
offline/unit test runs. Credit use is kept small (a handful of searches).
"""
import os

import pytest

from dotenv import load_dotenv

load_dotenv(".env")

pytestmark = pytest.mark.skipif(
    not os.getenv("TAVILY_API_KEY"),
    reason="TAVILY_API_KEY not set; skipping real Tavily integration test.",
)


def test_real_search_web_returns_results_with_raw_content():
    """search_web against the real provider returns usable evidence."""
    from agents.web_search import search_web

    result = search_web("NVIDIA data center revenue fiscal 2025", max_results=3)
    assert result["error"] is None
    assert len(result["results"]) >= 1

    first = result["results"][0]
    assert first["url"]
    assert first["title"]
    # Advanced depth + raw content should provide substantial content.
    assert len(first["content"]) > 0
    # raw_content may or may not be populated by the provider; when present it
    # should be at least as long as the snippet.
    if first.get("raw_content"):
        assert len(first["raw_content"]) >= len(first["content"])


def test_real_followup_dedups_within_gap_and_skips_near_dups():
    """Real follow-up: identical/near-identical queries are not re-searched."""
    from agents.followup_research import conduct_followup_research

    class FakeClient:
        pass

    gap_analysis = {"gaps": [
        {"gap_id": "G1", "task_id": "T1",
         "research_question": "NVIDIA data center revenue fiscal 2025"},
        {"gap_id": "G2", "task_id": "T2",
         "research_question": "NVIDIA data center revenue fiscal 2025!"},
    ]}
    out = conduct_followup_research(None, FakeClient(), gap_analysis)

    # Near-duplicate second gap is skipped -> only G1 searched.
    assert len(out["final_results"]) == 1
    assert len(out["final_results"][0]["evidences"]) >= 1
