import logging
import math
import re
from typing import Any
from urllib.parse import urlparse

from neo4j.exceptions import DriverError, Neo4jError

logger = logging.getLogger(__name__)


ENTITY_TYPE_LABELS = ("company", "product", "person", "location")

GRAPH_NODE_TYPE_MAP = {
    "company": "company",
    "product": "technology",
    "person": "person",
    "location": "institution",
    "source": "institution",
}

DIRECT_ENTITY_REL_TYPES = [
    "DEVELOPS",
    "WORKS_FOR",
    "COMPETES_WITH",
    "PARTNERS_WITH",
    "HEADQUATERED_IN",
    "HEADQUARTERED_IN",
    "OUTPERFORMS",
]


def _extract_domain(url: str | None) -> str:
    if not url:
        return "AURIX Corpus"
    parsed = urlparse(url)
    host = parsed.netloc.lower()
    if host.startswith("www."):
        host = host[4:]
    return host or "AURIX Corpus"


def _format_source_type(raw_type: str | None) -> str:
    if not raw_type:
        return "Corpus Document"
    mapping = {
        "company_announcement": "Company Announcement",
        "pdf": "PDF Filing / Presentation",
        "sec_filing": "SEC Filing",
        "technical_paper": "Technical Paper",
        "earnings_transcript": "Earnings Transcript",
        "industry_brief": "Industry Brief",
        "patent_filing": "Patent Filing",
        "regulatory_dossier": "Regulatory Dossier",
        "test_record": "Corpus Test Record",
    }
    normalized = raw_type.strip().lower()
    if normalized in mapping:
        return mapping[normalized]
    return raw_type.replace("_", " ").title()


def _node_display_name(labels: list[str], props: dict[str, Any]) -> str:
    if "location" in labels:
        city = (props.get("city") or "").strip()
        country = (props.get("country") or "").strip()
        if city and country:
            return f"{city}, {country}"
        return city or country or props.get("location_id") or "Location"
    if "source" in labels:
        return (props.get("title") or props.get("source_id") or "Source").strip()
    return (
        props.get("name")
        or props.get("title")
        or props.get("company_id")
        or props.get("product_id")
        or props.get("person_id")
        or "Unknown Entity"
    ).strip()


def _primary_label(labels: list[str]) -> str:
    for candidate in ("company", "product", "person", "location", "source"):
        if candidate in labels:
            return candidate
    return labels[0].lower() if labels else "company"


def _canonical_node_key(labels: list[str], props: dict[str, Any], element_id: str) -> str:
    primary = _primary_label(labels)
    if primary == "source":
        source_id = props.get("source_id") or props.get("url") or element_id
        return f"source:{str(source_id).strip().lower()}"
    name = _node_display_name(labels, props).lower()
    if name:
        return f"{primary}:{name}"
    return f"{primary}:{element_id}"


