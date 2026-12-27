"""Tests for prompt-budget retrieval channel classification.

Verifies graph-derived evidence (methods "entity"/"multi_hop"/"keyword") is
counted as the "graph" channel instead of being invisible due to substring
matching against "graph".
"""

from agents.prompt_budget import _evidence_channels


def test_evidence_channels_classifies_graph_methods_as_graph():
    assert _evidence_channels({"retrieval_methods": ["entity"]}) == {"graph"}
    assert _evidence_channels({"retrieval_methods": ["multi_hop"]}) == {"graph"}
    assert _evidence_channels({"retrieval_methods": ["keyword"]}) == {"graph"}
    assert _evidence_channels({"retrieval_methods": ["entity", "multi_hop"]}) == {"graph"}
    assert _evidence_channels({"retrieval_methods": ["graph"]}) == {"graph"}


def test_evidence_channels_classifies_vector_and_multi_channel():
    assert _evidence_channels({"retrieval_methods": ["vector"]}) == {"vector"}
    assert _evidence_channels({"retrieval_methods": ["entity", "vector"]}) == {"graph", "vector"}
    assert _evidence_channels({"retrieval_methods": ["keyword", "vector"]}) == {"graph", "vector"}


def test_evidence_channels_classifies_web_and_empty():
    assert _evidence_channels({"retrieval_methods": ["tavily"]}) == {"web"}
    assert _evidence_channels({"retrieval_methods": ["web"]}) == {"web"}
    assert _evidence_channels({}) == set()
    assert _evidence_channels({"retrieval_methods": []}) == set()
    assert _evidence_channels({"retrieval_methods": None}) == set()
