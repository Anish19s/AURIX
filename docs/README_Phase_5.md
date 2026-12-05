# Phase 5 — Graph RAG Retrieval

**Status:** Complete  
**Project:** AURIX  
**Objective:** Build a hybrid retrieval system that combines knowledge graph retrieval, semantic vector search, graph context expansion, and LLM-based reranking to retrieve evidence-backed information.

---

## 1. Overview

Phase 5 implemented the Graph RAG retrieval pipeline for AURIX.

The system retrieves relevant evidence from the Neo4j knowledge graph using multiple retrieval strategies, enriches retrieved evidence with connected claims and source information, and reranks the results using Gemini.

The objective is to retrieve not just textually similar passages, but evidence connected to structured company intelligence and its provenance.

## 2. Technology Stack

- **Neo4j Aura:** Knowledge graph and vector storage
- **Google Gemini API:** Embedding generation and LLM-based reranking
- **Embedding model:** `gemini-embedding-001`
- **Embedding dimensionality:** 768
- **Text generation model:** `gemini-2.5-flash`
- **Python:** Retrieval pipeline implementation
- **Pytest:** Unit testing

## 3. Implementation

### 5.1 — Graph Inspection and Preparation

Inspected the existing Neo4j knowledge graph to understand its schema, relationships, and provenance structure.

Key graph relationships used:

- `SUBJECT_OF`
- `OBJECT_OF`
- `SUPPORTS`
- `EXTRACTED_FROM`

The provenance structure connects:

`Entity → Claim → Evidence → Source`

This structure allows retrieved information to be traced back to its supporting evidence and original source.

### 5.2 — Graph Retrieval

Implemented `retrieval/graph_retriever.py`.

Functions:

- `retrieve_claims_for_entity(tx, entity_name)`
  - Retrieves claims associated with a specified entity.
  - Supports case-insensitive entity matching.
  - Returns claim descriptions, subjects, objects, evidence, and source metadata.

- `retrieve_claims_by_keyword(tx, keyword)`
  - Retrieves claims matching keywords in claim descriptions, predicates, or evidence text.
  - Filters out claims without associated evidence.

- `retrieve_claims_by_source(tx, source_title)`
  - Retrieves claims and evidence associated with a specified source.

### 5.3 — Embeddings and Vector Search

Implemented:

- `retrieval/embedding_client.py`
- `retrieval/embedding_pipeline.py`
- `retrieval/vector_retriever.py`

Generated embeddings for evidence passages using Google's `gemini-embedding-001` model.

Configuration:

| Parameter | Value |
|---|---|
| Model | `gemini-embedding-001` |
| Dimensions | 768 |
| Evidence task type | `RETRIEVAL_DOCUMENT` |
| Query task type | `RETRIEVAL_QUERY` |
| Similarity function | Cosine similarity |

Stored embeddings directly on Neo4j evidence nodes.

Created the Neo4j vector index:

`evidence_embedding_index`

The index enables semantic similarity retrieval, allowing the system to find relevant evidence even when the query and evidence use different wording.

**Integration result:** 50 evidence records embedded successfully, with zero failures. All stored embeddings were verified to have 768 dimensions.

### 5.4 — Graph Context Expansion

Implemented `retrieval/graph_expander.py`.

Function:

`expand_evidence_context(tx, evidence_id)`

For a retrieved evidence passage, the function retrieves:

- Associated claims
- Claim subjects and objects
- Other evidence supporting the same claims
- Original source metadata

This enriches isolated evidence passages with their surrounding knowledge graph context.

### 5.5 — Hybrid Retrieval

Implemented `retrieval/hybrid_retriever.py`.

Function:

`hybrid_retrieve(driver, client, query, entity_name=None, limit=5)`

The hybrid retriever combines:

1. **Vector retrieval:** Finds semantically similar evidence.
2. **Entity-based retrieval:** Retrieves claims associated with a specified entity.
3. **Keyword-based retrieval:** Finds claims matching extracted query keywords.
4. **Graph expansion:** Enriches retrieved evidence with connected claims and sources.
5. **Result merging:** Combines results while avoiding duplicate claim IDs and tracking retrieval methods.

The function returns:

- Original query
- Ranked evidence
- Retrieved claims and their retrieval methods

### 5.6 — LLM-Based Reranking

Implemented `retrieval/reranker.py`.

Function:

`rerank_evidence(client, query, evidences, limit=5)`

Gemini evaluates each retrieved evidence passage against the original query and assigns an integer relevance score from 0 to 10.

