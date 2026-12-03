# AURIX — Phase 2: Evidence and Provenance Model

## Objective
Extend the initial knowledge graph with a provenance layer so that important claims can be connected to the evidence and sources that support them.

## What was built

- Designed the provenance data model around three additional node types:
  - `Claim` — a statement about an entity or entities.
  - `Evidence` — the supporting text or direct quotation for a claim.
  - `Source` — the original document or source from which evidence was obtained.
- Added graph links to represent provenance:
  - `(subject)-[:SUBJECT_OF]->(claim)`
  - `(claim)-[:OBJECT_OF]->(object)`
  - `(evidence)-[:SUPPORTS]->(claim)`
  - `(evidence)-[:EXTRACTED_FROM]->(source)`
- Added uniqueness constraints for provenance identifiers to reduce duplicate claim, evidence, and source nodes.
- Seeded and checked an initial provenance example containing **7 claims, 7 evidence records, and 6 source records**.
- Created Cypher scripts for the provenance schema, seed data, and verification.
- Documented the provenance model and began auditing claims against their sources.

## Claim audit approach

The audit workflow considered:

1. Whether the source was valid.
2. Whether the quoted evidence accurately appeared in that source.
3. Whether the evidence supported the claim.
4. Whether the claim's timing was accurate where relevant.

One initial claim was checked against an official Anthropic source; the remaining seeded claims were still pending audit at that point. The status convention included values such as `source_verified`, alongside metadata such as announcement dates, direct quotes, and source-section information.

## Outcome

Phase 2 added traceability to the graph. AURIX could represent not only entities and their relationships, but also claims and the evidence/source trail associated with those claims.

## Not part of this phase

Automated PDF ingestion, LLM extraction, semantic retrieval, vector search, and natural-language question answering were left for later phases.
