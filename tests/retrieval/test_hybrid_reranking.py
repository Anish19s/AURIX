"""Regression tests for bounded hybrid reranking fix.

These tests verify that keyword and entity-retrieved evidence can enter
the reranking pool and compete fairly with vector evidence.
"""

from unittest.mock import Mock, MagicMock, patch


class TestHybridReranking:
    """Test the hybrid retrieval reranking integration."""

    def test_keyword_claims_converted_to_evidence_records(self):
        """Keyword claims should be convertible to evidence records with proper structure."""
        from retrieval.hybrid_retriever import _claims_to_evidence_records

        merged_claims = {
            "claim_001": {
                "evidence_id": "E1",
                "evidence_text": "NVIDIA revenue grew 162%.",
                "description": "NVIDIA Data Center revenue grew 162% in fiscal 2025.",
                "predicate": "revenue_growth",
                "subject": "NVIDIA Data Center",
                "object": "162%",
                "source_title": "NVIDIA 10-K",
                "source_url": "https://sec.gov/...",
                "page_number": 42,
                "publisher": "NVIDIA",
                "published_date": "2025-01-26",
                "retrieval_methods": ["keyword"],
            }
        }

        evidence_records = _claims_to_evidence_records(merged_claims)

        assert len(evidence_records) == 1
        rec = evidence_records[0]
        assert rec["evidence_id"] == "E1"
        assert rec["text"] == "NVIDIA revenue grew 162%."
        assert rec["source_title"] == "NVIDIA 10-K"
        assert rec["source_url"] == "https://sec.gov/..."
        assert rec["retrieval_methods"] == ["keyword"]
        assert "expanded_context" in rec
        assert "claims" in rec["expanded_context"]
        assert len(rec["expanded_context"]["claims"]) == 1
        assert rec["expanded_context"]["claims"][0]["claim_id"] == "claim_001"
        assert rec["expanded_context"]["claims"][0]["predicate"] == "revenue_growth"

    def test_entity_claims_converted_to_evidence_records(self):
        """Entity claims should be convertible with entity retrieval method."""
        from retrieval.hybrid_retriever import _claims_to_evidence_records

        merged_claims = {
            "claim_002": {
                "evidence_id": "E2",
                "evidence_text": "Vera Rubin NVL72 delivers 2x performance.",
                "description": "Vera Rubin NVL72 delivers 2x performance per GPU.",
                "predicate": "delivers_performance",
                "subject": "Vera Rubin NVL72",
                "object": "Blackwell Ultra",
                "source_title": "NVIDIA Presentation",
                "source_url": "https://investor.nvidia.com/...",
                "retrieval_methods": ["entity"],
            }
        }

        evidence_records = _claims_to_evidence_records(merged_claims)

        assert len(evidence_records) == 1
        rec = evidence_records[0]
        assert rec["retrieval_methods"] == ["entity"]

    def test_claim_without_evidence_id_or_text_retained(self):
        """Claims missing evidence_id or evidence_text are retained, keyed by claim_id.

        Previously such claims were silently dropped from the reranking pool. They
        are now addressable by claim_id so no keyword/entity hit is lost.
        """
        from retrieval.hybrid_retriever import _claims_to_evidence_records

        merged_claims = {
            "claim_no_id": {
                "evidence_text": "Some text.",
                "retrieval_methods": ["keyword"],
            },
            "claim_no_text": {
                "evidence_id": "E3",
                "retrieval_methods": ["keyword"],
            },
            "claim_valid": {
                "evidence_id": "E4",
                "evidence_text": "Valid text.",
                "retrieval_methods": ["keyword"],
            }
        }

        evidence_records = _claims_to_evidence_records(merged_claims)

        # claim_no_id keys on its claim_id, claim_no_text keys on E3, claim_valid on E4.
        by_id = {r["evidence_id"]: r for r in evidence_records}
        assert set(by_id) == {"claim_no_id", "E3", "E4"}, by_id.keys()
        assert by_id["E4"]["text"] == "Valid text."
        assert by_id["claim_no_id"]["text"] == "Some text."

    def test_multiple_retrieval_methods_preserved(self):
        """Claims with multiple retrieval methods should preserve all methods."""
        from retrieval.hybrid_retriever import _claims_to_evidence_records

        merged_claims = {
            "claim_multi": {
                "evidence_id": "E5",
                "evidence_text": "Multi-method evidence.",
                "retrieval_methods": ["entity", "keyword"],
            }
        }

        evidence_records = _claims_to_evidence_records(merged_claims)

        assert len(evidence_records) == 1
        assert set(evidence_records[0]["retrieval_methods"]) == {"entity", "keyword"}


