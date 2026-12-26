"""Regression tests for Stage 3I multi-entity retrieval and bounded multi-hop retrieval.

Covers:
- Multiple entities in one task retrieve evidence for every entity (not only entities[0]).
- Evidence deduplication across entities by evidence_id.
- Entity diversity preserved during candidate selection / reranking pool.
- Valid bounded multi-hop paths (company -> product -> claim -> evidence).
- Invalid relationship exclusion (MADE, INTO, HEADQUATERED_IN, WORKS_FOR).
- Bounded traversal (max hops and max results caps).
- Evidence reaching the synthesis prompt with IDs and provenance intact.
"""
from unittest.mock import MagicMock, patch

from retrieval.graph_retriever import VALID_MULTI_HOP_RELS
from retrieval.hybrid_retriever import (
    MAX_MULTI_HOP_HOPS,
    MAX_MULTI_HOP_RESULTS,
    _dedupe_claims_by_evidence,
    _select_entity_diverse_candidates,
    hybrid_retrieve,
)
from retrieval.reranker import rerank_evidence


# ---------------------------------------------------------------------------
# Multi-entity retrieval: every entity is searched, deduped by evidence_id
# ---------------------------------------------------------------------------


@patch("retrieval.hybrid_retriever.generate_embedding", return_value=[0.1, 0.2, 0.3])
@patch("retrieval.hybrid_retriever.extract_keywords", return_value=["ai"])
@patch("retrieval.hybrid_retriever.rerank_evidence", side_effect=lambda c, q, ev, limit: ev[:limit])
def test_multi_entity_retrieves_every_entity(mock_rerank, mock_kw, mock_emb):
    """A task with entities=[NVIDIA, AMD] retrieves for BOTH entities."""
    driver = MagicMock()
    session = driver.session.return_value.__enter__.return_value

    entity_claims = [
        {
            "claim_id": "C1",
            "evidence_id": "E1",
            "description": "NVIDIA AI revenue",
            "predicate": "revenue_growth",
            "subject": "NVIDIA",
            "object": "162%",
            "entity_names": ["NVIDIA"],
        },
        {
            "claim_id": "C2",
            "evidence_id": "E2",
            "description": "AMD AI market share",
            "predicate": "market_share",
            "subject": "AMD",
            "object": "18%",
            "entity_names": ["AMD"],
        },
    ]

    session.execute_read.side_effect = [
        [{"evidence_id": "E1", "text": "vector ev", "score": 0.9}],   # vector
        entity_claims,                                               # multi-entity
        [],                                                          # multi-hop
        {},                                                          # expanded
        [],                                                          # keyword 1
    ]

    result = hybrid_retrieve(
        driver, MagicMock(), "NVIDIA and AMD AI revenue", entity_names=["NVIDIA", "AMD"]
    )

    # Both entities' evidence should be present.
    claim_ids = {c["claim_id"] for c in result["claims"].values()}
    assert claim_ids == {"C1", "C2"}, claim_ids

    # C1 should be attributed to NVIDIA; C2 to AMD.
    c1 = result["claims"]["C1"]
    assert "NVIDIA" in c1.get("entity_names", [])
    c2 = result["claims"]["C2"]
    assert "AMD" in c2.get("entity_names", [])

    assert mock_rerank.called


@patch("retrieval.hybrid_retriever.generate_embedding", return_value=[0.1, 0.2, 0.3])
@patch("retrieval.hybrid_retriever.extract_keywords", return_value=["ai"])
@patch("retrieval.hybrid_retriever.rerank_evidence", side_effect=lambda c, q, ev, limit: ev[:limit])
def test_evidence_dedup_across_entities(mock_rerank, mock_kw, mock_emb):
    """The same evidence reachable from two entities is merged into one record with unioned entity_names."""
    driver = MagicMock()
    session = driver.session.return_value.__enter__.return_value

    # E1 reachable from both NVIDIA and AMD (multi-hop / direct overlap).
    multi_entity_claims = [
        {"claim_id": "C1", "evidence_id": "E1", "description": "shared AI claim", "entity_names": ["NVIDIA"]},
        {"claim_id": "C2", "evidence_id": "E1", "description": "shared AI claim dup", "entity_names": ["AMD"]},
    ]

    session.execute_read.side_effect = [
        [],                                          # vector
        multi_entity_claims,                         # multi-entity
        [],                                          # multi-hop
        {},                                          # expanded
        [],                                          # keyword
    ]

    result = hybrid_retrieve(
        driver, MagicMock(), "NVIDIA AMD shared evidence AI", entity_names=["NVIDIA", "AMD"]
    )

    # Deduped to a single record (one evidence_id).
    eids = {c.get("evidence_id") for c in result["claims"].values()}
    assert eids == {"E1"}, eids

    # entity_names unioned: both NVIDIA and AMD present.
    claim = result["claims"]["C1"]
    assert set(claim.get("entity_names", [])) == {"NVIDIA", "AMD"}, claim.get("entity_names")


