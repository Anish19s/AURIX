import hashlib
from agents.followup_research import _normalize_tavily_result, _normalize_gap_results, _canonical_url


class TestCanonicalUrl:
    def test_strips_trailing_slash(self):
        assert _canonical_url("https://example.com/page/") == "https://example.com/page"

    def test_lowercases(self):
        assert _canonical_url("https://Example.com/Page") == "https://example.com/page"

    def test_handles_none(self):
        assert _canonical_url(None) == ""

    def test_handles_empty(self):
        assert _canonical_url("") == ""


class TestNormalizeTavilyResult:
    def test_basic_normalization(self):
        result = {"title": "Test Title", "url": "https://example.com/test", "content": "Test content", "score": 0.9}
        gap = {"gap_id": "G1", "task_id": "T1"}
        ev = _normalize_tavily_result(result, gap)
        assert ev is not None
        assert ev["evidence_id"].startswith("tavily_")
        assert ev["text"] == "Test content"
        assert ev["source_title"] == "Test Title"
        assert ev["source_url"] == "https://example.com/test"
        assert ev["score"] == 0.9
        assert ev["retrieval_methods"] == ["tavily"]
        assert ev["task_ids"] == ["T1"]
        assert ev["gap_ids"] == ["G1"]
        assert ev["claims"] == []
        assert ev["_raw_tavily"] == result

    def test_deterministic_id(self):
        result = {"title": "T", "url": "https://example.com/page", "content": "c", "score": 0.5}
        gap = {"gap_id": "G1", "task_id": "T1"}
        ev1 = _normalize_tavily_result(result, gap)
        ev2 = _normalize_tavily_result(result, gap)
        assert ev1["evidence_id"] == ev2["evidence_id"]

    def test_missing_url_uses_title_hash(self):
        result = {"title": "Test Title", "content": "content", "score": 0.5}
        gap = {"gap_id": "G1", "task_id": "T1"}
        ev = _normalize_tavily_result(result, gap)
        assert ev is not None
        assert ev["evidence_id"].startswith("tavily_G1_")

    def test_malformed_result_returns_none(self):
        assert _normalize_tavily_result(None, {"gap_id": "G1"}) is None
        assert _normalize_tavily_result("string", {"gap_id": "G1"}) is None
        assert _normalize_tavily_result({}, {"gap_id": "G1"}) is None

    def test_no_claims_fabricated(self):
        result = {"title": "T", "url": "https://example.com", "content": "c", "score": 0.5}
        gap = {"gap_id": "G1", "task_id": "T1"}
        ev = _normalize_tavily_result(result, gap)
        assert ev["claims"] == []
        assert ev["expanded_context"]["claims"] == []

    def test_collision_handling(self):
        result = {"title": "T", "url": "https://example.com", "content": "c", "score": 0.5}
        gap = {"gap_id": "G1", "task_id": "T1"}
        seen = set()
        ev1 = _normalize_tavily_result(result, gap, seen)
        seen.add(ev1["evidence_id"])
        ev2 = _normalize_tavily_result(result, gap, seen)
        # Should have different ID due to collision
        assert ev2["evidence_id"] != ev1["evidence_id"]
        assert ev2["evidence_id"].endswith("_G1")

    def test_missing_task_id(self):
        result = {"title": "T", "url": "https://example.com", "content": "c", "score": 0.5}
        gap = {"gap_id": "G1"}
        ev = _normalize_tavily_result(result, gap)
        assert ev["task_ids"] == []

    def test_missing_gap_id(self):
        result = {"title": "T", "url": "https://example.com", "content": "c", "score": 0.5}
        gap = {}
        ev = _normalize_tavily_result(result, gap)
        assert ev["gap_ids"] == ["unknown"]


class TestNormalizeGapResults:
    def test_normalizes_multiple(self):
        search_result = {
            "results": [
                {"title": "R1", "url": "https://a.com", "content": "c1", "score": 0.9},
                {"title": "R2", "url": "https://b.com", "content": "c2", "score": 0.8},
            ]
        }
        gap = {"gap_id": "G1", "task_id": "T1"}
        evs = _normalize_gap_results(gap, search_result)
        assert len(evs) == 2
        assert all(e["retrieval_methods"] == ["tavily"] for e in evs)

    def test_deduplicates_within_gap(self):
        search_result = {
            "results": [
                {"title": "R1", "url": "https://a.com", "content": "c1", "score": 0.9},
                {"title": "R1 dup", "url": "https://a.com", "content": "c1 dup", "score": 0.8},
            ]
        }
        gap = {"gap_id": "G1", "task_id": "T1"}
        evs = _normalize_gap_results(gap, search_result)
        assert len(evs) == 1

    def test_handles_empty_results(self):
        evs = _normalize_gap_results({"gap_id": "G1"}, {"results": []})
        assert evs == []

    def test_handles_missing_results(self):
        evs = _normalize_gap_results({"gap_id": "G1"}, {})
        assert evs == []

    def test_handles_malformed_results(self):
        evs = _normalize_gap_results({"gap_id": "G1"}, {"results": [None, "string", {}]})
        assert evs == []