The evidence is sorted by reranking score, and the top results are returned.

Two different scores are retained:

- **Vector score:** Semantic similarity score returned by Neo4j.
- **Rerank score:** Gemini's relevance assessment.

This allows the system to improve result ordering beyond vector similarity alone.

### 5.7 — Retrieval Evaluation

Created:

- `tests/evaluation_queries.py`
- `scripts/evaluate_retrieval.py`

The evaluation script tests five representative queries:

1. How is NVIDIA expanding its AI infrastructure and computing capacity?
2. What is NVIDIA's relationship with Anthropic?
3. What is Anthropic doing to secure compute capacity?
4. What are NVIDIA's recent financial performance highlights?
5. What is Blackwell's role in NVIDIA's product roadmap?

The script executes the hybrid retrieval pipeline and displays:

- Retrieved evidence IDs
- Vector similarity scores
- Gemini reranking scores
- Evidence text
- Source metadata
- Number of retrieved claims

## 4. Evaluation Results

The evaluation successfully completed all five queries.

| Query | Claim count | Observation |
|---|---:|---|
| NVIDIA infrastructure | 19 | Relevant product and infrastructure evidence retrieved |
| NVIDIA–Anthropic relationship | 81 | Correct partnership evidence ranked first; claim precision needs improvement |
| Anthropic compute capacity | 9 | Amazon agreement securing up to 5 GW ranked first |
| NVIDIA financial performance | 81 | Retrieved evidence insufficiently focused on financial metrics |
| Blackwell product roadmap | 81 | Relevant Blackwell and Rubin evidence retrieved |

### Notable retrieval results

**NVIDIA–Anthropic partnership**

The system ranked the evidence describing the NVIDIA–Anthropic deep technology partnership first, with a Gemini reranking score of 10/10.

**Anthropic compute capacity**

The system ranked Anthropic's agreement with Amazon to secure up to 5 GW of compute capacity first, also scoring 10/10.

**Blackwell product roadmap**

The system retrieved evidence describing Blackwell's sustained strength and Rubin's product ramp, ranking the most relevant passage first.

These results demonstrate that the hybrid retrieval pipeline can retrieve and prioritize relevant evidence across different query types.

## 5. Testing

Unit tests were implemented for the retrieval components.

| Test file | Component |
|---|---|
| `tests/test_graph_retriever.py` | Graph retrieval |
| `tests/test_vector_retriever.py` | Vector retrieval |
| `tests/test_embedding_pipeline.py` | Embedding pipeline |
| `tests/test_graph_expander.py` | Graph context expansion |
| `tests/test_reranker.py` | LLM reranking |
| `tests/test_hybrid_retriever.py` | Hybrid retrieval |

The hybrid retriever test suite completed successfully:

```text
tests/test_hybrid_retriever.py::test_hybrid_retrieve PASSED
tests/test_hybrid_retriever.py::test_hybrid_retrieve_without_entity PASSED
tests/test_hybrid_retriever.py::test_hybrid_retrieve_deduplicates_keyword_claims PASSED

============================== 3 passed ==============================
```

Real Neo4j and Gemini integration tests were also performed for embedding generation, vector retrieval, graph expansion, and hybrid retrieval.

## 6. Known Limitations

The retrieval pipeline is functional, but several improvements remain:

1. **Claim precision:** Entity-based and keyword-based retrieval can return irrelevant claims, particularly for broad queries.
2. **Duplicate evidence:** Near-identical passages can appear under different evidence IDs.
3. **Incomplete provenance:** Some evidence records do not have associated source relationships.
4. **Dataset coverage:** Financial-performance queries need more structured financial evidence.
5. **External API reliability:** Gemini occasionally returns HTTP 503 errors during periods of high demand.
6. **Neo4j deprecation:** The current vector retrieval implementation uses `db.index.vector.queryNodes`, which Neo4j has deprecated in favor of `SEARCH`.

These limitations are documented for future improvement and do not prevent the retrieval pipeline from functioning.

## 7. Final Outcome

Phase 5 successfully established AURIX's Graph RAG retrieval layer.

The system can:

- Generate and store evidence embeddings.
- Perform semantic vector retrieval.
- Retrieve structured claims from a knowledge graph.
- Expand evidence through graph relationships.
- Combine vector, entity, and keyword retrieval.
- Rerank evidence using Gemini.
- Return evidence with associated source metadata.
- Evaluate retrieval performance using representative company-intelligence queries.


