"""Focused deterministic tests for nullable citation indices and evaluator resilience."""
import json

from backend.schemas.research import RelationshipClaimSchema
from generation.answer_evaluator import evaluate_answer


class _FakeClient:
    def __init__(self, response_text):
        self.response_text = response_text
        self.models = self

    class models:
        @staticmethod
        def generate_content(model, contents):
            class _R:
                pass
            _R.text = None  # placeholder, overwritten below
            return _R()


class _Response:
    def __init__(self, text):
        self.text = text


class _Models:
    def __init__(self, response_text):
        self._response_text = response_text

    def generate_content(self, model, contents):
        return _Response(self._response_text)


class _Client:
    def __init__(self, response_text):
        self.models = _Models(response_text)


def test_relationship_claim_schema_accepts_none_and_int():
    assert RelationshipClaimSchema(
        id="c1", statement="s", evidence="e", citation_index=None
    ).citation_index is None
    assert RelationshipClaimSchema(
        id="c2", statement="s", evidence="e", citation_index=3
    ).citation_index == 3


def test_evaluator_empty_response_returns_unavailable():
    client = _Client("")
    result = evaluate_answer(client, "q", {}, "answer")
    assert result["status"] == "unavailable"
    assert result["scores"] == {}


def test_evaluator_malformed_json_returns_unavailable():
    client = _Client("not json")
    result = evaluate_answer(client, "q", {}, "answer")
    assert result["status"] == "unavailable"


def test_evaluator_valid_json_preserved():
    payload = {
        "relevance": 4,
        "groundedness": 4,
        "coverage": 3,
        "depth": 4,
        "completeness": 4,
        "weaknesses": [],
        "explanation": "ok",
    }
    client = _Client(json.dumps(payload))
    result = evaluate_answer(client, "q", {}, "answer")
    assert result == payload