@patch("retrieval.hybrid_retriever.generate_embedding", return_value=[0.1, 0.2, 0.3])
@patch("retrieval.hybrid_retriever.extract_keywords", return_value=["ai"])
@patch("retrieval.hybrid_retriever.rerank_evidence", side_effect=lambda c, q, ev, limit: ev[:limit])
def test_entity_diversity_in_pool(mock_rerank, mock_kw, mock_emb):
    """_select_entity_diverse_candidates returns at least one candidate per entity."""
    cand = [
        {"evidence_id": "E1", "text": "NVIDIA AI 1", "entity_names": ["NVIDIA"]},
        {"evidence_id": "E2", "text": "NVIDIA AI 2", "entity_names": ["NVIDIA"]},
        {"evidence_id": "E3", "text": "AMD AI 1", "entity_names": ["AMD"]},
        {"evidence_id": "E4", "text": "AMD AI 2", "entity_names": ["AMD"]},
    ]
    selected = _select_entity_diverse_candidates(cand, max_claim_slots=4)
    sel_entities = {e.get("entity_names", [""])[0] for e in selected}
    assert sel_entities == {"NVIDIA", "AMD"}, sel_entities
    assert len(selected) == 4


@patch("retrieval.hybrid_retriever.generate_embedding", return_value=[0.1, 0.2, 0.3])
@patch("retrieval.hybrid_retriever.extract_keywords", return_value=["ai"])
@patch("retrieval.hybrid_retriever.rerank_evidence", side_effect=lambda c, q, ev, limit: ev[:limit])
def test_multi_hop_claims_enter_pool(mock_rerank, mock_kw, mock_emb):
    """Multi-hop retrieved claims are merged into the claim pool with entity attribution."""
    driver = MagicMock()
    session = driver.session.return_value.__enter__.return_value

    multi_hop_claims = [
        {"claim_id": "CH1", "evidence_id": "EH1", "description": "NVIDIA develops AI product", "entity_names": ["NVIDIA"]},
    ]

    session.execute_read.side_effect = [
        [],                                          # vector
        [],                                          # multi-entity (direct)
        multi_hop_claims,                            # multi-hop
        {},                                          # expanded
        [],                                          # keyword
    ]

    result = hybrid_retrieve(
        driver, MagicMock(), "NVIDIA product roadmap AI", entity_names=["NVIDIA"]
    )

    assert "CH1" in result["claims"]
    assert result["claims"]["CH1"]["evidence_id"] == "EH1"


# ---------------------------------------------------------------------------
# Multi-hop query validity: allowed rels, invalid excluded, bounded
# ---------------------------------------------------------------------------


def test_valid_relationships_only():
    """Only semantically valid relationship types are allowed for multi-hop."""
    invalid = {"MADE", "INTO", "HEADQUATERED_IN", "WORKS_FOR", "SUBJECT_OF", "OBJECT_OF"}
    assert not (set(VALID_MULTI_HOP_RELS) & invalid), VALID_MULTI_HOP_RELS
    assert set(VALID_MULTI_HOP_RELS) == {
        "DEVELOPS", "OUTPERFORMS", "COMPETES_WITH", "PARTNERS_WITH", "INVESTS_IN", "PART_OF",
    }


def test_multi_hop_query_excludes_invalid_rels():
    """The multi-hop Cypher string must not reference invalid relationship types."""
    from retrieval import graph_retriever as gr
    import inspect
    src = inspect.getsource(gr.retrieve_claims_via_multi_hop)
    # Invalid rels must not appear as Cypher relationship patterns.
    for bad in [":MADE", ":INTO", ":HEADQUATERED_IN", ":WORKS_FOR"]:
        assert bad not in src, f"{bad} must not appear in multi-hop query pattern"
    # Bounded traversal: hop cap and result cap present.
    assert "*1.." in src, "multi-hop should bound hop depth"
    assert "LIMIT $max_results" in src, "multi-hop should cap result count"
    # Intermediate nodes restricted to company/product labels.
    assert "intermediate:company OR intermediate:product" in src


