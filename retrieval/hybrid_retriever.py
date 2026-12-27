import logging

logger = logging.getLogger(__name__)

from retrieval.embedding_client import generate_embedding
from retrieval.vector_retriever import retrieve_similar_evidence, VECTOR_INDEX_NAME
from retrieval.graph_retriever import retrieve_claims_for_entity, retrieve_claims_for_entities, retrieve_claims_via_multi_hop
from retrieval.graph_expander import expand_evidence_contexts_batch
from retrieval.graph_retriever import retrieve_claims_by_keyword
from retrieval.query_processor import extract_keywords
from retrieval.reranker import rerank_evidence

# Hard limits for candidate selection
MAX_CANDIDATE_POOL = 50
MAX_VECTOR_SLOTS = 15
MAX_KEYWORD_SLOTS = 35

# Grammatical stop words excluded when extracting entity-like tokens from
# keyword-retrieved claims.  Domain terms (revenue, product, company, ...) are
# deliberately NOT stop words so a claim clearly about a non-requested company
# can still be detected via its capitalised entity token.
_KEYWORD_STOP_WORDS = {
    "the", "this", "that", "these", "those", "how", "what", "when", "where", "why",
    "who", "is", "are", "was", "were", "do", "does", "did", "will", "would", "could",
    "should", "can", "may", "might", "in", "on", "at", "to", "for", "of", "with",
    "by", "from", "as", "and", "or", "but", "not", "no", "yes", "if", "then", "else",
    "while", "before", "after", "during", "about", "into", "through", "over", "under",
    "again", "further", "once",
}
# Bounded multi-hop: at most this many entity-to-entity hops, and at most this
# many multi-hop candidate records, to keep traversal and rerank cost bounded.
MAX_MULTI_HOP_HOPS = 2
MAX_MULTI_HOP_RESULTS = 50

# Retrieval-method tags produced by each channel, mapped to the public channel
# labels used for observability breakdowns.  Graph-derived evidence carries
# "entity", "multi_hop" or "keyword" (never a method literally named "graph"),
# so channel classification must recognize these as graph channel members
# instead of relying on substring matching against "graph".
GRAPH_CHANNEL_METHODS = {"graph", "entity", "multi_hop", "keyword"}
VECTOR_CHANNEL_METHODS = {"vector"}
WEB_CHANNEL_METHODS = {"web", "tavily"}


def evidence_channels(evidence: dict) -> set[str]:
    """Return the public channel labels for an evidence record.

    Normalizes retrieval-method tags (e.g. "entity", "multi_hop",
    "keyword") into channel labels so graph-sourced evidence is counted as
    "graph" even though it never carries a method literally named "graph".
    Purely observational: does not alter the stored retrieval_methods.
    """
    methods = {str(m).lower() for m in (evidence.get("retrieval_methods") or [])}
    channels: set[str] = set()
    if methods & GRAPH_CHANNEL_METHODS:
        channels.add("graph")
    if methods & VECTOR_CHANNEL_METHODS:
        channels.add("vector")
    if methods & WEB_CHANNEL_METHODS:
        channels.add("web")
    return channels