def fetch_evidence_provenance(
    driver: Any,
    evidence_ids: list[str],
    claim_ids: list[str],
) -> dict[str, Any]:
    """Fetch full Neo4j metadata for retrieved evidence IDs and claim IDs."""
    if driver is None or not hasattr(driver, "session"):
        return {"evidences": {}, "claims": {}}

    clean_evidence_ids = sorted({eid for eid in evidence_ids if eid})
    clean_claim_ids = sorted({cid for cid in claim_ids if cid})
    if not clean_evidence_ids and not clean_claim_ids:
        return {"evidences": {}, "claims": {}}

    def _run_queries(tx) -> dict[str, Any]:
        evidence_map: dict[str, dict[str, Any]] = {}
        claim_map: dict[str, dict[str, Any]] = {}

        if clean_evidence_ids:
            ev_records = tx.run(
                """
                MATCH (e:evidence)
                WHERE e.evidence_id IN $evidence_ids
                OPTIONAL MATCH (e)-[:EXTRACTED_FROM]->(src:source)
                OPTIONAL MATCH (e)-[:SUPPORTS]->(c:claim)
                OPTIONAL MATCH (subj)-[:SUBJECT_OF]->(c)
                OPTIONAL MATCH (c)-[:OBJECT_OF]->(obj)
                RETURN
                    e.evidence_id AS evidence_id,
                    e.text AS text,
                    e.section AS section,
                    e.page_number AS page_number,
                    e.evidence_type AS evidence_type,
                    src.source_id AS source_id,
                    src.title AS source_title,
                    src.publisher AS source_publisher,
                    src.source_type AS source_type,
                    src.published_at AS source_published_at,
                    src.accessed_at AS source_accessed_at,
                    src.url AS source_url,
                    collect(DISTINCT CASE WHEN c IS NOT NULL THEN {
                        claim_id: c.claim_id,
                        description: c.description,
                        predicate: c.predicate,
                        subject: coalesce(subj.name, c.subject_text, ""),
                        object: coalesce(obj.name, c.object_text, "")
                    } END) AS claims
                """,
                evidence_ids=clean_evidence_ids,
            ).data()

            for row in ev_records:
                eid = row["evidence_id"]
                evidence_map[eid] = {
                    "evidence_id": eid,
                    "text": row.get("text") or "",
                    "section": row.get("section"),
                    "page_number": row.get("page_number"),
                    "evidence_type": row.get("evidence_type"),
                    "source": {
                        "source_id": row.get("source_id"),
                        "title": row.get("source_title"),
                        "publisher": row.get("source_publisher"),
                        "source_type": _format_source_type(row.get("source_type")),
                        "published_at": row.get("source_published_at") or row.get("source_accessed_at") or "",
                        "url": row.get("source_url") or "",
                        "domain": _extract_domain(row.get("source_url")),
                    }
                    if row.get("source_id") or row.get("source_title")
                    else None,
                    "claims": [c for c in (row.get("claims") or []) if c],
                }

        if clean_claim_ids:
            cl_records = tx.run(
                """
                MATCH (c:claim)
                WHERE c.claim_id IN $claim_ids
                OPTIONAL MATCH (subj)-[:SUBJECT_OF]->(c)
                OPTIONAL MATCH (c)-[:OBJECT_OF]->(obj)
                OPTIONAL MATCH (e:evidence)-[:SUPPORTS]->(c)
                OPTIONAL MATCH (e)-[:EXTRACTED_FROM]->(src:source)
                RETURN
                    c.claim_id AS claim_id,
                    c.description AS description,
                    c.predicate AS predicate,
                    coalesce(subj.name, c.subject_text, "") AS subject,
                    coalesce(obj.name, c.object_text, "") AS object,
                    e.evidence_id AS evidence_id,
                    e.text AS evidence_text,
                    e.section AS section,
                    e.page_number AS page_number,
                    src.source_id AS source_id,
                    src.title AS source_title,
                    src.publisher AS source_publisher,
                    src.source_type AS source_type,
                    src.published_at AS source_published_at,
                    src.accessed_at AS source_accessed_at,
                    src.url AS source_url
                """,
                claim_ids=clean_claim_ids,
            ).data()

            for row in cl_records:
                cid = row["claim_id"]
                claim_map[cid] = row

        return {"evidences": evidence_map, "claims": claim_map}

    with driver.session() as session:
        try:
            return session.execute_read(_run_queries)
        except (Neo4jError, DriverError) as exc:
            logger.warning(
                "fetch_evidence_provenance Neo4j query failed; "
                "returning empty provenance.",
                exc_info=True,
            )
            return {"evidences": {}, "claims": {}}


