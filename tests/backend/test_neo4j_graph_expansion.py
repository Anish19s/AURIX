from unittest.mock import MagicMock

from backend.core.neo4j_graph import build_investigation_graph


def _run_row(eid, labels, props):
    return {"eid": eid, "labels": labels, "props": props}


def _make_driver(rows_by_query):
    """Build a mock Neo4j driver.

    rows_by_query maps a unique cypher needle substring to the list of dict rows
    that tx.run(...).data() should return for queries containing that needle.
    """
    driver = MagicMock()
    session = MagicMock()
    driver.session.return_value.__enter__.return_value = session

    def execute_read(work):
        tx = MagicMock()

        def run_side_effect(*a, **k):
            cypher = a[0] if a else ""
            for needle, rows in rows_by_query.items():
                if needle in cypher:
                    result = MagicMock()
                    result.data.return_value = rows
                    return result
            result = MagicMock()
            result.data.return_value = []
            return result

        tx.run.side_effect = run_side_effect
        return work(tx)

    session.execute_read.side_effect = execute_read
    return driver


def test_build_graph_empty_evidence_and_claims_expands_one_hop():
    """With no evidence_ids/claim_ids, query-matched entities should expand
    by one hop through relevant direct relationships."""

    driver = _make_driver(
        {
            # 1. entity catalog
            "RETURN elementId(n) AS eid, labels(n) AS labels, properties(n) AS props": [
                _run_row("e1", ["company"], {"name": "NVIDIA", "industry": "Semiconductors"}),
                _run_row("e2", ["company"], {"name": "AMD", "industry": "Semiconductors"}),
                _run_row("e3", ["company"], {"name": "Intel", "industry": "Semiconductors"}),
            ],
            # 2. seed_from_retrieval (skipped when no evidence/claim IDs)
            "MATCH (e:evidence)-[:SUPPORTS]->(c:claim)": [],
            # 3. my one-hop expansion query (unique CASE WHEN clause)
            "CASE WHEN elementId(a) IN $seed_eids THEN elementId(b)": [],
            # 4. main direct_rels query (unique type(r) AS rel_type)
            "type(r) AS rel_type": [
                {
                    "src_eid": "e1",
                    "src_labels": ["company"],
                    "src_props": {"name": "NVIDIA", "industry": "Semiconductors"},
                    "rel_type": "COMPETES_WITH",
                    "tgt_eid": "e2",
                    "tgt_labels": ["company"],
                    "tgt_props": {"name": "AMD", "industry": "Semiconductors"},
                },
            ],
            # 5. investments
            "MATCH (inv_src)-[:MADE]->(inv:investment)-[:INTO]->(inv_tgt)": [],
            # 6. claim_rels
            "MATCH (subj)-[:SUBJECT_OF]->(c:claim)-[:OBJECT_OF]->(obj)": [],
            # 7. entity_claims
            "MATCH (n)-[:SUBJECT_OF|OBJECT_OF]-(c:claim)": [],
            # 8. source_links
            "MATCH (n)-[:SUBJECT_OF|OBJECT_OF]-(c:claim)<-[:SUPPORTS]-(e:evidence)": [],
        }
    )

    graph = build_investigation_graph(
        driver=driver,
        query="Compare NVIDIA and AMD",
        report_id="report-1",
        evidence_ids=[],
        claim_ids=[],
        claim_entity_names=[],
        source_index_by_key={},
    )

    node_ids = {n["id"] for n in graph["nodes"]}
    assert "company:nvidia" in node_ids
    assert "company:amd" in node_ids
    assert "company:intel" not in node_ids
    assert graph["report_id"] == "report-1"
    assert graph["query_focus"] == "Compare NVIDIA and AMD"


def test_build_graph_with_evidence_ids_skips_expansion():
    """When evidence_ids are provided, one-hop expansion should not run."""

    driver = _make_driver(
        {
            "RETURN elementId(n) AS eid, labels(n) AS labels, properties(n) AS props": [
                _run_row("e1", ["company"], {"name": "NVIDIA", "industry": "Semiconductors"}),
                _run_row("e2", ["company"], {"name": "AMD", "industry": "Semiconductors"}),
            ],
            # seed_from_retrieval finds NVIDIA via evidence->claim
            "MATCH (e:evidence)-[:SUPPORTS]->(c:claim)": [
                _run_row("e1", ["company"], {"name": "NVIDIA", "industry": "Semiconductors"})
            ],
            # direct_rels returns a relationship from NVIDIA (so it gets registered as a node)
            "type(r) AS rel_type": [
                {
                    "src_eid": "e1",
                    "src_labels": ["company"],
                    "src_props": {"name": "NVIDIA", "industry": "Semiconductors"},
                    "rel_type": "COMPETES_WITH",
                    "tgt_eid": "e2",
                    "tgt_labels": ["company"],
                    "tgt_props": {"name": "AMD", "industry": "Semiconductors"},
                },
            ],
            "MATCH (inv_src)-[:MADE]->(inv:investment)-[:INTO]->(inv_tgt)": [],
            "MATCH (subj)-[:SUBJECT_OF]->(c:claim)-[:OBJECT_OF]->(obj)": [],
            "MATCH (n)-[:SUBJECT_OF|OBJECT_OF]-(c:claim)": [],
            "MATCH (n)-[:SUBJECT_OF|OBJECT_OF]-(c:claim)<-[:SUPPORTS]-(e:evidence)": [],
        }
    )

    graph = build_investigation_graph(
        driver=driver,
        query="NVIDIA",
        report_id="report-2",
        evidence_ids=["evidence_1"],
        claim_ids=[],
        claim_entity_names=[],
        source_index_by_key={},
    )

    node_ids = {n["id"] for n in graph["nodes"]}
    assert "company:nvidia" in node_ids


def test_build_graph_no_seed_entities_returns_empty():
    """When no entities match the query, return empty graph."""

    driver = _make_driver(
        {
            "RETURN elementId(n) AS eid, labels(n) AS labels, properties(n) AS props": [],
            "MATCH (e:evidence)-[:SUPPORTS]->(c:claim)": [],
            "CASE WHEN elementId(a) IN $seed_eids THEN elementId(b)": [],
            "type(r) AS rel_type": [],
            "MATCH (inv_src)-[:MADE]->(inv:investment)-[:INTO]->(inv_tgt)": [],
            "MATCH (subj)-[:SUBJECT_OF]->(c:claim)-[:OBJECT_OF]->(obj)": [],
            "MATCH (n)-[:SUBJECT_OF|OBJECT_OF]-(c:claim)": [],
            "MATCH (n)-[:SUBJECT_OF|OBJECT_OF]-(c:claim)<-[:SUPPORTS]-(e:evidence)": [],
        }
    )

    graph = build_investigation_graph(
        driver=driver,
        query="Unknown Entity XYZ",
        report_id="report-3",
        evidence_ids=[],
        claim_ids=[],
        claim_entity_names=[],
        source_index_by_key={},
    )

    assert graph["nodes"] == []
    assert graph["edges"] == []


def test_build_graph_driver_none_returns_empty():
    graph = build_investigation_graph(
        driver=None,
        query="test",
        report_id="report-4",
        evidence_ids=[],
        claim_ids=[],
        claim_entity_names=[],
        source_index_by_key={},
    )

    assert graph["nodes"] == []
    assert graph["edges"] == []