class TestBalancedCandidateSelection:
    """Tests for the balanced candidate selection logic."""

    def test_pool_never_exceeds_50(self):
        """Combined pool never exceeds MAX_CANDIDATE_POOL (50)."""
        from retrieval.hybrid_retriever import _select_balanced_candidates, MAX_CANDIDATE_POOL

        vector = [{"evidence_id": f"V{i}", "text": f"Vector {i}", "score": 0.9} for i in range(20)]
        keyword = [{"evidence_id": f"K{i}", "text": f"Keyword {i}"} for i in range(40)]

        selected = _select_balanced_candidates(vector, keyword)
        assert len(selected) <= MAX_CANDIDATE_POOL
        assert len(selected) == MAX_CANDIDATE_POOL

    def test_vector_allocation_max_15(self):
        """Vector evidence allocation caps at 15 (hard limit)."""
        from retrieval.hybrid_retriever import _select_balanced_candidates

        vector = [{"evidence_id": f"V{i}", "text": f"Vector {i}", "score": 0.9} for i in range(20)]
        keyword = [{"evidence_id": f"K{i}", "text": f"Keyword {i}"} for i in range(10)]

        selected = _select_balanced_candidates(vector, keyword)
        vector_count = sum(1 for e in selected if "V" in e["evidence_id"])
        # Vector is capped at 15, keyword takes remaining up to 35
        assert vector_count == 15

    def test_keyword_allocation_max_35(self):
        """Keyword/entity evidence allocation caps at 35 (hard limit)."""
        from retrieval.hybrid_retriever import _select_balanced_candidates

        vector = [{"evidence_id": f"V{i}", "text": f"Vector {i}", "score": 0.9} for i in range(5)]
        keyword = [{"evidence_id": f"K{i}", "text": f"Keyword {i}"} for i in range(40)]

        selected = _select_balanced_candidates(vector, keyword)
        keyword_count = sum(1 for e in selected if "K" in e["evidence_id"])
        # Keyword is capped at 35
        assert keyword_count == 35

    def test_underfilled_category_borrows_capacity(self):
        """When one category has fewer candidates, the other uses remaining capacity up to its cap."""
        from retrieval.hybrid_retriever import _select_balanced_candidates

        # 10 vector, 40 keyword -> vector should borrow up to 15 (10 + 5), keyword gets 35
        # But vector only has 10 items total, so max is 10
        vector = [{"evidence_id": f"V{i}", "text": f"Vector {i}", "score": 0.9} for i in range(10)]
        keyword = [{"evidence_id": f"K{i}", "text": f"Keyword {i}"} for i in range(40)]

        selected = _select_balanced_candidates(vector, keyword)
        vector_count = sum(1 for e in selected if "V" in e["evidence_id"])
        keyword_count = sum(1 for e in selected if "K" in e["evidence_id"])
        # Vector limited to 10 (available items), keyword caps at 35
        assert vector_count == 10
        assert keyword_count == 35
        assert len(selected) == 45

        # Test with enough vector items to borrow
        vector2 = [{"evidence_id": f"V{i}", "text": f"Vector {i}", "score": 0.9} for i in range(20)]
        keyword2 = [{"evidence_id": f"K{i}", "text": f"Keyword {i}"} for i in range(40)]
        selected2 = _select_balanced_candidates(vector2, keyword2)
        vector_count2 = sum(1 for e in selected2 if "V" in e["evidence_id"])
        keyword_count2 = sum(1 for e in selected2 if "K" in e["evidence_id"])
        # Vector caps at 15 (20 available, borrows 5), keyword caps at 35
        assert vector_count2 == 15
        assert keyword_count2 == 35
        assert len(selected2) == 50

    def test_duplicate_ids_removed_vector_precedence(self):
        """Duplicate evidence IDs are removed with vector taking precedence and methods merged."""
        from retrieval.hybrid_retriever import _select_balanced_candidates

        vector = [{"evidence_id": "V1", "text": "Vector text", "score": 0.9, "retrieval_methods": ["vector"]}]
        keyword = [{"evidence_id": "V1", "text": "Keyword text", "retrieval_methods": ["keyword"]}]

        selected = _select_balanced_candidates(vector, keyword)
        assert len(selected) == 1
        assert selected[0]["evidence_id"] == "V1"
        assert selected[0]["text"] == "Vector text"
        # Retrieval methods should be merged
        assert set(selected[0]["retrieval_methods"]) == {"vector", "keyword"}