def _compute_graph_layout(
    nodes: list[dict[str, Any]],
    edges: list[dict[str, Any]],
    seed_keys: set[str],
) -> None:
    """Assign deterministic, well-spaced 2D coordinates to graph nodes."""
    count = len(nodes)
    if count == 0:
        return
    if count == 1:
        nodes[0]["x"] = 480.0
        nodes[0]["y"] = 300.0
        return

    center_x = 480.0
    center_y = 300.0

    # Place primary seed entities in an inner ring and neighbors in outer rings.
    primary_nodes = [n for n in nodes if n["id"] in seed_keys]
    secondary_nodes = [n for n in nodes if n["id"] not in seed_keys]

    if not primary_nodes:
        primary_nodes = nodes[: min(3, count)]
        secondary_nodes = nodes[len(primary_nodes) :]

    for idx, node in enumerate(primary_nodes):
        if len(primary_nodes) == 1:
            node["x"] = center_x
            node["y"] = center_y
        else:
            angle = (2.0 * math.pi * idx) / len(primary_nodes) - (math.pi / 2.0)
            radius = 125.0 if len(primary_nodes) <= 4 else 165.0
            node["x"] = center_x + radius * math.cos(angle)
            node["y"] = center_y + radius * math.sin(angle)

    for idx, node in enumerate(secondary_nodes):
        angle = (2.0 * math.pi * idx) / max(1, len(secondary_nodes)) - (math.pi / 3.0)
        radius = 270.0 if len(secondary_nodes) <= 8 else 330.0
        node["x"] = center_x + radius * math.cos(angle)
        node["y"] = center_y + radius * math.sin(angle)

    # Light deterministic repulsion/attraction relaxation to avoid overlaps.
    pos = {n["id"]: [n["x"], n["y"]] for n in nodes}
    node_ids = [n["id"] for n in nodes]
    edge_pairs = [(e["source"], e["target"]) for e in edges if e["source"] in pos and e["target"] in pos]

    for _ in range(60):
        disp = {nid: [0.0, 0.0] for nid in node_ids}
        for i in range(len(node_ids)):
            id_a = node_ids[i]
            xa, ya = pos[id_a]
            for j in range(i + 1, len(node_ids)):
                id_b = node_ids[j]
                xb, yb = pos[id_b]
                dx = xa - xb
                dy = ya - yb
                dist_sq = dx * dx + dy * dy
                dist = math.sqrt(dist_sq) if dist_sq > 0.01 else 0.1
                if dist < 175.0:
                    repel = (175.0 - dist) * 0.18
                    rx = (dx / dist) * repel
                    ry = (dy / dist) * repel
                    disp[id_a][0] += rx
                    disp[id_a][1] += ry
                    disp[id_b][0] -= rx
                    disp[id_b][1] -= ry

        for src_id, tgt_id in edge_pairs:
            xs, ys = pos[src_id]
            xt, yt = pos[tgt_id]
            dx = xt - xs
            dy = yt - ys
            dist = math.sqrt(dx * dx + dy * dy) or 1.0
            if dist > 220.0:
                attract = (dist - 220.0) * 0.04
                ax = (dx / dist) * attract
                ay = (dy / dist) * attract
                disp[src_id][0] += ax
                disp[src_id][1] += ay
                disp[tgt_id][0] -= ax
                disp[tgt_id][1] -= ay

        for nid in node_ids:
            # Gently anchor toward center so disconnected components do not drift far away.
            cx_pull = (center_x - pos[nid][0]) * 0.015
            cy_pull = (center_y - pos[nid][1]) * 0.015
            pos[nid][0] += max(-18.0, min(18.0, disp[nid][0] + cx_pull))
            pos[nid][1] += max(-18.0, min(18.0, disp[nid][1] + cy_pull))

    for node in nodes:
        node["x"] = round(pos[node["id"]][0], 1)
        node["y"] = round(pos[node["id"]][1], 1)