def test_multi_hop_caps_max_results():
    """max_results caps multi-hop output (bounded traversal)."""
    assert MAX_MULTI_HOP_RESULTS == 50
    assert MAX_MULTI_HOP_HOPS == 2


# ---------------------------------------------------------------------------
# Dedup helper unit test
# ---------------------------------------------------------------------------


def test_dedupe_by_evidence_merges_entity_names():
    """_dedupe_claims_by_evidence keeps one record per evidence_id and unions entity_names."""
    claims = {
        "C1": {"claim_id": "C1", "evidence_id": "E1", "description": "a", "entity_names": ["NVIDIA"], "retrieval_methods": ["entity"]},
        "C2": {"claim_id": "C2", "evidence_id": "E1", "description": "a dup", "entity_names": ["AMD"], "retrieval_methods": ["multi_hop"]},
        "C3": {"claim_id": "C3", "evidence_id": "E2", "description": "b", "entity_names": ["NVIDIA"], "retrieval_methods": ["keyword"]},
    }
    deduped = _dedupe_claims_by_evidence(claims)

    # One record per evidence_id (E1 deduped, E2 kept).
    assert len(deduped) == 2, f"expected 2 deduped records, got {len(deduped)}"
    eids = {c.get("evidence_id") for c in deduped.values()}
    assert eids == {"E1", "E2"}, eids

    # E1's record unions both entities and methods.
    e1_record = next(c for c in deduped.values() if c.get("evidence_id") == "E1")
    assert set(e1_record.get("entity_names", [])) == {"NVIDIA", "AMD"}
    assert set(e1_record.get("retrieval_methods", [])) == {"entity", "multi_hop"}


# ---------------------------------------------------------------------------
# Evidence reaches synthesis with IDs and provenance
# ---------------------------------------------------------------------------


@patch("retrieval.hybrid_retriever.generate_embedding", return_value=[0.1, 0.2, 0.3])
@patch("retrieval.hybrid_retriever.extract_keywords", return_value=["ai"])
@patch("retrieval.hybrid_retriever.rerank_evidence", side_effect=lambda c, q, ev, limit: ev[:limit])
def test_evidence_ids_and_provenance_preserved(mock_rerank, mock_kw, mock_emb):
    """Retrieved evidence carries evidence_id, source_title/url, publisher, published_date."""
    driver = MagicMock()
    session = driver.session.return_value.__enter__.return_value

    evidence = {
        "evidence_id": "EVD-1",
        "text": "NVIDIA Blackwell ships in Q3",
        "score": 0.95,
    }
    expanded = {
        "evidence_id": "EVD-1",
        "evidence_text": "NVIDIA Blackwell ships in Q3",
        "claims": [
            {
                "claim_id": "CL-1",
                "claim_description": "NVIDIA Blackwell ships in Q3",
                "predicate": "ships_in",
                "subject": "NVIDIA Blackwell",
                "object": "Q3",
                "source_title": "NVIDIA Q3 Report",
                "source_url": "https://nvidia.com/q3",
                "page_number": 4,
                "publisher": "NVIDIA",
                "published_date": "2026-07-01",
            }
        ],
        "sources": [
            {"source_title": "NVIDIA Q3 Report", "source_url": "https://nvidia.com/q3", "publisher": "NVIDIA", "published_at": "2026-07-01"}
        ],
    }

    session.execute_read.side_effect = [
        [evidence],          # vector
        [],                  # multi-entity
        [],                  # multi-hop
        {"EVD-1": expanded}, # expanded
        [],                  # keyword
    ]

    result = hybrid_retrieve(
        driver, MagicMock(), "NVIDIA Blackwell AI", entity_names=["NVIDIA"]
    )

    ev = result["evidences"][0]
    assert ev["evidence_id"] == "EVD-1"
    # Provenance survives via expanded_context sources.
    expanded_ctx = ev.get("expanded_context", {})
    sources = expanded_ctx.get("sources", [])
    assert any(s.get("source_title") == "NVIDIA Q3 Report" for s in sources)
    assert any(s.get("source_url") == "https://nvidia.com/q3" for s in sources)
    assert any(s.get("publisher") == "NVIDIA" for s in sources)
    assert any(s.get("published_at") == "2026-07-01" for s in sources)


