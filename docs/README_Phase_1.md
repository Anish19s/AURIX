# AURIX — Phase 1: Knowledge Graph Foundation

## Objective
Establish the initial company-intelligence knowledge graph in Neo4j. This phase created the structured graph that later phases would enrich with document-derived information and evidence.

## What was built

- Set up the initial Neo4j knowledge graph and populated it with structured seed data.
- Defined the core node types:
  - `Company`
  - `Person`
  - `Product`
  - `Investment`
  - `Location`
- Defined initial graph relationships, including:
  - `PARTNERS_WITH`
  - `COMPETES_WITH`
  - `INVESTED_IN`
  - Other entity links used by the seed graph, such as employment, product development, headquarters, and investment links.
- Prepared structured CSV seed files:
  - `companies.csv`
  - `people.csv`
  - `products.csv`
  - `investments.csv`
  - `locations.csv`
- Imported the seed data into Neo4j using Cypher and checked the resulting graph.

## Initial graph contents

The initial seed contained **95 nodes**:

| Node type | Count |
|---|---:|
| Companies | 50 |
| People | 15 |
| Products | 11 |
| Locations | 10 |
| Investments | 9 |
| **Total** | **95** |

## Outcome

Phase 1 established AURIX's structured knowledge-graph foundation. At this stage, the graph was populated from manually prepared structured data; automated PDF ingestion and evidence-backed claims were handled in later phases.

## Not part of this phase

Document ingestion, LLM-based extraction, claim verification, evidence/source provenance, and question answering were not implemented in Phase 1.