def build_investigation_graph(
    driver: Any,
    query: str,
    report_id: str,
    evidence_ids: list[str],
    claim_ids: list[str],
    claim_entity_names: list[str],
    source_index_by_key: dict[str, int],
) -> dict[str, Any]:
    """Build a Neo4j-backed knowledge subgraph relevant to the current investigation."""
    empty_graph = {
        "report_id": report_id,
        "query_focus": query,
        "nodes": [],
        "edges": [],
    }
    if driver is None or not hasattr(driver, "session"):
        return empty_graph

    clean_evidence_ids = sorted({eid for eid in evidence_ids if eid})
    clean_claim_ids = sorted({cid for cid in claim_ids if cid})
    search_text = " ".join([query] + claim_entity_names).lower()

    def _query_graph_data(tx) -> dict[str, Any]:
        # 1. Load entity catalog to match explicit query / claim entity mentions cleanly.
        entity_rows = tx.run(
            """
            MATCH (n)
            WHERE any(lbl IN labels(n) WHERE lbl IN $entity_labels)
            RETURN elementId(n) AS eid, labels(n) AS labels, properties(n) AS props
            """,
            entity_labels=list(ENTITY_TYPE_LABELS),
        ).data()

        # 2. Find entities connected to retrieved evidence or claims.
        seed_from_retrieval = []
        if clean_evidence_ids or clean_claim_ids:
            seed_from_retrieval = tx.run(
                """
                MATCH (e:evidence)-[:SUPPORTS]->(c:claim)
                WHERE e.evidence_id IN $evidence_ids OR c.claim_id IN $claim_ids
                OPTIONAL MATCH (subj)-[:SUBJECT_OF]->(c)
                OPTIONAL MATCH (c)-[:OBJECT_OF]->(obj)
                WITH collect(DISTINCT subj) + collect(DISTINCT obj) AS nodes
                UNWIND nodes AS n
                WITH DISTINCT n
                WHERE n IS NOT NULL AND any(lbl IN labels(n) WHERE lbl IN $entity_labels)
                RETURN elementId(n) AS eid, labels(n) AS labels, properties(n) AS props
                """,
                evidence_ids=clean_evidence_ids,
                claim_ids=clean_claim_ids,
                entity_labels=list(ENTITY_TYPE_LABELS),
            ).data()

        seed_eids: set[str] = {row["eid"] for row in seed_from_retrieval}
        seed_canonical_keys: set[str] = {
            _canonical_node_key(row["labels"], row["props"], row["eid"])
            for row in seed_from_retrieval
        }
        query_lower = query.lower()
        query_canonical_keys: set[str] = set()

        for row in entity_rows:
            name = _node_display_name(row["labels"], row["props"])
            if len(name) < 2:
                continue
            pattern = r"(?<!\w)" + re.escape(name.lower()) + r"(?!\w)"
            key = _canonical_node_key(row["labels"], row["props"], row["eid"])
            if re.search(pattern, query_lower):
                seed_eids.add(row["eid"])
                seed_canonical_keys.add(key)
                query_canonical_keys.add(key)
            elif re.search(pattern, search_text):
                seed_eids.add(row["eid"])
                seed_canonical_keys.add(key)

        # When no evidence or claim IDs are available, expand seed entities by
        # one hop through relevant direct relationships so the graph includes
        # related entities (e.g. competitors, partners, investments).
        if (
            not clean_evidence_ids
            and not clean_claim_ids
            and seed_eids
        ):
            expansion_rows = tx.run(
                """
                MATCH (a)-[r]->(b)
                WHERE type(r) IN $rel_types
                  AND (elementId(a) IN $seed_eids OR elementId(b) IN $seed_eids)
                  AND any(lbl IN labels(a) WHERE lbl IN $entity_labels)
                  AND any(lbl IN labels(b) WHERE lbl IN $entity_labels)
                RETURN
                    CASE WHEN elementId(a) IN $seed_eids THEN elementId(b)
                         ELSE elementId(a) END AS eid,
                    CASE WHEN elementId(a) IN $seed_eids THEN labels(b)
                         ELSE labels(a) END AS labels,
                    CASE WHEN elementId(a) IN $seed_eids THEN properties(b)
                         ELSE properties(a) END AS props
                LIMIT 40
                """,
                rel_types=DIRECT_ENTITY_REL_TYPES,
                seed_eids=sorted(seed_eids),
                entity_labels=list(ENTITY_TYPE_LABELS),
            ).data()
            for row in expansion_rows:
                eid = row["eid"]
                if eid and eid not in seed_eids:
                    seed_eids.add(eid)
                    seed_canonical_keys.add(
                        _canonical_node_key(row["labels"], row["props"], eid)
                    )

        # Include duplicate Neo4j nodes that share a canonical key with any seed entity
        # (for example, CSV company C005 'NVIDIA' and PDF company 'NVIDIA').
        for row in entity_rows:
            key = _canonical_node_key(row["labels"], row["props"], row["eid"])
            if key in seed_canonical_keys:
                seed_eids.add(row["eid"])

        if not seed_eids:
            return {
                "seed_canonical_keys": set(),
                "query_canonical_keys": set(),
                "direct_rels": [],
                "investments": [],
                "claim_rels": [],
                "entity_claims": [],
                "source_links": [],
            }

        seed_eid_list = sorted(seed_eids)

        direct_rels = tx.run(
            """
            MATCH (a)-[r]->(b)
            WHERE type(r) IN $rel_types
              AND (elementId(a) IN $seed_eids OR elementId(b) IN $seed_eids)
              AND any(lbl IN labels(a) WHERE lbl IN $entity_labels)
              AND any(lbl IN labels(b) WHERE lbl IN $entity_labels)
            RETURN
                elementId(a) AS src_eid, labels(a) AS src_labels, properties(a) AS src_props,
                type(r) AS rel_type,
                elementId(b) AS tgt_eid, labels(b) AS tgt_labels, properties(b) AS tgt_props
            LIMIT 60
            """,
            rel_types=DIRECT_ENTITY_REL_TYPES,
            seed_eids=seed_eid_list,
            entity_labels=list(ENTITY_TYPE_LABELS),
        ).data()

        investments = tx.run(
            """
            MATCH (inv_src)-[:MADE]->(inv:investment)-[:INTO]->(inv_tgt)
            WHERE elementId(inv_src) IN $seed_eids OR elementId(inv_tgt) IN $seed_eids
            RETURN
                elementId(inv_src) AS src_eid, labels(inv_src) AS src_labels, properties(inv_src) AS src_props,
                properties(inv) AS inv_props,
                elementId(inv_tgt) AS tgt_eid, labels(inv_tgt) AS tgt_labels, properties(inv_tgt) AS tgt_props
            LIMIT 30
            """,
            seed_eids=seed_eid_list,
        ).data()

        claim_rels = tx.run(
            """
            MATCH (subj)-[:SUBJECT_OF]->(c:claim)-[:OBJECT_OF]->(obj)
            WHERE (elementId(subj) IN $seed_eids OR elementId(obj) IN $seed_eids OR c.claim_id IN $claim_ids)
              AND any(lbl IN labels(subj) WHERE lbl IN $entity_labels)
              AND any(lbl IN labels(obj) WHERE lbl IN $entity_labels)
            OPTIONAL MATCH (e:evidence)-[:SUPPORTS]->(c)
            OPTIONAL MATCH (e)-[:EXTRACTED_FROM]->(src:source)
            RETURN
                elementId(subj) AS src_eid, labels(subj) AS src_labels, properties(subj) AS src_props,
                c.claim_id AS claim_id, c.predicate AS predicate, c.description AS description,
                elementId(obj) AS tgt_eid, labels(obj) AS tgt_labels, properties(obj) AS tgt_props,
                e.evidence_id AS evidence_id, e.text AS evidence_text,
                src.source_id AS source_id, src.title AS source_title, src.url AS source_url
            LIMIT 60
            """,
            seed_eids=seed_eid_list,
            claim_ids=clean_claim_ids,
            entity_labels=list(ENTITY_TYPE_LABELS),
        ).data()

        entity_claims = tx.run(
            """
            MATCH (n)-[:SUBJECT_OF|OBJECT_OF]-(c:claim)
            WHERE elementId(n) IN $seed_eids
            OPTIONAL MATCH (e:evidence)-[:SUPPORTS]->(c)
            OPTIONAL MATCH (e)-[:EXTRACTED_FROM]->(src:source)
            WHERE e IS NULL OR e.evidence_id IN $evidence_ids OR c.claim_id IN $claim_ids
            RETURN
                elementId(n) AS entity_eid, labels(n) AS entity_labels, properties(n) AS entity_props,
                c.claim_id AS claim_id, c.predicate AS predicate, c.description AS description,
                e.evidence_id AS evidence_id, e.text AS evidence_text,
                src.source_id AS source_id, src.title AS source_title, src.url AS source_url
            LIMIT 80
            """,
            seed_eids=seed_eid_list,
            evidence_ids=clean_evidence_ids,
            claim_ids=clean_claim_ids,
        ).data()

        source_links = tx.run(
            """
            MATCH (n)-[:SUBJECT_OF|OBJECT_OF]-(c:claim)<-[:SUPPORTS]-(e:evidence)-[:EXTRACTED_FROM]->(src:source)
            WHERE elementId(n) IN $seed_eids
              AND (size($evidence_ids) = 0 OR e.evidence_id IN $evidence_ids OR c.claim_id IN $claim_ids)
              AND any(lbl IN labels(n) WHERE lbl IN $entity_labels)
            RETURN
                elementId(n) AS entity_eid, labels(n) AS entity_labels, properties(n) AS entity_props,
                c.claim_id AS claim_id, c.description AS description,
                e.evidence_id AS evidence_id, e.text AS evidence_text,
                elementId(src) AS src_eid, labels(src) AS src_labels, properties(src) AS src_props
            LIMIT 40
            """,
            seed_eids=seed_eid_list,
            evidence_ids=clean_evidence_ids,
            claim_ids=clean_claim_ids,
            entity_labels=list(ENTITY_TYPE_LABELS),
        ).data()

        return {
            "seed_canonical_keys": seed_canonical_keys,
            "query_canonical_keys": query_canonical_keys,
            "direct_rels": direct_rels,
            "investments": investments,
            "claim_rels": claim_rels,
            "entity_claims": entity_claims,
            "source_links": source_links,
        }

    with driver.session() as session:
        try:
            raw = session.execute_read(_query_graph_data)
        except (Neo4jError, DriverError) as exc:
            logger.warning(
                "build_investigation_graph Neo4j query failed; "
                "returning empty graph.",
                exc_info=True,
            )
            raw = {
                "seed_canonical_keys": set(),
                "query_canonical_keys": set(),
                "direct_rels": [],
                "investments": [],
                "claim_rels": [],
                "entity_claims": [],
                "source_links": [],
            }

    nodes_by_key: dict[str, dict[str, Any]] = {}
    edges_by_key: dict[tuple[str, str, str], dict[str, Any]] = {}
    node_claims: dict[str, list[dict[str, Any]]] = {}

    def _register_node(labels: list[str], props: dict[str, Any], element_id: str) -> str:
        key = _canonical_node_key(labels, props, element_id)
        primary = _primary_label(labels)
        mapped_type = GRAPH_NODE_TYPE_MAP.get(primary, "institution")
        label = _node_display_name(labels, props)

        if key not in nodes_by_key:
            role_or_sector = _build_role_or_sector(primary, props)
            origin = _build_origin(primary, props)
            description = _build_description(primary, props, label)
            attributes = _build_attributes(primary, props)
            if key in raw["query_canonical_keys"]:
                priority = 3.0
            elif key in raw["seed_canonical_keys"]:
                priority = 2.0
            elif primary == "source":
                is_test_record = (props.get("source_type") or "").lower() == "test_record"
                priority = 0.2 if is_test_record else 1.1
            else:
                priority = 1.0
            nodes_by_key[key] = {
                "id": key,
                "label": label,
                "type": mapped_type,
                "role_or_sector": role_or_sector,
                "origin": origin,
                "description": description,
                "attributes": attributes,
                "x": 0.0,
                "y": 0.0,
                "_priority": priority,
            }
        else:
            existing = nodes_by_key[key]
            # Merge richer attributes from duplicate Neo4j nodes (e.g. CSV + PDF).
            if existing["role_or_sector"] in ("Entity", "Company", "Product") and props.get("industry"):
                existing["role_or_sector"] = props["industry"]
            if len(props.get("description") or "") > len(existing["description"]):
                existing["description"] = props["description"]
            existing_attr_labels = {a["label"] for a in existing["attributes"]}
            for attr in _build_attributes(primary, props):
                if attr["label"] not in existing_attr_labels:
                    existing["attributes"].append(attr)
                    existing_attr_labels.add(attr["label"])
        return key

    def _lookup_citation_index(source_id: str | None, source_url: str | None, source_title: str | None) -> int | None:
        for candidate in (source_id, source_url, source_title):
            if candidate and candidate in source_index_by_key:
                return source_index_by_key[candidate]
        return None

    def _register_edge(
        source_key: str,
        target_key: str,
        relationship: str,
        summary: str,
        claim_item: dict[str, Any] | None = None,
    ) -> None:
        if source_key == target_key:
            return
        rel_clean = relationship.upper().replace(" ", "_")
        if rel_clean == "HEADQUATERED_IN":
            rel_clean = "HEADQUARTERED_IN"
        edge_key = (source_key, target_key, rel_clean)
        if edge_key not in edges_by_key:
            edges_by_key[edge_key] = {
                "id": f"edge:{source_key}:{rel_clean}:{target_key}",
                "source": source_key,
                "target": target_key,
                "relationship": rel_clean,
                "summary": summary,
                "claims": [],
                "_seen_claim_ids": set(),
            }
        edge = edges_by_key[edge_key]
        if summary and (not edge["summary"] or len(summary) > len(edge["summary"])):
            edge["summary"] = summary
        if claim_item:
            cid = claim_item["id"]
            if cid not in edge["_seen_claim_ids"]:
                edge["_seen_claim_ids"].add(cid)
                edge["claims"].append(claim_item)

    # Populate entity claims for richer node descriptions.
    for row in raw["entity_claims"]:
        ekey = _register_node(row["entity_labels"], row["entity_props"], row["entity_eid"])
        desc = (row.get("description") or "").strip()
        if desc:
            node_claims.setdefault(ekey, []).append(
                {
                    "claim_id": row.get("claim_id"),
                    "description": desc,
                    "evidence_id": row.get("evidence_id"),
                }
            )

    # 1. Direct entity relationships from Neo4j.
    for row in raw["direct_rels"]:
        src_key = _register_node(row["src_labels"], row["src_props"], row["src_eid"])
        tgt_key = _register_node(row["tgt_labels"], row["tgt_props"], row["tgt_eid"])
        src_label = nodes_by_key[src_key]["label"]
        tgt_label = nodes_by_key[tgt_key]["label"]
        rel_type = row["rel_type"]
        summary = f"Neo4j knowledge graph relationship: {src_label} {rel_type.lower().replace('_', ' ')} {tgt_label}."
        _register_edge(src_key, tgt_key, rel_type, summary)

    # 2. Investment relationships from Neo4j.
    for row in raw["investments"]:
        src_key = _register_node(row["src_labels"], row["src_props"], row["src_eid"])
        tgt_key = _register_node(row["tgt_labels"], row["tgt_props"], row["tgt_eid"])
        inv_props = row["inv_props"] or {}
        amount = inv_props.get("amount_usd")
        date = inv_props.get("date")
        inv_type = inv_props.get("investment_type") or "Strategic investment"
        parts = [inv_type]
        if amount:
            parts.append(f"${amount:,.0f}" if isinstance(amount, (int, float)) else str(amount))
        if date:
            parts.append(f"({date})")
        src_label = nodes_by_key[src_key]["label"]
        tgt_label = nodes_by_key[tgt_key]["label"]
        summary = f"{src_label} made an investment into {tgt_label}: {' '.join(parts)}."
        claim_item = {
            "id": inv_props.get("investment_id") or f"inv:{src_key}:{tgt_key}",
            "statement": summary,
            "evidence": inv_props.get("source_url") or "Neo4j investment record",
            "citation_index": _lookup_citation_index(None, inv_props.get("source_url"), None),
            "evidence_id": inv_props.get("investment_id"),
        }
        _register_edge(src_key, tgt_key, "INVESTED_IN", summary, claim_item)

    # 3. Claim-backed relationships between entities.
    for row in raw["claim_rels"]:
        src_key = _register_node(row["src_labels"], row["src_props"], row["src_eid"])
        tgt_key = _register_node(row["tgt_labels"], row["tgt_props"], row["tgt_eid"])
        predicate = (row.get("predicate") or "RELATED_TO").strip()
        desc = (row.get("description") or "").strip()
        ev_text = (row.get("evidence_text") or "").strip()
        cid = row.get("claim_id") or f"claim:{src_key}:{tgt_key}"
        cit_idx = _lookup_citation_index(row.get("source_id"), row.get("source_url"), row.get("source_title"))
        claim_item = {
            "id": cid,
            "statement": desc or f"{nodes_by_key[src_key]['label']} {predicate} {nodes_by_key[tgt_key]['label']}",
            "evidence": ev_text or desc,
            "citation_index": cit_idx,
            "evidence_id": row.get("evidence_id"),
        }
        _register_edge(src_key, tgt_key, predicate, desc or claim_item["statement"], claim_item)

    # 4. Entity-to-Source provenance links from Neo4j.
    for row in raw["source_links"]:
        ekey = _register_node(row["entity_labels"], row["entity_props"], row["entity_eid"])
        skey = _register_node(row["src_labels"], row["src_props"], row["src_eid"])
        src_props = row["src_props"] or {}
        cit_idx = _lookup_citation_index(
            src_props.get("source_id"), src_props.get("url"), src_props.get("title")
        )
        desc = (row.get("description") or "").strip()
        ev_text = (row.get("evidence_text") or "").strip()
        cid = row.get("claim_id") or row.get("evidence_id") or f"ev:{ekey}:{skey}"
        claim_item = {
            "id": cid,
            "statement": desc or f"Evidence extracted for {nodes_by_key[ekey]['label']}",
            "evidence": ev_text or desc,
            "citation_index": cit_idx,
            "evidence_id": row.get("evidence_id"),
        }
        _register_edge(
            ekey,
            skey,
            "DOCUMENTED_IN",
            f"Claims and evidence for {nodes_by_key[ekey]['label']} are documented in {nodes_by_key[skey]['label']}.",
            claim_item,
        )

    # Enrich node descriptions with claim counts if description is generic.
    for key, node in nodes_by_key.items():
        claims_for_node = node_claims.get(key, [])
        if claims_for_node:
            unique_descs: list[str] = []
            for c in claims_for_node:
                if c["description"] not in unique_descs:
                    unique_descs.append(c["description"])
            if len(node["description"]) < 45:
                node["description"] = " ".join(unique_descs[:2])
            node["attributes"].append({"label": "Linked Claims", "value": str(len(unique_descs))})

    # Boost direct neighbors of explicit query entities so core relationships
    # (e.g. NVIDIA -> AMD, NVIDIA -> Santa Clara, NVIDIA -> NVIDIA AI Software)
    # are prioritized over distant secondary sources.
    for edge in edges_by_key.values():
        if edge["source"] in raw["query_canonical_keys"] and edge["target"] in nodes_by_key:
            if nodes_by_key[edge["target"]]["_priority"] == 1.0:
                nodes_by_key[edge["target"]]["_priority"] = 1.7
        if edge["target"] in raw["query_canonical_keys"] and edge["source"] in nodes_by_key:
            if nodes_by_key[edge["source"]]["_priority"] == 1.0:
                nodes_by_key[edge["source"]]["_priority"] = 1.7

    # Prioritize and cap nodes so the interactive SVG graph stays crisp and readable.
    ranked_nodes = sorted(
        nodes_by_key.values(),
        key=lambda n: (
            n["_priority"],
            sum(1 for e in edges_by_key.values() if e["source"] == n["id"] or e["target"] == n["id"]),
        ),
        reverse=True,
    )
    selected_nodes = ranked_nodes[:20]
    selected_ids = {n["id"] for n in selected_nodes}

    selected_edges = [
        {k: v for k, v in edge.items() if k != "_seen_claim_ids"}
        for edge in edges_by_key.values()
        if edge["source"] in selected_ids and edge["target"] in selected_ids
    ]
    selected_edges.sort(key=lambda e: len(e["claims"]), reverse=True)
    selected_edges = selected_edges[:35]

    for node in selected_nodes:
        node.pop("_priority", None)

    _compute_graph_layout(selected_nodes, selected_edges, raw["seed_canonical_keys"])

    return {
        "report_id": report_id,
        "query_focus": query,
        "nodes": selected_nodes,
        "edges": selected_edges,
    }


