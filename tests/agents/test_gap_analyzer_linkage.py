import json
from agents.gap_analyzer import _resolve_gap_associations, analyze_research_gaps
from unittest.mock import patch


class TestResolveGapAssociations:
    def test_valid_associations_preserved(self):
        gaps = [{"gap_id": "G1", "req_id": "R1", "task_id": "T1", "research_question": "q", "missing_area": "m"}]
        reqs = [{"req_id": "R1", "description": "Revenue growth"}]
        tasks = [{"task_id": "T1", "question": "Revenue question"}]
        result = _resolve_gap_associations(gaps, reqs, tasks)
        assert result[0]["req_id"] == "R1"
        assert result[0]["task_id"] == "T1"

    def test_invalid_req_id_cleared_and_resolved(self):
        gaps = [{"gap_id": "G1", "req_id": "R99", "task_id": "T1", "research_question": "Amazon AI strategy comparison", "missing_area": "Amazon AI"}]
        reqs = [{"req_id": "R4", "description": "AI strategy and investments comparison", "category": "comparative"}]
        tasks = [{"task_id": "T4", "question": "How do Alphabet AI strategy compare to Microsoft and Amazon"}]
        result = _resolve_gap_associations(gaps, reqs, tasks)
        assert result[0]["req_id"] == "R4"  # resolved via keyword match
        assert result[0]["task_id"] == "T4"

    def test_missing_req_id_resolved(self):
        gaps = [{"gap_id": "G1", "task_id": "T4", "research_question": "Amazon AI strategy comparison", "missing_area": "Amazon AI"}]
        reqs = [{"req_id": "R4", "description": "AI strategy and investments comparison"}]
        tasks = [{"task_id": "T4", "question": "AI strategy comparison"}]
        result = _resolve_gap_associations(gaps, reqs, tasks)
        assert result[0]["req_id"] == "R4"

    def test_uncertain_association_left_null(self):
        gaps = [{"gap_id": "G1", "research_question": "xyz abc", "missing_area": "xyz"}]
        reqs = [{"req_id": "R1", "description": "Revenue growth financial"}]
        tasks = [{"task_id": "T1", "question": "Revenue question"}]
        result = _resolve_gap_associations(gaps, reqs, tasks)
        assert result[0].get("req_id") is None
        assert result[0].get("task_id") is None

    def test_empty_gaps(self):
        result = _resolve_gap_associations([], [{"req_id": "R1", "description": "x"}], [{"task_id": "T1", "question": "y"}])
        assert result == []

    def test_malformed_gap_skipped(self):
        gaps = [None, "string", {"gap_id": "G1", "research_question": "q"}]
        result = _resolve_gap_associations(gaps, [], [])
        assert len(result) == 1

    def test_gap_id_assigned_if_missing(self):
        gaps = [{"research_question": "q", "missing_area": "m"}]
        result = _resolve_gap_associations(gaps, [], [])
        assert result[0]["gap_id"] == "G1"

    def test_research_question_assigned_if_missing(self):
        gaps = [{"gap_id": "G1", "missing_area": "missing area text"}]
        result = _resolve_gap_associations(gaps, [], [])
        assert result[0]["research_question"] == "missing area text"


class TestAnalyzeResearchGaps:
    @patch("agents.gap_analyzer.generate_content_with_failover")
    def test_handles_invalid_json(self, mock_gen):
        mock_gen.return_value.text = "not json"
        result = analyze_research_gaps(None, "query", {"completed_tasks": []})
        assert result == {"gaps": []}

    @patch("agents.gap_analyzer.generate_content_with_failover")
    def test_handles_non_dict_response(self, mock_gen):
        mock_gen.return_value.text = '"just a string"'
        result = analyze_research_gaps(None, "query", {"completed_tasks": []})
        assert result == {"gaps": []}

    @patch("agents.gap_analyzer.generate_content_with_failover")
    def test_handles_missing_gaps_key(self, mock_gen):
        mock_gen.return_value.text = '{"foo": "bar"}'
        result = analyze_research_gaps(None, "query", {"completed_tasks": []})
        assert result == {"gaps": []}

    @patch("agents.gap_analyzer.generate_content_with_failover")
    def test_resolves_associations(self, mock_gen):
        mock_gen.return_value.text = json.dumps({
            "gaps": [{"gap_id": "G1", "research_question": "Amazon AI strategy comparison", "missing_area": "Amazon AI"}]
        })
        result = analyze_research_gaps(
            None, "query",
            {"completed_tasks": [{"task_id": "T4", "question": "AI strategy comparison", "result": {}}]},
            requirements=[{"req_id": "R4", "description": "AI strategy and investments comparison"}],
        )
        assert result["gaps"][0]["req_id"] == "R4"
        assert result["gaps"][0]["task_id"] == "T4"
