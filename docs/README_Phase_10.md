# Phase 10 — Reliability, Resilience & Observability

## Overview

Phase 10 focuses on making AURIX more reliable under real-world operating conditions.

AURIX combines Neo4j GraphRAG, LLM-powered research agents, semantic retrieval and external web search. As the system grows, failures in individual components should not unnecessarily bring down the entire research pipeline.

This phase strengthens the system's ability to handle provider outages, API rate limits, database connectivity issues, ingestion failures and degraded operating conditions.

The objective is simple:

**Make AURIX resilient, observable and dependable without replacing its existing architecture.**

---

## 1. LLM Provider Resilience

Introduced a centralized LLM generation and failover mechanism.

### Key improvements

- Gemini is the primary LLM provider.
- Groq is supported as an optional fallback provider.
- Centralized generation through `generate_text()` and `generate_content_with_failover()`.
- Configurable retry attempts and exponential backoff.
- Circuit breakers to prevent repeatedly calling unavailable providers.
- Provider cooldowns and rate limiting.
- Handling for transient errors, quota exhaustion and permanent API failures.
- Consistent response interfaces across migrated research agents.

### Integrated components

- Research Planner
- Research Gap Analyzer
- Research Synthesizer
- Semantic Citation Validator
- Evidence Reranker

The evidence reranker was also migrated from direct Gemini API calls to the shared provider infrastructure, ensuring it benefits from the same retry and failover mechanisms.

---

## 2. Web Search Reliability

Improved the Tavily integration to support graceful degradation.

### Key improvements

- Configured request timeouts.
- Handles missing API credentials.
- Handles individual search failures without unnecessarily terminating the entire follow-up research process.
- Preserves successfully retrieved results when another search operation fails.

This allows the research pipeline to continue with available evidence instead of failing because of an individual web-search error.

---

## 3. Neo4j Reliability

Strengthened database connectivity and failure handling.

### Key improvements

- Configured Neo4j connection timeouts.
- Configured transaction retry behaviour.
- Added database connectivity verification.
- Added explicit handling for Neo4j database and driver exceptions.
- Added readiness checks to distinguish application availability from database availability.
- Ensured database drivers are closed during application shutdown.

### Health endpoints

| Endpoint | Purpose |
|---|---|
| `GET /health` | Application liveness |
| `GET /status` | Database readiness |

`/health` reports whether the application is alive, while `/status` verifies whether Neo4j is reachable.

---

## 4. Web-Only Research Fallback

Introduced a degraded operating mode that allows AURIX to conduct research when Neo4j is unavailable.

### Research modes

**Hybrid mode**

- Uses Neo4j-backed GraphRAG retrieval.
- Retrieves evidence and related claims from the knowledge graph.
- Uses Tavily for additional research when knowledge gaps are identified.
- Synthesizes the retrieved information into a structured report.

**Web-only mode**

- Bypasses Neo4j retrieval.
- Uses Tavily to retrieve external information.
- Uses the configured LLM provider infrastructure for planning, gap analysis and synthesis.
- Validates citations against retrieved web sources.
- Returns a compatible research response without graph nodes or edges.

### Automatic fallback

The research API checks Neo4j connectivity before executing a research workflow.

If Neo4j is unavailable, AURIX switches to web-only research.

It also handles database failures occurring during hybrid execution by attempting a web-only workflow.

This allows the application to preserve its core research functionality during database outages, subject to external search and LLM provider availability.

---

## 5. Embedding and Ingestion Reliability

Strengthened the reliability of the document ingestion and evidence retrieval pipeline.

### Existing reliability mechanisms

- SHA-256-based document identification and duplicate prevention.
- Structured document ingestion and chunking.
- Evidence and claim extraction.
- Source and provenance validation.
- Evidence-to-source and claim-to-evidence relationships.
- Embedding generation and vector indexing.
- Batch-based ingestion.
- Provider quota and failure handling.