def _claims_to_evidence_records(claims: dict) -> list[dict]:
    """Convert keyword/entity claim records to evidence-like records for reranking.

    Each claim already references an evidence_id and contains evidence_text,
    source metadata, and claim details. We convert them to the same structure
    expected by rerank_evidence(). The returned list is keyed by evidence_id so
    the candidate pool never contains duplicate evidence: multiple claims that
    share one evidence are collapsed into a single record whose expanded_context
    lists every claim (preserving entity attribution and provenance).
    Claims without an evidence_id are retained and keyed by their claim_id so no
    keyword/entity hit is silently dropped.
    """
    by_eid: dict = {}
    order: list[str] = []
    for claim_id, claim in claims.items():
        # The merged dict is keyed by claim_id (or evidence_id); carry that key
        # as the claim_id when the record does not embed it.
        cid = claim.get("claim_id") or claim_id
        eid = claim.get("evidence_id")
        if not eid:
            # No evidence link: keep it addressable by claim_id so it is not
            # silently dropped (keyword hits always carry an evidence_id in
            # practice, but be defensive).
            eid = cid
        if eid not in by_eid:
            by_eid[eid] = {
                "evidence_id": eid,
                "text": claim.get("evidence_text") or "",
                "expanded_context": {
                    "evidence_text": claim.get("evidence_text") or "",
                    "claims": [],
                    "sources": [],
                },
                "source_title": claim.get("source_title"),
                "source_url": claim.get("source_url"),
                "retrieval_methods": list(claim.get("retrieval_methods") or []),
                "entity_names": list(claim.get("entity_names") or []),
                "_claims": [],
            }
            order.append(eid)
        rec = by_eid[eid]
        if claim.get("evidence_text") and not rec["text"]:
            rec["text"] = claim["evidence_text"]
        if claim.get("source_title") or claim.get("source_url"):
            if not rec.get("source_title"):
                rec["source_title"] = claim.get("source_title")
            if not rec.get("source_url"):
                rec["source_url"] = claim.get("source_url")
        methods = rec["retrieval_methods"]
        for m in (claim.get("retrieval_methods") or []):
            if m not in methods:
                methods.append(m)
        ents = rec["entity_names"]
        for e in (claim.get("entity_names") or []):
            if e not in ents:
                ents.append(e)
        rec["_claims"].append(claim)
    # Build the public records: attach all claims to expanded_context so no
    # claim/evidence attribution is lost.
    records = []
    for eid in order:
        rec = by_eid[eid]
        claims_list = []
        sources = []
        for c in rec["_claims"]:
            claims_list.append({
                "claim_id": cid,
                "description": c.get("description"),
                "predicate": c.get("predicate"),
                "subject": c.get("subject"),
                "object": c.get("object"),
                "source_title": c.get("source_title"),
                "source_url": c.get("source_url"),
                "page_number": c.get("page_number"),
                "publisher": c.get("publisher"),
                "published_date": c.get("published_date"),
            })
            src = c.get("source_title") or c.get("source_url")
            if src and not any(s.get("source_title") == c.get("source_title") or s.get("source_url") == c.get("source_url") for s in sources):
                sources.append({
                    "source_title": c.get("source_title"),
                    "source_url": c.get("source_url"),
                    "publisher": c.get("publisher"),
                    "published_at": c.get("published_date"),
                })
        rec["expanded_context"]["claims"] = claims_list
        rec["expanded_context"]["sources"] = sources
        rec.pop("_claims", None)
        records.append(rec)
    return records


def _select_balanced_candidates(vector_evidences: list[dict], claim_evidences: list[dict]) -> list[dict]:
    """Select up to MAX_CANDIDATE_POOL candidates with balanced allocation.

    Allocation policy:
    - Up to MAX_VECTOR_SLOTS (15) for vector evidence
    - Up to MAX_KEYWORD_SLOTS (35) for keyword/entity evidence
    - If one category has fewer than its allocation, the other may use remaining capacity up to its hard cap
    - Deduplication by evidence_id: vector records take precedence, retrieval_methods merged
    - Selection within each category preserves existing order (vector already score-sorted)
    """
    # Initial allocation (respecting hard caps)
    vector_count = min(len(vector_evidences), MAX_VECTOR_SLOTS)
    keyword_count = min(len(claim_evidences), MAX_KEYWORD_SLOTS)

    # If one category underfills, allow the other to use remaining capacity up to its hard cap
    remaining_capacity = MAX_CANDIDATE_POOL - (vector_count + keyword_count)
    if remaining_capacity > 0:
        # Check if category is below its HARD CAP (not just its current allocation)
        vector_below_cap = vector_count < MAX_VECTOR_SLOTS
        keyword_below_cap = keyword_count < MAX_KEYWORD_SLOTS

        if vector_below_cap and keyword_below_cap:
            # Both can borrow - split remaining capacity
            extra_per = remaining_capacity // 2
            vector_extra = min(len(vector_evidences) - vector_count, extra_per, MAX_VECTOR_SLOTS - vector_count)
            keyword_extra = min(len(claim_evidences) - keyword_count, remaining_capacity - vector_extra, MAX_KEYWORD_SLOTS - keyword_count)
            vector_count += vector_extra
            keyword_count += keyword_extra
        elif vector_below_cap:
            # Only vector can borrow
            extra = min(len(vector_evidences) - vector_count, remaining_capacity, MAX_VECTOR_SLOTS - vector_count)
            vector_count += extra
        elif keyword_below_cap:
            # Only keyword can borrow
            extra = min(len(claim_evidences) - keyword_count, remaining_capacity, MAX_KEYWORD_SLOTS - keyword_count)
            keyword_count += extra

    # Select the allocated number from each category
    selected_vector = vector_evidences[:vector_count]
    selected_keyword = claim_evidences[:keyword_count]

    # Deduplicate by evidence_id: vector takes precedence, merge retrieval_methods
    seen_ids = {}
    merged = []
    # Process vector first (takes precedence)
    for ev in selected_vector:
        eid = ev["evidence_id"]
        seen_ids[eid] = ev
        merged.append(ev)
    # Process keyword: merge methods if duplicate, otherwise add
    for ev in selected_keyword:
        eid = ev["evidence_id"]
        if eid in seen_ids:
            # Merge retrieval_methods
            existing = seen_ids[eid]
            existing_methods = set(existing.get("retrieval_methods", []))
            new_methods = set(ev.get("retrieval_methods", []))
            existing["retrieval_methods"] = list(existing_methods | new_methods)
        else:
            seen_ids[eid] = ev
            merged.append(ev)

    return merged