def test_evidence_line_includes_id_and_provenance():
    """_task_section emits evidence IDs and source provenance for synthesis."""
    from agents.prompt_budget import _task_section

    task = {
        "task_id": "T1",
        "question": "NVIDIA revenue",
        "entities": ["NVIDIA"],
        "result": {
            "evidences": [
                {
                    "evidence_id": "EVD-9",
                    "text": "Revenue was $X billion",
                    "rerank_score": 9.0,
                    "retrieval_methods": ["entity", "multi_hop"],
                    "expanded_context": {
                        "evidence_text": "Revenue was $X billion",
                        "claims": [{"claim_id": "CL-9", "claim_description": "Revenue", "subject": "NVIDIA", "object": "$X billion"}],
                        "sources": [{"source_title": "NVIDIA Annual Report", "source_url": "https://nvidia.com/ar", "publisher": "NVIDIA"}],
                    },
                    "source_title": "NVIDIA Annual Report",
                    "source_url": "https://nvidia.com/ar",
                }
            ],
            "claims": {},
        },
    }
    section = _task_section(task, 0, max_evidence=12, max_evidence_chars=1500, max_claims=30)
    assert "EVD-9" in section, f"evidence id missing from section: {section[:400]}"
    assert "NVIDIA Annual Report" in section, f"source title missing: {section[:400]}"
    assert "https://nvidia.com/ar" in section, f"source url missing: {section[:400]}"


def test_evidence_collect_ids_reaches_synthesis():
    """_collect_ids gathers evidence ids and source provenance from task results."""
    from agents.prompt_budget import _collect_ids

    research_results = {
        "completed_tasks": [
            {
                "task_id": "T1",
                "result": {
                    "evidences": [
                        {"evidence_id": "E1", "expanded_context": {"sources": [{"source_title": "Src", "source_url": "http://x"}]}},
                    ],
                    "claims": {},
                },
            }
        ]
    }
    ids = _collect_ids(research_results)
    assert "E1" in ids, f"evidence id not collected: {ids[:200]}"
    assert "Src" in ids or "http://x" in ids, f"source provenance not collected: {ids[:200]}"


# ---------------------------------------------------------------------------
# Reranker integration: graph-retrieved evidence survives budget reduction
# ---------------------------------------------------------------------------


@patch("retrieval.reranker.generate_content_with_failover")
def test_graph_evidence_in_reranking_pool(mock_generate):
    """Graph-retrieved evidence records reach rerank_evidence with evidence_id intact."""
    class FakeResponse:
        text = '[{"results":[{"evidence_id":"G1","score":9.0},{"evidence_id":"V1","score":5.0}]}]'

    mock_generate.return_value = FakeResponse()

    candidates = [
        {"evidence_id": "G1", "text": "NVIDIA develops Blackwell", "score": 0.9, "retrieval_methods": ["multi_hop"], "entity_names": ["NVIDIA"]},
        {"evidence_id": "V1", "text": "generic vector text", "score": 0.5, "retrieval_methods": ["vector"]},
    ]
    ranked = rerank_evidence(MagicMock(), "NVIDIA Blackwell", candidates, limit=5)
    eids = [e.get("evidence_id") for e in ranked]
    assert "G1" in eids, f"graph evidence G1 dropped from rerank output: {eids}"


# ---------------------------------------------------------------------------
# Regression: entity claims must not be dropped by the keyword filter
# ---------------------------------------------------------------------------


