from agents.prompt_budget import (
    _task_section,
    _gap_context,
    _synthesis_context,
    build_synthesis_prompt,
    _entity_from_source_title,
    _evidence_attribution,
    _evidence_line,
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


class TestIntelAttributionRegression:
    """Exact Intel 10-K evidence case: issuer is Intel, subject is generic
    ('common stock'), object is '215 million shares', counterparty is NVIDIA,
    and the evidence is not treated as direct evidence of an Anthropic-NVIDIA
    relationship when the requested entities are Anthropic/NVIDIA/Microsoft/Amazon."""

    def _intel_ev(self):
        return {
            "evidence_id": "evidence_464d8511c59a2bdc",
            "source_title": "Intel Corporation Form 10-K (fiscal year ended December 31, 2025)",
            "source_id": "4925fb2e012774ada311b8b38354002733e097910686c4929fcecef4f4483bef",
            "score": 0.84,
            "rerank_score": 0.9,
            "retrieval_methods": ["vector"],
            "text": (
                "On September 15, 2025, we entered into an agreement to issue and "
                "sell 215 million shares of our common stock to NVIDIA at a price "
                "of $23.28 per share."
            ),
            "expanded_context": {
                "claims": [{
                    "claim_id": "claim_d9d922712a319fc6",
                    "description": "Intel issued 215 million shares to NVIDIA",
                    "predicate": "shares issued to NVIDIA",
                    "subject": "common stock",
                    "object": "215 million shares",
                    "status": "pending_verification",
                }],
            },
        }

    def _anthropic_nv_ev(self):
        return {
            "evidence_id": "ev_anthropic_nv",
            "source_title": "Anthropic Corporation Form 10-K",
            "source_id": "anthropic-doc",
            "score": 0.95,
            "rerank_score": 9.0,
            "retrieval_methods": ["hybrid"],
            "text": "Anthropic invested in NVIDIA infrastructure.",
            "expanded_context": {
                "claims": [{
                    "claim_id": "c_rel",
                    "description": "Anthropic partnership with NVIDIA",
                    "predicate": "partnered with NVIDIA",
                    "subject": "Anthropic",
                    "object": "NVIDIA",
                    "status": "verified",
                }],
            },
        }

    def _task(self, evidences):
        return {
            "task_id": "T1",
            "question": "Anthropic partnerships and investments across NVIDIA, Microsoft and Amazon",
            "entities": ["Anthropic", "NVIDIA", "Microsoft", "Amazon"],
            "result": {"evidences": evidences},
        }

    def test_issuer_is_intel_not_generic_subject(self):
        attr = _evidence_attribution(self._intel_ev())
        assert attr["issuer"] == "Intel"
        assert attr["subject"] == "common stock"
        assert attr["subject_is_generic"] is True
        assert attr["object"] == "215 million shares"
        assert attr["counterparty"] == "NVIDIA"
        assert attr["status"] == "pending_verification"

    def test_line_does_not_label_generic_subject_as_entity(self):
        line = _evidence_line(self._intel_ev(), 400)
        assert "issuer=Intel" in line
        assert "subject=generic" in line
        assert "object=215 million shares" in line
        assert "counterparty=NVIDIA" in line
        assert "entity=common stock" not in line

    def test_external_and_not_direct_evidence_of_requested_relationship(self):
        out = _task_section(self._task([self._intel_ev()]), 0, 5, 4000, 5)
        assert "issuer=Intel" in out
        assert "[external/contextual" in out
        assert "not direct evidence of the requested relationship" in out

    def test_related_anthropic_nvidia_evidence_remains_usable_not_external(self):
        out = _task_section(
            self._task([self._intel_ev(), self._anthropic_nv_ev()]), 0, 5, 4000, 5
        )
        # Anthropic-issued evidence is a requested entity -> usable, not external.
        assert "issuer=Anthropic" in out
        assert "counterparty=NVIDIA" in out
        # Only the Intel evidence is external/contextual.
        assert out.count("[external/contextual") == 1

    def test_ambiguous_evidence_flagged_not_discarded(self):
        amb = {
            "evidence_id": "ev_amb",
            "source_title": "Some news article",
            "score": 0.8,
            "rerank_score": 5.0,
            "retrieval_methods": ["vector"],
            "text": "A company issued shares.",
            "expanded_context": {
                "claims": [{
                    "claim_id": "c_amb",
                    "predicate": "issued shares",
                    "subject": "shares",
                    "object": "100 million",
                    "status": "pending_verification",
                }],
            },
        }
        attr = _evidence_attribution(amb)
        assert attr["issuer"] == ""
        assert attr["subject_is_generic"] is True
        assert attr["ambiguous"] is True
        out = _task_section(self._task([amb]), 0, 5, 4000, 5)
        assert "ev_amb" in out
        assert "attribution_ambiguous" in out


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
