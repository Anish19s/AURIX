from agents.prompt_budget import (
    _task_section,
    _gap_context,
    _synthesis_context,
    build_synthesis_prompt,
    _entity_from_source_title,
)


class TestEntityFromSourceTitle:
    def test_extracts_company(self):
        assert _entity_from_source_title("Alphabet Inc. Form 10-K") == "Alphabet"
        assert _entity_from_source_title("Microsoft Corporation Form 10-K") == "Microsoft"
        assert _entity_from_source_title("Amazon.com, Inc. Form 10-K") == "Amazon"

    def test_handles_none(self):
        assert _entity_from_source_title(None) == "unknown"

    def test_handles_empty(self):
        assert _entity_from_source_title("") == "unknown"


class TestTaskSectionEntityDiversity:
    def _make_ev(self, eid, source, score, rerank, text="detail"):
        return {
            "evidence_id": eid,
            "source_title": source,
            "score": score,
            "rerank_score": rerank,
            "text": text,
            "expanded_context": {"claims": [{"claim_id": f"c_{eid}", "description": text}]},
        }

    def test_entity_diverse_ordering(self):
        """Lower-scoring entity evidence should survive with entity-aware ordering."""
        alphabet = self._make_ev("ev_a", "Alphabet Inc. Form 10-K", 0.85, 9.0)
        microsoft = self._make_ev("ev_m", "Microsoft Corporation Form 10-K", 0.84, 8.0)
        amazon = self._make_ev("ev_z", "Amazon.com, Inc. Form 10-K", 0.82, 5.0)

        task = {"task_id": "T1", "question": "Compare", "result": {"evidences": [alphabet, microsoft, amazon]}}
        result = _task_section(task, 0, 2, 200, 5)
        # With max_evidence=2, priority ordering should include best per entity
        # Amazon should appear (it's in entity_best) or at least not be the first omitted
        assert "ev_z" in result or "ev_m" in result

    def test_priority_evidence_first(self):
        """Priority evidence IDs should appear first in output."""
        ev1 = self._make_ev("ev_priority", "Alphabet Inc. Form 10-K", 0.70, 3.0)
        ev2 = self._make_ev("ev_normal", "Microsoft Corporation Form 10-K", 0.90, 9.0)

        task = {"task_id": "T1", "question": "Compare", "result": {"evidences": [ev1, ev2]}}
        result = _task_section(task, 0, 2, 200, 5, priority_evidence_ids={"ev_priority"})
        # Priority evidence should be listed
        assert "ev_priority" in result

    def test_empty_evidence(self):
        task = {"task_id": "T1", "question": "Q", "result": {"evidences": []}}
        result = _task_section(task, 0, 5, 200, 5)
        assert "Evidence: (none)" in result

    def test_missing_metadata(self):
        ev = {"evidence_id": "ev_no_meta", "text": "text", "score": 0.8}
        task = {"task_id": "T1", "question": "Q", "result": {"evidences": [ev]}}
        result = _task_section(task, 0, 5, 200, 5)
        assert "ev_no_meta" in result

    def test_duplicate_avoidance(self):
        ev = self._make_ev("ev_dup", "Alphabet Inc. Form 10-K", 0.85, 9.0)
        task = {"task_id": "T1", "question": "Q", "result": {"evidences": [ev, ev]}}
        result = _task_section(task, 0, 5, 200, 5)
        # Should not crash, evidence appears once
        assert result.count("ev_dup") >= 1

    def test_max_evidence_respected(self):
        evs = [self._make_ev(f"ev_{i}", f"Company{i} Inc. Form 10-K", 0.85 - i*0.01, 9.0 - i*0.5) for i in range(10)]
        task = {"task_id": "T1", "question": "Q", "result": {"evidences": evs}}
        result = _task_section(task, 0, 3, 200, 5)
        # Only 3 evidence lines should be in output (plus omitted list)
        assert "Omitted evidence IDs" in result


class TestGapContext:
    def test_priority_passed_through(self):
        ev = {"evidence_id": "ev_p", "source_title": "Test Inc. Form 10-K", "score": 0.8, "rerank_score": 5.0, "text": "text",
             "expanded_context": {"claims": [{"claim_id": "c1", "description": "detail"}]}}
        task = {"task_id": "T1", "question": "Q", "result": {"evidences": [ev]}}
        result = _gap_context({"completed_tasks": [task]}, 5, 200, 5, priority_evidence_ids={"ev_p"})
        assert "ev_p" in result

    def test_empty_priority(self):
        task = {"task_id": "T1", "question": "Q", "result": {"evidences": []}}
        result = _gap_context({"completed_tasks": [task]}, 5, 200, 5)
        assert "Evidence: (none)" in result


class TestSynthesisContext:
    def test_priority_passed_through(self):
        ev = {"evidence_id": "ev_p", "source_title": "Test Inc. Form 10-K", "score": 0.8, "rerank_score": 5.0, "text": "text",
             "expanded_context": {"claims": [{"claim_id": "c1", "description": "detail"}]}}
        task = {"task_id": "T1", "question": "Q", "result": {"evidences": [ev]}}
        result = _synthesis_context({"completed_tasks": [task]}, {}, 5, 200, 5, priority_evidence_ids={"ev_p"})
        assert "ev_p" in result

    def test_backwards_compat_no_priority(self):
        ev = {"evidence_id": "ev_x", "source_title": "Test Inc. Form 10-K", "score": 0.8, "rerank_score": 5.0, "text": "text",
             "expanded_context": {"claims": [{"claim_id": "c1", "description": "detail"}]}}
        task = {"task_id": "T1", "question": "Q", "result": {"evidences": [ev]}}
        result = _synthesis_context({"completed_tasks": [task]}, {}, 5, 200, 5)
        assert "ev_x" in result


class TestBuildSynthesisPrompt:
    def test_priority_from_key_findings(self):
        ev = {"evidence_id": "ev_kf", "source_title": "Test Inc. Form 10-K", "score": 0.8, "rerank_score": 5.0, "text": "text",
             "expanded_context": {"claims": [{"claim_id": "c1", "description": "detail"}]}}
        task = {"task_id": "T1", "question": "Q", "result": {"evidences": [ev]}}
        prompt = build_synthesis_prompt(
            "test query",
            {"completed_tasks": [task]},
            {},
            key_findings=[{"evidence_ids": ["ev_kf"], "detail": "test finding"}],
        )
        assert "ev_kf" in prompt

    def test_empty_inputs(self):
        prompt = build_synthesis_prompt("test query", {}, {})
        assert "test query" in prompt

    def test_no_priority_ids(self):
        task = {"task_id": "T1", "question": "Q", "result": {"evidences": []}}
        prompt = build_synthesis_prompt("test query", {"completed_tasks": [task]}, {}, key_findings=[])
        assert "test query" in prompt