def _dedupe_claims_by_evidence(merged_claims: dict) -> dict:
    """Deduplicate claim records by evidence_id, merging entity attribution.

    Returns a dict keyed by claim_id (first claim_id encountered per evidence)
    so downstream callers keep working with the claim_id keying, while the
    candidate pool never contains duplicate evidence. ``entity_names`` and
    ``retrieval_methods`` are merged across duplicates so evidence reachable
    from multiple entities is represented once but reflects all entities.
    """
    by_eid: dict[str, dict] = {}
    order: list[tuple[str, str]] = []
    for claim_id, claim in merged_claims.items():
        eid = claim.get("evidence_id") or claim_id
        if eid not in by_eid:
            by_eid[eid] = dict(claim)
            by_eid[eid]["entity_names"] = list(claim.get("entity_names") or [])
            by_eid[eid]["retrieval_methods"] = list(claim.get("retrieval_methods") or [])
            order.append((claim_id, eid))
        else:
            existing = by_eid[eid]
            existing["entity_names"] = list(dict.fromkeys(
                (existing.get("entity_names") or []) + (claim.get("entity_names") or [])
            ))
            methods = list(existing.get("retrieval_methods") or [])
            for m in (claim.get("retrieval_methods") or []):
                if m not in methods:
                    methods.append(m)
            existing["retrieval_methods"] = methods
    result: dict = {}
    for claim_id, eid in order:
        result[claim_id] = by_eid[eid]
    return result


def _select_entity_diverse_candidates(
    claim_evidences: list[dict],
    max_claim_slots: int,
) -> list[dict]:
    """Select claim candidates with at least one per entity when possible.

    Ensures a task with multiple entities is not dominated by evidence from a
    single entity. Preserves existing score order within each entity.
    """
    if not claim_evidences:
        return []

    by_entity: dict[str, list[dict]] = {}
    no_entity: list[dict] = []
    for ev in claim_evidences:
        names = ev.get("entity_names") or []
        if names:
            # Attribute to the first entity for bucket selection; evidence
            # tied to several entities is still counted once per bucket.
            by_entity.setdefault(str(names[0]), []).append(ev)
        else:
            no_entity.append(ev)

    selected: list[dict] = []
    seen_ids = set()
    # Round-robin across entities so each entity contributes before any one
    # entity is exhausted, up to the hard slot cap.
    buckets = list(by_entity.values())
    index = 0
    while len(selected) < max_claim_slots and (buckets or no_entity):
        progressed = False
        # Take one from each non-empty bucket in rotation, then fill no_entity.
        for bucket in buckets:
            if len(selected) >= max_claim_slots:
                break
            if index < len(bucket):
                ev = bucket[index]
                if ev["evidence_id"] not in seen_ids:
                    selected.append(ev)
                    seen_ids.add(ev["evidence_id"])
                    progressed = True
        if index < len(no_entity) and len(selected) < max_claim_slots:
            ev = no_entity[index]
            if ev["evidence_id"] not in seen_ids:
                selected.append(ev)
                seen_ids.add(ev["evidence_id"])
                progressed = True
        if not progressed:
            break
        index += 1

    return selected[:max_claim_slots]