@patch("retrieval.hybrid_retriever.generate_embedding", return_value=[0.1, 0.2, 0.3])
@patch("retrieval.hybrid_retriever.extract_keywords", return_value=["quantum", "tensor"])
@patch("retrieval.hybrid_retriever.rerank_evidence", side_effect=lambda c, q, ev, limit: ev[:limit])
def test_entity_claim_kept_without_keyword_match(mock_rerank, mock_kw, mock_emb):
    """A claim structurally attributed to the entity but lacking query tokens is kept.

    Before the fix, entity claims were filtered by substring presence of every
    query token, so valid entity claims whose phrasing differed were silently
    discarded. The structural (subject/object/entity_names) match must win.
    """
    driver = MagicMock()
    session = driver.session.return_value.__enter__.return_value

    # Claim about NVIDIA but the text mentions "datacenter" not the query tokens.
    entity_claims = [
        {
            "claim_id": "C-NV-1",
            "evidence_id": "E-NV-1",
            "description": "NVIDIA's datacenter accelerator line expanded in FY27.",
            "predicate": "DEVELOPS",
            "subject": "NVIDIA",
            "object": "datacenter accelerator",
            "entity_names": ["NVIDIA"],
        }
    ]
    # A keyword-only claim that should still flow through the keyword path.
    keyword_claims = [
        {
            "claim_id": "C-KW-1",
            "evidence_id": "E-KW-1",
            "description": "Quantum tensor processors measured a record.",
            "entity_names": [],
        }
    ]

    session.execute_read.side_effect = [
        [],                                          # vector
        entity_claims,                               # entity (single name)
        [],                                          # multi-hop
        {},                                          # expanded
        keyword_claims,                              # keyword "quantum" -> flat list
        keyword_claims,                              # keyword "tensor"
    ]

    result = hybrid_retrieve(
        driver, MagicMock(), "NVIDIA quantum tensor datacenter", entity_name="NVIDIA"
    )

    claim_ids = set(result["claims"].keys())
    # The structurally-attributed NVIDIA claim must be present despite no token match.
    assert "C-NV-1" in claim_ids, f"entity claim dropped by keyword filter: {claim_ids}"
    # The keyword-only claim is still retrieved.
    assert "C-KW-1" in claim_ids, f"keyword claim missing: {claim_ids}"


@patch("retrieval.hybrid_retriever.generate_embedding", return_value=[0.1, 0.2, 0.3])
@patch("retrieval.hybrid_retriever.extract_keywords", return_value=["quantum", "tensor"])
@patch("retrieval.hybrid_retriever.rerank_evidence", side_effect=lambda c, q, ev, limit: ev[:limit])
def test_unrelated_entity_claim_still_filtered(mock_rerank, mock_kw, mock_emb):
    """A claim attributed to a DIFFERENT entity and lacking tokens is still excluded."""
    driver = MagicMock()
    session = driver.session.return_value.__enter__.return_value

    entity_claims = [
        {
            "claim_id": "C-OTHER-1",
            "evidence_id": "E-OTHER-1",
            "description": "Anthropic's datacenter accelerator line expanded.",
            "predicate": "DEVELOPS",
            "subject": "Anthropic",
            "object": "datacenter accelerator",
            "entity_names": ["Anthropic"],
        }
    ]

    session.execute_read.side_effect = [
        [],        # vector
        entity_claims,   # entity
        [],        # multi-hop
        {},        # expanded
        [],        # keyword 1
        [],        # keyword 2
    ]

    # Multi-entity path: the claim is attributed to Anthropic, not NVIDIA, so it
    # must not be attributed to the requested entities and is dropped by the
    # keyword filter (it lacks the query tokens).
    result = hybrid_retrieve(
        driver, MagicMock(), "NVIDIA quantum tensor datacenter",
        entity_names=["NVIDIA", "AMD"],
    )

    assert "C-OTHER-1" not in result["claims"], result["claims"].keys()


# ---------------------------------------------------------------------------
# Fix 1: Keyword-channel entity filtering regression tests
# ---------------------------------------------------------------------------


@patch("retrieval.hybrid_retriever.generate_embedding", return_value=[0.1, 0.2, 0.3])
@patch("retrieval.hybrid_retriever.extract_keywords", return_value=["revenue"])
@patch("retrieval.hybrid_retriever.rerank_evidence", side_effect=lambda c, q, ev, limit: ev[:limit])
def test_keyword_claims_unrelated_company_excluded(mock_rerank, mock_kw, mock_emb):
    """A keyword-matched claim about a non-requested company is excluded."""
    driver = MagicMock()
    session = driver.session.return_value.__enter__.return_value

    # Keyword claim about TSMC (not a requested entity).
    keyword_claims = [
        {
            "claim_id": "C-TSMC-1",
            "evidence_id": "E-TSMC-1",
            "description": "TSMC revenue grew 30% in FY25.",
            "subject": "TSMC",
            "object": "30%",
            "entity_names": [],
        }
    ]

    # Call order: vector, entity, multi-hop, keyword (expanded skipped: no evidences).
    session.execute_read.side_effect = [
        [],                                          # vector
        [],                                          # entity
        [],                                          # multi-hop
        keyword_claims,                              # keyword "revenue"
    ]

    result = hybrid_retrieve(
        driver, MagicMock(), "NVIDIA revenue growth", entity_name="NVIDIA"
    )

    assert "C-TSMC-1" not in result["claims"], result["claims"].keys()