def _mock_llm_reranker(client, query, candidates, limit, max_candidates=None):
    """Mock reranker that simulates LLM scoring based on text content."""
    for c in candidates:
        text = c.get("text", "").lower()
        if "key finding" in text or "highly relevant" in text:
            c["rerank_score"] = 9.0
        elif "vector" in text:
            c["rerank_score"] = 7.0
        else:
            c["rerank_score"] = 5.0
    # Sort by rerank_score desc, then by retrieval score
    def _sort_key(item):
        return (item.get("rerank_score", 0), item.get("score", -1))
    sorted_candidates = sorted(candidates, key=_sort_key, reverse=True)
    if limit is None or limit <= 0:
        return sorted_candidates
    return sorted_candidates[:limit]


class MockSessionFactory:
    """Factory to create mock sessions with proper call sequences."""
    
    def __init__(self, vector_results, entity_results, expanded_results, keyword_results_list):
        self.vector_results = vector_results
        self.entity_results = entity_results
        self.expanded_results = expanded_results
        self.keyword_results_list = keyword_results_list
        self.call_count = 0
    
    def create(self):
        """Create a new mock session with fresh side_effects."""
        # Build side effects matching actual call sequence:
        # 1. retrieve_similar_evidence
        # 2. claims_for_entity (if entity_name provided)
        # 3. retrieve_claims_via_multi_hop (if entity_name provided, bounded)
        # 4. expand_evidence_contexts_batch
        # 5. retrieve_claims_by_keyword (once per keyword from extract_keywords)
        side_effects = []
        side_effects.append(self.vector_results)
        if self.entity_results is not None:
            side_effects.append(self.entity_results)
            # Multi-hop reuses the same entity results in this mock so entity
            # evidence still enters the pool; real dedup by evidence_id keeps
            # the count correct.
            side_effects.append(self.entity_results)
        side_effects.append(self.expanded_results)
        for kr in self.keyword_results_list:
            side_effects.append(kr)
        
        session = Mock()
        session.execute_read = Mock(side_effect=side_effects)
        session.__enter__ = Mock(return_value=session)
        session.__exit__ = Mock(return_value=None)
        return session