def _keyword_claim_relevant(claim: dict, entity_set: set[str]) -> bool:
    """Return True if a keyword claim concerns a requested entity or is ambiguous.

    Excludes claims whose subject or object clearly names a non-requested
    company without mentioning any requested entity.  Preserves ambiguous
    evidence (no clear subject/object entity) and claims about requested
    entities, so potentially relevant information is not aggressively
    discarded.  Description text is not scanned for entity names because
    capitalised words there are often adjectives or sentence-starters, not
    company names.
    """
    if not entity_set:
        return True

    subject = str(claim.get("subject") or "").strip()
    obj = str(claim.get("object") or "").strip()

    # Collect capitalised entity-like tokens from subject and object only.
    import re

    mentioned: set[str] = set()
    for field in (subject, obj):
        for match in re.finditer(
            r"\b([A-Z][a-zA-Z]+(?:\s+[A-Z][a-zA-Z]+)*)\b", field
        ):
            token = match.group(1).lower()
            if token not in _KEYWORD_STOP_WORDS:
                mentioned.add(token)
        for match in re.finditer(r"\b([A-Z][a-zA-Z]+)\b", field):
            token = match.group(1).lower()
            if token not in _KEYWORD_STOP_WORDS:
                mentioned.add(token)

    # If any requested entity appears in subject/object, the claim is relevant.
    if any(qe in subject.lower() or qe in obj.lower() for qe in entity_set):
        return True

    # Claim clearly names non-requested entities in subject/object and no
    # requested entities -> exclude.
    non_requested = mentioned - entity_set
    if non_requested:
        return False

    return True


def _safe_execute_read(session, fn, *args, **kwargs):
    """Run a single Neo4j read and return ``(result, error)``.
    """
    try:
        return session.execute_read(fn, *args, **kwargs), None
    except Exception as exc:  # noqa: BLE001 - captured per channel
        return None, exc


