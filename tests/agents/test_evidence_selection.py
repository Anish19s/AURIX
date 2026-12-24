from agents.research_orchestrator import _extract_key_findings, _entity_from_source, _score_key


class TestEntityFromSource:
    def test_extracts_company_from_legal_suffix(self):
        assert _entity_from_source("Alphabet Inc. Form 10-K (fiscal year ended December 31, 2025)") == "Alphabet"
        assert _entity_from_source("Microsoft Corporation Form 10-K (fiscal year ended June 30, 2025)") == "Microsoft"
        assert _entity_from_source("Amazon.com, Inc. Form 10-K (fiscal year ended December 31, 2025)") == "Amazon"

    def test_handles_none(self):
        assert _entity_from_source(None) == "unknown"

    def test_handles_empty_string(self):
        assert _entity_from_source("") == "unknown"

    def test_handles_no_legal_suffix(self):
        assert _entity_from_source("AI Index Report 2026") == "AI Index"


class TestScoreKey:
    def test_prefers_rerank_score(self):
        ev = {"rerank_score": 9, "score": 0.5}
        assert _score_key(ev) == 9

    def test_falls_back_to_score(self):
        ev = {"score": 0.85}
        assert _score_key(ev) == 0.85

    def test_returns_minus_one_when_no_scores(self):
        ev = {}
        assert _score_key(ev) == -1.0

    def test_handles_none_values(self):
        ev = {"rerank_score": None, "score": None}
        assert _score_key(ev) == -1.0