@patch("retrieval.hybrid_retriever.generate_embedding", return_value=[0.1, 0.2, 0.3])
@patch("retrieval.hybrid_retriever.extract_keywords", return_value=["revenue"])
@patch("retrieval.hybrid_retriever.rerank_evidence", side_effect=lambda c, q, ev, limit: ev[:limit])
def test_keyword_claims_requested_entity_preserved(mock_rerank, mock_kw, mock_emb):
    """A keyword-matched claim about a requested entity is preserved."""
    driver = MagicMock()
    session = driver.session.return_value.__enter__.return_value

    keyword_claims = [
        {
            "claim_id": "C-NV-1",
            "evidence_id": "E-NV-1",
            "description": "NVIDIA revenue grew 30% in FY25.",
            "subject": "NVIDIA",
            "object": "30%",
            "entity_names": [],
        }
    ]

    session.execute_read.side_effect = [
        [],                                          # vector
        [],                                          # entity
        [],                                          # multi-hop
        keyword_claims,                              # keyword "revenue"
    ]

    result = hybrid_retrieve(
        driver, MagicMock(), "NVIDIA revenue growth", entity_name="NVIDIA"
    )

    assert "C-NV-1" in result["claims"], result["claims"].keys()


@patch("retrieval.hybrid_retriever.generate_embedding", return_value=[0.1, 0.2, 0.3])
@patch("retrieval.hybrid_retriever.extract_keywords", return_value=["growth"])
@patch("retrieval.hybrid_retriever.rerank_evidence", side_effect=lambda c, q, ev, limit: ev[:limit])
def test_keyword_claims_ambiguous_preserved(mock_rerank, mock_kw, mock_emb):
    """A keyword-matched claim with no clear entity mention is preserved (ambiguous)."""
    driver = MagicMock()
    session = driver.session.return_value.__enter__.return_value

    keyword_claims = [
        {
            "claim_id": "C-AMB-1",
            "evidence_id": "E-AMB-1",
            "description": "Revenue grew significantly across the sector.",
            "subject": "",
            "object": "",
            "entity_names": [],
        }
    ]

    session.execute_read.side_effect = [
        [],                                          # vector
        [],                                          # entity
        [],                                          # multi-hop
        keyword_claims,                              # keyword "growth"
    ]

    result = hybrid_retrieve(
        driver, MagicMock(), "NVIDIA revenue growth", entity_name="NVIDIA"
    )

    assert "C-AMB-1" in result["claims"], result["claims"].keys()


@patch("retrieval.hybrid_retriever.generate_embedding", return_value=[0.1, 0.2, 0.3])
@patch("retrieval.hybrid_retriever.extract_keywords", return_value=["revenue"])
@patch("retrieval.hybrid_retriever.rerank_evidence", side_effect=lambda c, q, ev, limit: ev[:limit])
def test_keyword_claims_multi_entity_preserved(mock_rerank, mock_kw, mock_emb):
    """Multi-entity query: keyword claims about either requested entity are preserved."""
    driver = MagicMock()
    session = driver.session.return_value.__enter__.return_value

    keyword_claims = [
        {
            "claim_id": "C-NV-1",
            "evidence_id": "E-NV-1",
            "description": "NVIDIA revenue grew 30%.",
            "subject": "NVIDIA",
            "object": "30%",
            "entity_names": [],
        },
        {
            "claim_id": "C-AMD-1",
            "evidence_id": "E-AMD-1",
            "description": "AMD revenue grew 20%.",
            "subject": "AMD",
            "object": "20%",
            "entity_names": [],
        },
        {
            "claim_id": "C-INTEL-1",
            "evidence_id": "E-INTEL-1",
            "description": "Intel revenue grew 10%.",
            "subject": "Intel",
            "object": "10%",
            "entity_names": [],
        },
    ]

    session.execute_read.side_effect = [
        [],                                          # vector
        [],                                          # multi-entity
        [],                                          # multi-hop
        keyword_claims,                              # keyword "revenue"
    ]

    result = hybrid_retrieve(
        driver, MagicMock(), "NVIDIA AMD revenue", entity_names=["NVIDIA", "AMD"]
    )

    assert "C-NV-1" in result["claims"], result["claims"].keys()
    assert "C-AMD-1" in result["claims"], result["claims"].keys()
    assert "C-INTEL-1" not in result["claims"], result["claims"].keys()