def _build_role_or_sector(primary: str, props: dict[str, Any]) -> str:
    if primary == "company":
        return props.get("industry") or "Company"
    if primary == "product":
        return props.get("type") or "Technology / Product"
    if primary == "person":
        return props.get("title") or "Executive / Researcher"
    if primary == "location":
        return "Headquarters Location"
    if primary == "source":
        return _format_source_type(props.get("source_type"))
    return "Entity"


def _build_origin(primary: str, props: dict[str, Any]) -> str:
    if primary == "location":
        return props.get("country") or "Global"
    if primary == "source":
        return props.get("publisher") or _extract_domain(props.get("url"))
    return props.get("source_url") and _extract_domain(props.get("source_url")) or "Neo4j Knowledge Graph"


def _build_description(primary: str, props: dict[str, Any], label: str) -> str:
    if props.get("description"):
        return str(props["description"]).strip()
    if primary == "company":
        ind = props.get("industry")
        return f"{label} ({ind})." if ind else f"Company entity {label} in the Neo4j knowledge graph."
    if primary == "product":
        ptype = props.get("type")
        return f"{label} ({ptype})." if ptype else f"Technology/product entity {label} in the Neo4j knowledge graph."
    if primary == "person":
        title = props.get("title")
        return f"{label}, {title}." if title else f"Person entity {label} in the Neo4j knowledge graph."
    if primary == "location":
        return f"Geographic location: {label}."
    if primary == "source":
        pub = props.get("publisher") or "Unknown publisher"
        pub_at = props.get("published_at") or props.get("accessed_at") or ""
        return f"Source document published by {pub}" + (f" ({pub_at})." if pub_at else ".")
    return f"Neo4j entity: {label}."


def _build_attributes(primary: str, props: dict[str, Any]) -> list[dict[str, str]]:
    attrs: list[dict[str, str]] = []
    if primary == "company" and props.get("company_id"):
        attrs.append({"label": "Entity ID", "value": str(props["company_id"])})
    if primary == "product" and props.get("product_id"):
        attrs.append({"label": "Product ID", "value": str(props["product_id"])})
    if primary == "person" and props.get("person_id"):
        attrs.append({"label": "Person ID", "value": str(props["person_id"])})
    if primary == "source":
        if props.get("published_at"):
            attrs.append({"label": "Published", "value": str(props["published_at"])})
        if props.get("publisher"):
            attrs.append({"label": "Publisher", "value": str(props["publisher"])})
    return attrs[:4]