### Retrieval improvements

- Hybrid vector and graph retrieval.
- Evidence context expansion.
- Keyword-based claim retrieval.
- LLM-powered evidence reranking.
- Centralized provider failover for reranking.

These mechanisms help preserve evidence provenance and improve the reliability of knowledge retrieval.

---

## 6. Logging, Health Checks and Monitoring

Added operational visibility into application and provider behaviour.

### Logging

- Provider failures and retry attempts.
- Gemini quota exhaustion.
- Circuit-breaker state transitions.
- Provider cooldowns.
- Database connectivity failures.
- Research execution errors.

### Health monitoring

- Application liveness endpoint.
- Database readiness endpoint.
- Neo4j connectivity verification.
- Recovery checks through automated tests.

### Automated Neo4j Heartbeat

Implemented a scheduled GitHub Actions workflow to periodically verify Neo4j connectivity.

The workflow:

1. Checks out the repository.
2. Sets up Python.
3. Installs the Neo4j driver.
4. Loads database credentials from GitHub Secrets.
5. Executes a lightweight connectivity check.
6. Reports workflow success or failure.

The workflow can also be triggered manually.

This helps detect connectivity problems and may help prevent an active Aura instance from becoming idle. It does not guarantee that a paused database will automatically resume.

---

## 7. Testing and Validation

Reliability improvements were accompanied by automated tests and integration checks.

### Test results

| Component | Result |
|---|---:|
| LLM provider failover and circuit breaker | 14 tests passed |
| Research agent tests | 29 tests passed |
| Tavily web search | 3 tests passed |
| Follow-up research | 4 tests passed |
| Research synthesizer | 3 tests passed |
| Neo4j backend resilience | 9 focused tests passed |
| Research orchestrator | 4 tests passed |
| Research API and adapter | 13 tests passed |
| Retrieval tests after reranker migration | 25 tests passed |

The full automated test suite reached **163 passing tests** before the final reranker migration.

### Live integration checks

- Neo4j connectivity verified successfully.
- Application health endpoint returned HTTP 200.
- Database readiness endpoint returned HTTP 200.
- Web-only research completed successfully using live Tavily and Gemini services.
- The live web-only response contained 20 references and 6 key findings.
- Hybrid vector retrieval successfully executed against Neo4j.

### Known verification limitation

A complete live hybrid research request could not be verified because Gemini returned HTTP 429 rate-limit responses during synthesis and subsequent LLM operations.

The hybrid retrieval stage was reached successfully. This was an external provider quota limitation, not evidence of a Neo4j connectivity failure.

Groq fallback remains optional and requires its API key to be configured.

---

## 8. Engineering Principles

Phase 10 follows several important design principles:

1. **Graceful degradation:** Individual component failures should not unnecessarily take down the entire application.
2. **Centralized provider management:** Research agents should use shared LLM infrastructure rather than bypassing resilience mechanisms.
3. **Evidence integrity:** Retrieved information must retain its source provenance.
4. **Bounded operations:** External requests and database interactions should have appropriate timeouts and retry policies.
5. **Observability:** Failures and degraded operating conditions should be visible through logs and health checks.
6. **Architecture preservation:** Reliability improvements should strengthen the existing GraphRAG architecture rather than replace it.

---

## Phase 10 — Outcome

Phase 10 establishes a stronger operational foundation for AURIX.

The system now includes centralized LLM provider resilience, graceful web-search degradation, Neo4j failure handling, web-only research fallback, ingestion and retrieval reliability mechanisms, application health checks and automated database heartbeat monitoring.

The core automated test suite reached 163 passing tests, with a further 25 retrieval tests passing after the reranker migration.

**Status:** Core reliability and resilience implementation completed. Final live hybrid end-to-end verification remains subject to LLM provider quota availability.

---

*Phase 10 — Reliability, Resilience & Observability*  
*AURIX | Understand what moves the world.*