def hybrid_retrieve(
    driver,
    client,
    query: str,
    entity_name: str = None,
    entity_names: list[str] | None = None,
    limit: int = 15,
) -> dict:
    channel_errors: dict[str, str | None] = {
        "embedding": None,
        "vector": None,
        "graph_entity": None,
        "graph_multi_hop": None,
        "graph_keyword": None,
        "expand": None,
        "rerank": None,
    }

    # Query embedding is only needed for the vector channel.  If it is
    # unavailable or malformed (empty/non-finite/non-numeric) we still run graph
    # retrieval (which does not need it) and record a vector-channel error.
    try:
        query_embedding = generate_embedding(client, query, "RETRIEVAL_QUERY")
        # Validate before use: an empty/invalid query vector must not reach the
        # index (it would error there).  On failure we skip the vector channel
        # but continue with graph retrieval.
        from retrieval.vector_retriever import _validate_query_vector

        query_embedding = _validate_query_vector(query_embedding)
    except Exception as exc:  # noqa: BLE001 - embedding channel only
        channel_errors["embedding"] = str(exc)
        query_embedding = None

    # Resolve the effective entity list: explicit multi-entity list takes
    # precedence; fall back to a single entity_name for backward compatibility.
    names = list(entity_names) if entity_names else ([entity_name] if entity_name else None)
    entity_names_lower = None
    if names:
        entity_names_lower = [n.strip().lower() for n in names if n and n.strip()]

    with driver.session() as session:
        # ---- Vector channel (independent of graph) ----
        evidences = []
        if query_embedding is not None:
            evidences, vec_err = _safe_execute_read(
                session, retrieve_similar_evidence, query_embedding, limit
            )
            if vec_err is not None:
                channel_errors["vector"] = str(vec_err)
                evidences = []
                logger.warning("vector_retrieve_failed error=%s", vec_err)
            elif not evidences:
                logger.info("vector_retrieve_empty index=%s", VECTOR_INDEX_NAME)
            else:
                logger.info(
                    "vector_retrieve_returned index=%s count=%s evidence_ids=%s",
                    VECTOR_INDEX_NAME,
                    len(evidences),
                    [e.get("evidence_id") for e in evidences],
                )
        else:
            channel_errors["vector"] = "query embedding unavailable; vector retrieval skipped"
            logger.warning("vector_retrieve_skipped reason=%s", channel_errors["vector"])

        # ---- Graph channel (independent of vector) ----
        claims_for_entity = []
        if names:
            if len(names) == 1 and not entity_names:
                # Single-entity fast path preserves the original query shape.
                # Tag each row with the requested entity so structural
                # attribution is exact (the Cypher returns only this entity's rows).
                requested = names[0]
                logger.info("graph_retrieve entity_invoked entity=%s", requested)
                claims_for_entity, err = _safe_execute_read(
                    session, retrieve_claims_for_entity, requested
                )
                if err is not None:
                    channel_errors["graph_entity"] = str(err)
                    claims_for_entity = []
                    logger.warning(
                        "graph_retrieve entity_failed entity=%s error=%s",
                        requested, err,
                    )
                else:
                    logger.info(
                        "graph_retrieve entity_returned entity=%s count=%s evidence_ids=%s",
                        requested, len(claims_for_entity or []),
                        [c.get("evidence_id") for c in (claims_for_entity or [])],
                    )
                    claims_for_entity = [
                        {**c, "entity_names": [requested]}
                        for c in (claims_for_entity or [])
                    ]
            else:
                # Multi-entity: one query matching any entity, deduped below.
                logger.info("graph_retrieve entity_invoked entities=%s", names)
                claims_for_entity, err = _safe_execute_read(
                    session, retrieve_claims_for_entities, names
                )
                if err is not None:
                    channel_errors["graph_entity"] = str(err)
                    claims_for_entity = []
                    logger.warning(
                        "graph_retrieve entity_failed entities=%s error=%s",
                        names, err,
                    )
                else:
                    logger.info(
                        "graph_retrieve entity_returned entities=%s count=%s evidence_ids=%s",
                        names, len(claims_for_entity or []),
                        [c.get("evidence_id") for c in (claims_for_entity or [])],
                    )

        # Bounded multi-hop traversal (only when entities are provided) to
        # reach evidence via company -> product -> claim -> evidence and
        # related entity hops. Results are merged with single-hop results.
        multi_hop_claims = []
        if names:
            logger.info("graph_retrieve multi_hop_invoked entities=%s", names)
            multi_hop_claims, err = _safe_execute_read(
                session,
                retrieve_claims_via_multi_hop,
                names,
                max_hops=MAX_MULTI_HOP_HOPS,
                max_results=MAX_MULTI_HOP_RESULTS,
            )
            if err is not None:
                channel_errors["graph_multi_hop"] = str(err)
                multi_hop_claims = []
                logger.warning(
                    "graph_retrieve multi_hop_failed entities=%s error=%s",
                    names, err,
                )
            else:
                logger.info(
                    "graph_retrieve multi_hop_returned entities=%s count=%s evidence_ids=%s",
                    names, len(multi_hop_claims or []),
                    [c.get("evidence_id") for c in (multi_hop_claims or [])],
                )

        # Batch-expand all evidence contexts in a single Neo4j query
        # instead of one round-trip per evidence.
        evidence_ids = [e["evidence_id"] for e in evidences]
        expanded_map = {}
        if evidence_ids:
            expanded_map, err = _safe_execute_read(
                session, expand_evidence_contexts_batch, evidence_ids
            )
            if err is not None:
                channel_errors["expand"] = str(err)
                expanded_map = {}

        list_of_words = extract_keywords(query)
        cl = []
        for l in list_of_words:
            logger.info("graph_retrieve keyword_invoked keyword=%s", l)
            claim, err = _safe_execute_read(session, retrieve_claims_by_keyword, l)
            if err is not None:
                channel_errors["graph_keyword"] = (
                    (channel_errors["graph_keyword"] + "; " if channel_errors["graph_keyword"] else "")
                    + str(err)
                )
                claim = []
                logger.warning("graph_retrieve keyword_failed keyword=%s error=%s", l, err)
            else:
                logger.info(
                    "graph_retrieve keyword_returned keyword=%s count=%s evidence_ids=%s",
                    l, len(claim or []),
                    [c.get("evidence_id") for c in (claim or [])],
                )
            cl.append(claim)

    # Build evidence records from vector retrieval
    res = {}
    for e in evidences:
        res[e["evidence_id"]] = e
        res[e["evidence_id"]]["retrieval_methods"] = ["vector"]

    for eid, expanded in expanded_map.items():
        if eid in res:
            res[eid]["expanded_context"] = expanded
        else:
            res[eid] = {
                "evidence_id": eid,
                "expanded_context": expanded
            }

    # Build merged claims from entity, multi-hop and keyword retrieval.
    # Deduplicate by evidence_id (then claim_id) and merge entity_names so
    # evidence reachable from multiple entities is represented once.
    merged_claims: dict = {}

    def _add_claims(records, method):
        for claim in records or []:
            claim_id = claim.get("claim_id")
            if not claim_id:
                continue
            # Evidence_id is the preferred dedup key; fall back to claim_id
            # so claims without an evidence_id (e.g. keyword hits) are not
            # silently dropped.
            eid = claim.get("evidence_id") or claim_id
            entities = claim.get("entity_names") or []
            if claim_id in merged_claims:
                existing = merged_claims[claim_id]
                existing["entity_names"] = list(dict.fromkeys(
                    (existing.get("entity_names") or []) + list(entities)
                ))
                methods = list(existing.get("retrieval_methods", []))
                if method not in methods:
                    methods.append(method)
                existing["retrieval_methods"] = methods
            else:
                merged_claims[claim_id] = {
                    **claim,
                    "retrieval_methods": [method],
                    "entity_names": list(entities),
                }

    # Entity-based single/multi-hop claims: keep every claim that is structurally
    # attributable to a requested entity, regardless of whether its free text
    # happens to contain a query token. The keyword filter is applied only as a
    # tie-breaker for claims that have no entity attribution at all (e.g.
    # keyword-only hits), so entity claims are never discarded because the
    # query wording differs from the claim phrasing.
    entity_key = {n.strip().lower() for n in (names or []) if n and n.strip()}
    keyword_tokens = list_of_words

    def _claim_entities(claim) -> set[str]:
        ents = {str(e).strip().lower() for e in (claim.get("entity_names") or []) if e}
        if ents:
            return ents
        # No entity_names: fall back to subject/object text (multi-hop rows).
        subj = str(claim.get("subject") or "").strip().lower()
        obj = str(claim.get("object") or "").strip().lower()
        return {x for x in (subj, obj) if x}

    for claim in claims_for_entity:
        ents = _claim_entities(claim)
        structurally_attributed = bool(ents & entity_key)
        if structurally_attributed:
            _add_claims([claim], "entity")
            continue
        # No structural attribution: apply the keyword filter as before so
        # unrelated keyword noise is not promoted to the entity path.
        claim_text = (claim.get("description") or "").lower()
        if keyword_tokens and not any(
            word in claim_text for word in keyword_tokens
        ):
            continue
        _add_claims([claim], "entity")

    for claim in multi_hop_claims:
        _add_claims([claim], "multi_hop")

    # Keyword claims: exclude clearly unrelated-company claims while
    # preserving ambiguous and on-entity evidence.
    for c1 in cl:
        for c in c1:
            if entity_key and not _keyword_claim_relevant(c, entity_key):
                continue
            _add_claims([c], "keyword")

    # Final dedup by evidence_id merging entity attribution.
    merged_claims = _dedupe_claims_by_evidence(merged_claims)

    # Convert keyword/entity/multi-hop claims to evidence records for reranking
    claim_evidences = _claims_to_evidence_records(merged_claims)

    # Preserve entity diversity in the claim candidate pool before the
    # vector/keyword balance so multiple entities are represented.
    if claim_evidences and names and len(names) > 1:
        claim_evidences = _select_entity_diverse_candidates(
            claim_evidences, min(MAX_KEYWORD_SLOTS, len(claim_evidences))
        )

    # Observability: pre-merge/dedup channel counts (unique evidence IDs).
    def _channel_ids(records):
        ids = set()
        for rec in records:
            eid = str(rec.get("evidence_id") or "")
            if eid:
                ids.add(eid)
        return ids

    _pre_graph = _channel_ids(claim_evidences)
    _pre_vector = _channel_ids(vector_evidences) if "vector_evidences" in globals() else set()
    # vector_evidences is assigned immediately below; compute from res
    _pre_vector = _channel_ids(list(res.values()))
    logger.info(
        "hybrid_retrieve_pre_merge unique_total=%s graph=%s vector=%s overlap=%s",
        len(_pre_graph | _pre_vector), len(_pre_graph), len(_pre_vector),
        len(_pre_graph & _pre_vector),
    )

    # Priority 3: stable ordering before category slicing and the reranker
    # input cap. Preserve relevance (score desc); evidence_id is only a
    # tiebreaker. None scores sort last within their own category so claim
    # records (which carry no retrieval score yet) remain deterministic.
    def _stable_order(records):
        def _key(ev):
            raw = ev.get("score")
            if raw is None:
                raw = ev.get("vector_score")
            try:
                score = float(raw)
            except (TypeError, ValueError):
                score = float("-inf")
            return (-score, str(ev.get("evidence_id") or ""))
        return sorted(records, key=_key)

    # Select balanced candidates with hard pool limit
    vector_evidences = _stable_order(list(res.values()))
    claim_evidences = _stable_order(claim_evidences)
    all_candidates = _select_balanced_candidates(vector_evidences, claim_evidences)

    # Reranking is a best-effort enhancement. If it fails (e.g. embedding
    # provider unavailable), still return the retrieved candidates so no
    # evidence is discarded.
    try:
        ranked_evidences = rerank_evidence(
            client,
            query,
            all_candidates,
            limit
        )
    except Exception as exc:  # noqa: BLE001 - rerank enhancement only
        channel_errors["rerank"] = str(exc)
        ranked_evidences = all_candidates

    # Channel breakdown by evidence_id (dedup by evidence_id; do not
    # double-count multi-channel items).
    channel_sets: dict[str, set[str]] = {
        "graph": set(), "vector": set(), "web": set(),
    }
    for ev in ranked_evidences:
        eid = str(ev.get("evidence_id") or "")
        if not eid:
            continue
        for channel in evidence_channels(ev):
            channel_sets[channel].add(eid)
    all_ids = set().union(*channel_sets.values()) if channel_sets else set()
    graph_only = channel_sets["graph"] - channel_sets["vector"] - channel_sets["web"]
    vector_only = channel_sets["vector"] - channel_sets["graph"] - channel_sets["web"]
    web_only = channel_sets["web"] - channel_sets["graph"] - channel_sets["vector"]
    multi_ids = {
        eid for ch in channel_sets.values()
        for eid in ch
        if sum(eid in cs for cs in channel_sets.values()) > 1
    }
    logger.info(
        "hybrid_retrieve breakdown graph_only=%s vector_only=%s web_only=%s multi=%s total=%s",
        sorted(graph_only), sorted(vector_only), sorted(web_only),
        sorted(multi_ids), len(all_ids),
    )
    logger.info(
        "hybrid_retrieve_post_selection unique_total=%s graph_members=%s vector_members=%s web_members=%s multi_members=%s",
        len(all_ids), len(channel_sets["graph"]), len(channel_sets["vector"]),
        len(channel_sets["web"]), len(multi_ids),
    )
    logger.info(
        "hybrid_retrieve summary query=%s vector=%s graph=%s candidates=%s ranked=%s errors=%s",
        query,
        len(evidences),
        len(claim_evidences),
        len(all_candidates),
        len(ranked_evidences),
        channel_errors,
    )
    return {
        "query": query,
        "evidences": ranked_evidences,
        "claims": merged_claims,
        "channel_errors": channel_errors,
    }