class TestExtractKeyFindings:
    def _make_evidence(self, eid, source, score, rerank, text, claims=None):
        expanded = {}
        if claims is not None:
            expanded["claims"] = claims
        return {
            "evidence_id": eid,
            "text": text,
            "source_title": source,
            "score": score,
            "rerank_score": rerank,
            "expanded_context": expanded,
        }

    def _make_task(self, task_id, evidences):
        return {
            "task_id": task_id,
            "result": {"evidences": evidences},
        }

    def test_multi_company_evidence_survives_selection(self):
        """Amazon and Microsoft evidence should survive even when Alphabet has higher scores."""
        alphabet_ev = self._make_evidence(
            "ev_alpha", "Alphabet Inc. Form 10-K (fiscal year ended December 31, 2025)",
            0.85, 9.0, "Alphabet revenue grew 20%",
            [{"claim_id": "c1", "description": "Alphabet revenue grew 20%"}],
        )
        microsoft_ev = self._make_evidence(
            "ev_msft", "Microsoft Corporation Form 10-K (fiscal year ended June 30, 2025)",
            0.84, 8.0, "Microsoft Azure grew 34%",
            [{"claim_id": "c2", "description": "Microsoft Azure grew 34%"}],
        )
        amazon_ev = self._make_evidence(
            "ev_amzn", "Amazon.com, Inc. Form 10-K (fiscal year ended December 31, 2025)",
            0.82, 5.0, "AWS sales increased 20%",
            [{"claim_id": "c3", "description": "AWS sales increased 20%"}],
        )

        results = {
            "completed_tasks": [
                self._make_task("T1", [alphabet_ev, microsoft_ev, amazon_ev]),
            ]
        }

        findings = _extract_key_findings(results, {})
        eids = {f["evidence_ids"][0] for f in findings}
        assert "ev_alpha" in eids, "Alphabet evidence should be present"
        assert "ev_msft" in eids, "Microsoft evidence should be present"
        assert "ev_amzn" in eids, "Amazon evidence should be present"

    def test_lower_scoring_evidence_not_excluded(self):
        """Lower-scoring but relevant entity evidence should not be excluded."""
        high_ev = self._make_evidence(
            "ev_high", "Alphabet Inc. Form 10-K (fiscal year ended December 31, 2025)",
            0.85, 9.0, "High score evidence",
            [{"claim_id": "c1", "description": "High score detail"}],
        )
        low_ev = self._make_evidence(
            "ev_low", "Amazon.com, Inc. Form 10-K (fiscal year ended December 31, 2025)",
            0.70, 3.0, "Low score evidence",
            [{"claim_id": "c2", "description": "Low score detail"}],
        )

        results = {
            "completed_tasks": [
                self._make_task("T1", [high_ev, low_ev]),
            ]
        }

        findings = _extract_key_findings(results, {})
        eids = {f["evidence_ids"][0] for f in findings}
        assert "ev_high" in eids
        assert "ev_low" in eids

    def test_duplicate_evidence_avoided(self):
        """Same evidence_id should not appear twice even if present in multiple tasks."""
        ev = self._make_evidence(
            "ev_dup", "Alphabet Inc. Form 10-K (fiscal year ended December 31, 2025)",
            0.85, 9.0, "Duplicate evidence",
            [{"claim_id": "c1", "description": "Duplicate detail"}],
        )

        results = {
            "completed_tasks": [
                self._make_task("T1", [ev]),
                self._make_task("T2", [ev]),
            ]
        }

        findings = _extract_key_findings(results, {})
        eids = [f["evidence_ids"][0] for f in findings]
        assert eids.count("ev_dup") == 1, "Duplicate evidence should appear only once"

    def test_evidence_ids_preserved(self):
        """Evidence IDs should be preserved in findings."""
        ev = self._make_evidence(
            "ev_id_test", "Test Source Corp. Form 10-K",
            0.85, 9.0, "Test evidence text",
            [{"claim_id": "claim_id_test", "description": "Test claim detail"}],
        )

        results = {
            "completed_tasks": [
                self._make_task("T1", [ev]),
            ]
        }

        findings = _extract_key_findings(results, {})
        assert len(findings) == 1
        assert findings[0]["evidence_ids"] == ["ev_id_test"]
        assert findings[0]["claim_id"] == "claim_id_test"
        assert findings[0]["detail"] == "Test claim detail"

    def test_provenance_preserved(self):
        """Source title and URL should be preserved in findings."""
        expanded = {
            "claims": [{"claim_id": "c1", "description": "Detail"}],
            "sources": [{"source_title": "Test Source", "source_url": "https://example.com/test"}],
        }
        ev = {
            "evidence_id": "ev_prov",
            "text": "Evidence text",
            "source_title": "Test Source",
            "score": 0.85,
            "rerank_score": 9.0,
            "expanded_context": expanded,
        }

        results = {
            "completed_tasks": [
                self._make_task("T1", [ev]),
            ]
        }

        findings = _extract_key_findings(results, {})
        assert len(findings) == 1
        assert findings[0]["source_title"] == "Test Source"
        assert findings[0]["source_url"] == "https://example.com/test"

    def test_empty_inputs(self):
        """Empty inputs should return empty findings."""
        assert _extract_key_findings({}, {}) == []
        assert _extract_key_findings({"completed_tasks": []}, {}) == []
        assert _extract_key_findings(None, None) == []

    def test_missing_metadata_handled(self):
        """Evidence without expanded_context or claims should still produce findings from text."""
        ev = {
            "evidence_id": "ev_no_meta",
            "text": "Evidence text without metadata",
            "source_title": "Unknown Source",
            "score": 0.85,
            "rerank_score": 9.0,
        }

        results = {
            "completed_tasks": [
                self._make_task("T1", [ev]),
            ]
        }

        findings = _extract_key_findings(results, {})
        assert len(findings) == 1
        assert findings[0]["detail"] == "Evidence text without metadata"
        assert findings[0]["claim_id"] == "ev_no_meta"
        # Top-level source_title is preserved as fallback when expanded_context
        # carries no sources.
        assert findings[0]["source_title"] == "Unknown Source"

    def test_missing_detail_skipped(self):
        """Evidence with no detail and no text should be skipped."""
        ev = {
            "evidence_id": "ev_no_detail",
            "text": "",
            "source_title": "Unknown Source",
            "score": 0.85,
            "rerank_score": 9.0,
            "expanded_context": {"claims": []},
        }

        results = {
            "completed_tasks": [
                self._make_task("T1", [ev]),
            ]
        }

        findings = _extract_key_findings(results, {})
        assert len(findings) == 0

    def test_research_again_ingestion(self):
        """Follow-up results under 'final_results' key should be ingested."""
        ev = self._make_evidence(
            "ev_followup", "Followup Source Corp. Form 10-K",
            0.80, 7.0, "Followup evidence text",
            [{"claim_id": "c_f", "description": "Followup claim detail"}],
        )

        followup_results = {
            "final_results": [
                {
                    "gap_id": "G1",
                    "task_id": "T1",
                    "result": {"evidences": [ev]},
                }
            ]
        }

        findings = _extract_key_findings({}, followup_results)
        assert len(findings) == 1
        assert findings[0]["evidence_ids"] == ["ev_followup"]

    def test_cap_at_eight_findings(self):
        """Key findings should be capped at 8 total."""
        evs = []
        for i in range(10):
            ev = self._make_evidence(
                f"ev_{i}", f"Company{i} Inc. Form 10-K",
                0.85 - i * 0.01, 9.0 - i * 0.5, f"Evidence {i} text",
                [{"claim_id": f"c{i}", "description": f"Claim {i} detail"}],
            )
            evs.append(ev)

        results = {
            "completed_tasks": [
                self._make_task("T1", evs),
            ]
        }

        findings = _extract_key_findings(results, {})
        assert len(findings) <= 8

    def test_entity_diversity_within_task(self):
        """Multiple entities within the same task should each get representation."""
        alphabet_ev = self._make_evidence(
            "ev_a1", "Alphabet Inc. Form 10-K (fiscal year ended December 31, 2025)",
            0.86, 9.0, "Alphabet evidence 1",
            [{"claim_id": "c1", "description": "Alphabet detail 1"}],
        )
        alphabet_ev2 = self._make_evidence(
            "ev_a2", "Alphabet Inc. Form 10-K (fiscal year ended December 31, 2025)",
            0.85, 8.5, "Alphabet evidence 2",
            [{"claim_id": "c2", "description": "Alphabet detail 2"}],
        )
        microsoft_ev = self._make_evidence(
            "ev_m1", "Microsoft Corporation Form 10-K (fiscal year ended June 30, 2025)",
            0.84, 8.0, "Microsoft evidence",
            [{"claim_id": "c3", "description": "Microsoft detail"}],
        )

        results = {
            "completed_tasks": [
                self._make_task("T1", [alphabet_ev, alphabet_ev2, microsoft_ev]),
            ]
        }

        findings = _extract_key_findings(results, {})
        eids = {f["evidence_ids"][0] for f in findings}
        # Both Alphabet and Microsoft should be represented despite 2 Alphabet evs
        assert "ev_m1" in eids, "Microsoft evidence should be represented"
        assert "ev_a1" in eids, "Best Alphabet evidence should be represented"
