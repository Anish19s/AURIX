"""Deterministic tests for retrieval observability logs (no live APIs)."""
import logging

from agents.research_orchestrator import _normalize_web_results


def test_tavily_normalize_logs_count_and_ids(caplog):
    results = [
        {"url": "https://a.example", "title": "A", "content": "alpha"},
        {"url": "https://b.example", "title": "B", "content": "beta"},
    ]
    with caplog.at_level(logging.INFO, logger="agents.research_orchestrator"):
        normalized = _normalize_web_results(
            results, target_id="R1", task_id="T1", gap_id="G1", req_id="R1"
        )
    assert len(normalized) == 2
    assert "tavily_normalize" in caplog.text
    assert "returned=2" in caplog.text