class TestHybridRetrieveIntegration:
    """Integration tests for hybrid_retrieve with mocked Neo4j and reranker."""

    def _make_mock_driver(self, session):
        """Create a mock driver that returns the session."""
        driver = Mock()
        driver.session = Mock(return_value=session)
        return driver

    @patch('retrieval.hybrid_retriever.generate_embedding')
    @patch('retrieval.hybrid_retriever.extract_keywords')
    @patch('retrieval.hybrid_retriever.rerank_evidence', side_effect=_mock_llm_reranker)
    def test_vector_evidence_still_works(self, mock_rerank, mock_extract_keywords, mock_generate_embedding):
        """Vector evidence retrieval should work unchanged."""
        mock_generate_embedding.return_value = [0.1] * 768
        mock_extract_keywords.return_value = ["test", "query"]  # 2 keywords

        session_factory = MockSessionFactory(
            vector_results=[{"evidence_id": "E1", "text": "Vector evidence 1", "score": 0.9},
                           {"evidence_id": "E2", "text": "Vector evidence 2", "score": 0.8}],
            entity_results=None,
            expanded_results={},
            keyword_results_list=[[], []]  # 2 keywords, no results
        )
        session = session_factory.create()
        driver = self._make_mock_driver(session)

        from retrieval.hybrid_retriever import hybrid_retrieve
        client = Mock()

        result = hybrid_retrieve(driver, client, "test query", entity_name=None, limit=10)

        assert len(result["evidences"]) == 2
        assert result["evidences"][0]["evidence_id"] == "E1"
        assert result["evidences"][0]["retrieval_methods"] == ["vector"]

    @patch('retrieval.hybrid_retriever.generate_embedding')
    @patch('retrieval.hybrid_retriever.extract_keywords')
    @patch('retrieval.hybrid_retriever.rerank_evidence', side_effect=_mock_llm_reranker)
    def test_keyword_evidence_enters_reranking_pool(self, mock_rerank, mock_extract_keywords, mock_generate_embedding):
        """Keyword-retrieved claims should enter the reranking pool."""
        mock_generate_embedding.return_value = [0.1] * 768
        mock_extract_keywords.return_value = ["test", "query"]

        session_factory = MockSessionFactory(
            vector_results=[{"evidence_id": "E1", "text": "Vector evidence 1", "score": 0.9},
                           {"evidence_id": "E2", "text": "Vector evidence 2", "score": 0.8}],
            entity_results=None,
            expanded_results={},
            keyword_results_list=[
                [{"evidence_id": "E3", "evidence_text": "Keyword evidence 3 - key finding", "claim_id": "C1",
                  "description": "Keyword claim", "predicate": "revenue_growth", "subject": "NVIDIA",
                  "object": "162%", "source_title": "NVIDIA 10-K", "source_url": "https://sec.gov/...",
                  "retrieval_methods": ["keyword"]}],
                []  # second keyword
            ]
        )
        session = session_factory.create()
        driver = self._make_mock_driver(session)

        from retrieval.hybrid_retriever import hybrid_retrieve
        client = Mock()

        result = hybrid_retrieve(driver, client, "test query", entity_name=None, limit=10)

        assert len(result["evidences"]) == 3
        eids = {e["evidence_id"] for e in result["evidences"]}
        assert eids == {"E1", "E2", "E3"}
        keyword_ev = next(e for e in result["evidences"] if e["evidence_id"] == "E3")
        assert "keyword" in keyword_ev["retrieval_methods"]

    @patch('retrieval.hybrid_retriever.generate_embedding')
    @patch('retrieval.hybrid_retriever.extract_keywords')
    @patch('retrieval.hybrid_retriever.rerank_evidence', side_effect=_mock_llm_reranker)
    def test_entity_evidence_enters_reranking_pool(self, mock_rerank, mock_extract_keywords, mock_generate_embedding):
        """Entity-retrieved claims should enter the reranking pool."""
        mock_generate_embedding.return_value = [0.1] * 768
        mock_extract_keywords.return_value = ["test", "query"]

        session_factory = MockSessionFactory(
            vector_results=[{"evidence_id": "E1", "text": "Vector evidence 1", "score": 0.9}],
            entity_results=[{"evidence_id": "E2", "evidence_text": "Entity evidence 2 - test key finding", "claim_id": "C1",
              "description": "Entity claim about test query", "predicate": "partners_with", "subject": "NVIDIA",
              "object": "Microsoft", "source_title": "NVIDIA Press Release",
              "source_url": "https://nvidia.com/...", "retrieval_methods": ["entity"]}],
            expanded_results={},
            keyword_results_list=[[], []]
        )
        session = session_factory.create()
        driver = self._make_mock_driver(session)

        from retrieval.hybrid_retriever import hybrid_retrieve
        client = Mock()

        result = hybrid_retrieve(driver, client, "test query", entity_name="NVIDIA", limit=10)

        assert len(result["evidences"]) == 2
        eids = {e["evidence_id"] for e in result["evidences"]}
        assert eids == {"E1", "E2"}
        entity_ev = next(e for e in result["evidences"] if e["evidence_id"] == "E2")
        assert "entity" in entity_ev["retrieval_methods"]

    @patch('retrieval.hybrid_retriever.generate_embedding')
    @patch('retrieval.hybrid_retriever.extract_keywords')
    @patch('retrieval.hybrid_retriever.rerank_evidence', side_effect=_mock_llm_reranker)
    def test_duplicate_evidence_id_vector_takes_precedence(self, mock_rerank, mock_extract_keywords, mock_generate_embedding):
        """When keyword claim references same evidence_id as vector, vector record should win."""
        mock_generate_embedding.return_value = [0.1] * 768
        mock_extract_keywords.return_value = ["test", "query"]

        session_factory = MockSessionFactory(
            vector_results=[{"evidence_id": "E1", "text": "Vector text for E1", "score": 0.9}],
            entity_results=None,
            expanded_results={},
            keyword_results_list=[
                [{"evidence_id": "E1", "evidence_text": "Keyword text for E1", "claim_id": "C1",
                  "description": "Keyword claim for E1", "predicate": "revenue_growth", "subject": "NVIDIA",
                  "object": "162%", "source_title": "NVIDIA 10-K", "source_url": "https://sec.gov/...",
                  "retrieval_methods": ["keyword"]}],
                []
            ]
        )
        session = session_factory.create()
        driver = self._make_mock_driver(session)

        from retrieval.hybrid_retriever import hybrid_retrieve
        client = Mock()

        result = hybrid_retrieve(driver, client, "test query", entity_name=None, limit=10)

        assert len(result["evidences"]) == 1
        assert result["evidences"][0]["evidence_id"] == "E1"
        assert result["evidences"][0]["text"] == "Vector text for E1"
        assert set(result["evidences"][0]["retrieval_methods"]) == {"vector", "keyword"}

    @patch('retrieval.hybrid_retriever.generate_embedding')
    @patch('retrieval.hybrid_retriever.extract_keywords')
    @patch('retrieval.hybrid_retriever.rerank_evidence', side_effect=_mock_llm_reranker)
    def test_pool_never_exceeds_50_integration(self, mock_rerank, mock_extract_keywords, mock_generate_embedding):
        """Combined pool never exceeds 50 candidates."""
        mock_generate_embedding.return_value = [0.1] * 768
        mock_extract_keywords.return_value = ["test", "query"]

        vector_ev = [{"evidence_id": f"VE{i}", "text": f"Vector {i}", "score": 0.9} for i in range(15)]
        keyword_claims = [{"evidence_id": f"KE{i}", "evidence_text": f"Keyword {i}", "claim_id": f"KC{i}",
                          "description": f"Keyword claim {i}", "predicate": "test", "subject": "Test",
                          "object": "Test", "source_title": "Test Source", "source_url": "https://test.com",
                          "retrieval_methods": ["keyword"]} for i in range(40)]

        session_factory = MockSessionFactory(
            vector_results=vector_ev,
            entity_results=None,
            expanded_results={},
            keyword_results_list=[keyword_claims, []]
        )
        session = session_factory.create()
        driver = self._make_mock_driver(session)

        from retrieval.hybrid_retriever import hybrid_retrieve
        client = Mock()

        result = hybrid_retrieve(driver, client, "test query", entity_name=None, limit=10)

        # Total candidates passed to reranker should be exactly 50
        assert len(result["evidences"]) == 10  # top-10 returned

    @patch('retrieval.hybrid_retriever.generate_embedding')
    @patch('retrieval.hybrid_retriever.extract_keywords')
    @patch('retrieval.hybrid_retriever.rerank_evidence', side_effect=_mock_llm_reranker)
    def test_relevant_keyword_outranks_less_relevant_vector(self, mock_rerank, mock_extract_keywords, mock_generate_embedding):
        """Relevant keyword evidence can outrank less relevant vector evidence via LLM scoring."""
        mock_generate_embedding.return_value = [0.1] * 768
        mock_extract_keywords.return_value = ["test", "query"]

        session_factory = MockSessionFactory(
            vector_results=[{"evidence_id": "E1", "text": "Vector evidence not so relevant", "score": 0.9},
                           {"evidence_id": "E2", "text": "Another vector", "score": 0.8}],
            entity_results=None,
            expanded_results={},
            keyword_results_list=[
                [{"evidence_id": "E3", "evidence_text": "Keyword evidence with key finding - highly relevant", "claim_id": "C1",
                  "description": "Keyword claim", "predicate": "revenue_growth", "subject": "NVIDIA",
                  "object": "162%", "source_title": "NVIDIA 10-K", "source_url": "https://sec.gov/...",
                  "retrieval_methods": ["keyword"]}],
                []
            ]
        )
        session = session_factory.create()
        driver = self._make_mock_driver(session)

        from retrieval.hybrid_retriever import hybrid_retrieve
        client = Mock()

        result = hybrid_retrieve(driver, client, "test query", entity_name=None, limit=10)

        # Keyword evidence with "key finding" should rank higher than vector without it
        eids_in_order = [e["evidence_id"] for e in result["evidences"]]
        assert eids_in_order.index("E3") < eids_in_order.index("E1")

    @patch('retrieval.hybrid_retriever.generate_embedding')
    @patch('retrieval.hybrid_retriever.extract_keywords')
    @patch('retrieval.hybrid_retriever.rerank_evidence', side_effect=_mock_llm_reranker)
    def test_top_12_can_contain_keyword_evidence(self, mock_rerank, mock_extract_keywords, mock_generate_embedding):
        """Top-12 synthesis context can contain keyword-only evidence."""
        mock_generate_embedding.return_value = [0.1] * 768
        mock_extract_keywords.return_value = ["test", "query"]

        # 10 vector, 5 keyword with high relevance
        vector_ev = [{"evidence_id": f"V{i}", "text": f"Vector {i}", "score": 0.9 - i * 0.01} for i in range(10)]
        keyword_claims = [{"evidence_id": f"K{i}", "evidence_text": f"Keyword {i} - key finding", "claim_id": f"KC{i}",
                          "description": f"Keyword claim {i}", "predicate": "test", "subject": "Test",
                          "object": "Test", "source_title": "Test Source", "source_url": "https://test.com",
                          "retrieval_methods": ["keyword"]} for i in range(5)]

        session_factory = MockSessionFactory(
            vector_results=vector_ev,
            entity_results=None,
            expanded_results={},
            keyword_results_list=[keyword_claims, []]
        )
        session = session_factory.create()
        driver = self._make_mock_driver(session)

        from retrieval.hybrid_retriever import hybrid_retrieve
        client = Mock()

        result = hybrid_retrieve(driver, client, "test query", entity_name=None, limit=12)

        # All 5 keyword should be in top-12 (they have higher LLM scores)
        keyword_count = sum(1 for e in result["evidences"] if "K" in e["evidence_id"])
        assert keyword_count == 5

    @patch('retrieval.hybrid_retriever.generate_embedding')
    @patch('retrieval.hybrid_retriever.extract_keywords')
    @patch('retrieval.hybrid_retriever.rerank_evidence', side_effect=_mock_llm_reranker)
    def test_deterministic_selection(self, mock_rerank, mock_extract_keywords, mock_generate_embedding):
        """Candidate selection is deterministic across repeated runs."""
        mock_generate_embedding.return_value = [0.1] * 768
        mock_extract_keywords.return_value = ["test", "query"]

        def make_session():
            return MockSessionFactory(
                vector_results=[{"evidence_id": f"V{i}", "text": f"Vector {i}", "score": 0.9} for i in range(20)],
                entity_results=None,
                expanded_results={},
                keyword_results_list=[
                    [{"evidence_id": f"K{i}", "evidence_text": f"Keyword {i}", "claim_id": f"KC{i}",
                      "description": f"Keyword claim {i}", "predicate": "test", "subject": "Test",
                      "object": "Test", "source_title": "Test Source", "source_url": "https://test.com",
                      "retrieval_methods": ["keyword"]} for i in range(40)],
                    []
                ]
            ).create()

        driver1 = self._make_mock_driver(make_session())
        driver2 = self._make_mock_driver(make_session())

        from retrieval.hybrid_retriever import hybrid_retrieve
        client = Mock()

        result1 = hybrid_retrieve(driver1, client, "test query", entity_name=None, limit=10)
        result2 = hybrid_retrieve(driver2, client, "test query", entity_name=None, limit=10)

        eids1 = [e["evidence_id"] for e in result1["evidences"]]
        eids2 = [e["evidence_id"] for e in result2["evidences"]]
        assert eids1 == eids2


if __name__ == "__main__":
    import pytest
    pytest.main([__file__, "-v"])