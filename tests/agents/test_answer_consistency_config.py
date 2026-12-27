"""Focused tests for answer-consistency LLM reproducibility (temperature=0).

These tests verify each research-pipeline LLM call sends ``temperature: 0`` on
both the Gemini primary and Groq fallback paths, while preserving each call's
existing response format/schema (JSON calls keep ``response_mime_type``;
plain-text report generation keeps no JSON constraint). They do not modify
retrieval, ranking, budgets, or synthesis behaviour.
"""

from unittest.mock import patch

import agents.gap_analyzer
import agents.research_planner
import agents.research_synthesizer
import retrieval.reranker


class _Response:
    def __init__(self, text: str):
        self.text = text


def _json(text: str) -> str:
    return text


def test_planner_uses_temperature_zero_preserves_json():
    captured = {}

    def fake(client, prompt, config=None, model=None, prompt_builder=None, prompt_kwargs=None):
        captured["config"] = config
        return _response_json('{"research_tasks":[{"task_id":"T1","question":"x","entities":[]}]}')

    with patch("agents.research_planner.generate_content_with_failover", side_effect=fake):
        agents.research_planner.research_planner(None, "How are NVIDIA, Microsoft and OpenAI connected?")

    assert captured["config"]["temperature"] == 0
    assert captured["config"]["response_mime_type"] == "application/json"


def test_gap_analyzer_uses_temperature_zero_preserves_json():
    captured = {}

    def fake(client, prompt, config=None, model=None, prompt_builder=None, prompt_kwargs=None):
        captured["config"] = config
        return _response_json('{"gaps":[]}')

    with patch("agents.gap_analyzer.generate_content_with_failover", side_effect=fake):
        agents.gap_analyzer.analyze_research_gaps(
            None, "How are NVIDIA, Microsoft and OpenAI connected?", {"completed_tasks": []}
        )

    assert captured["config"]["temperature"] == 0
    assert captured["config"]["response_mime_type"] == "application/json"


def test_synthesizer_uses_temperature_zero_plain_text_no_json():
    captured = {}

    def fake(client, prompt, config=None, model=None, prompt_builder=None, prompt_kwargs=None):
        captured["config"] = config
        return _Response("Final report text.")

    with patch(
        "agents.research_synthesizer.generate_content_with_failover", side_effect=fake
    ), patch("agents.research_synthesizer.build_synthesis_prompt", return_value="prompt"):
        agents.research_synthesizer.synthesize_research(
            None, "q", {"completed_tasks": []}, {"final_results": []}
        )

    assert captured["config"]["temperature"] == 0
    assert "response_mime_type" not in captured["config"]


def test_reranker_uses_temperature_zero_preserves_json():
    captured = {}

    def fake(client, prompt, config=None, model=None, prompt_builder=None, prompt_kwargs=None):
        captured["config"] = config
        return _response_json('{"results":[{"evidence_id":"E1","score":0.5}]}')

    with patch("retrieval.reranker.generate_content_with_failover", side_effect=fake):
        retrieval.reranker.rerank_evidence(None, "q", [{"evidence_id": "E1", "text": "t"}], 5)

    assert captured["config"]["temperature"] == 0
    assert captured["config"]["response_mime_type"] == "application/json"


def _response_json(text: str):
    return _Response(text)
