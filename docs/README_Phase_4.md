# AURIX — Phase 4: LLM Extraction and Knowledge Graph Persistence

## Objective
Turn ingested document chunks into structured knowledge and persist that knowledge in Neo4j with links back to supporting evidence and original sources.

## What was built

### 1. LLM-based extraction

- Integrated the Google GenAI SDK and configured Gemini **2.5 Flash** for extraction.
- Implemented extraction components for:
  - Entities: `Company`, `Person`, `Product`, `Location`, and `Investment`.
  - Relationships: typed links between explicitly mentioned entities.
  - Claims: structured statements with subject, predicate, object, description, and supporting evidence text.
- Added schemas and validation to reject malformed or unsupported extraction results.
- Added chunk-level and document-level orchestration so extracted results retain document, page, and chunk metadata.
- Required claim evidence text to be an exact substring of the source chunk. This checks that the quote is present; it does **not** by itself prove semantic entailment.

### 2. Neo4j persistence

Implemented mapping and writing components for:

- Entities, using normalized names and deterministic entity IDs.
- Relationships, using an allowlist of relationship types and matching existing graph entities.
- Claims, including support for endpoints represented as literal text when they do not resolve to graph entities.
- Evidence records, with document ID, chunk ID, page number, and evidence text.
- Source records, with document/source metadata.

The persistence layer connects the records through provenance relationships, including evidence-to-claim (`SUPPORTS`) and evidence-to-source (`EXTRACTED_FROM`) links.

### 3. Document-level persistence orchestration

Added a document persistence entry point that coordinates source, entity, relationship, claim, evidence, and provenance-link writers.

### 4. Integration against a real document

Tested the end-to-end extraction and persistence flow using NVIDIA's Q3 FY2027 investor presentation:

- PDF: `NVDA-F3Q27-Quarterly-Presentation.pdf`
- Document ID: `7688f8881a6226dce3212253076e7feb8cd63ed952f9aeea8e9a77c6bc939261`
- Selected pages: 3, 4, 9, and 11
- Verified that extracted entities, relationships, claims, evidence, and source links were written to Neo4j.
- Verified that evidence could be traversed to its supported claim and original source.
- The integration script completed successfully.

## Testing status

The project test suite reported **42 passing tests** (`42 passed`). The real Neo4j document-persistence integration test also completed successfully.

## Known limitations carried forward

- The document persistence orchestrator uses multiple transactions; the full document write is not yet atomic.
- Idempotency across repeated persistence calls has not been conclusively verified by comparing graph counts before and after an identical second call.
- Gemini extraction can vary between separate runs, so independently extracted claims may differ.
- Evidence substring validation confirms quote presence, not that the quote logically entails the claim.
- Entity alias resolution (for example, `Rubin` versus `Vera Rubin`) and richer normalization of financial facts remain future improvements.

These limitations do not block the next phase, but should be addressed as the system becomes more reliable.

## Outcome

Phase 4 established a working pipeline from PDF chunks to structured, evidence-linked knowledge in Neo4j. AURIX now has a populated knowledge base that a retrieval system can query.

## Not part of this phase

Neither conventional vector-based RAG nor Graph RAG retrieval and answer generation has been implemented yet. Embeddings, vector indexes, retrieval orchestration, and grounded natural-language responses belong to Phase 5.
