# Phase 8 — Backend & API

## Overview

Phase 8 focused on exposing AURIX's existing AI research engine through a REST API using FastAPI.

The objective was to make the research workflow accessible to external applications, particularly the frontend dashboard, without changing the underlying Graph RAG and agentic research architecture.

## Architecture

```text
Frontend Application
        |
        v
     FastAPI
        |
        v
   Research API
        |
        v
Research Orchestrator
        |
        +----------------+
        |                |
        v                v
  Neo4j Database     Gemini API
```

## 8.1 — Backend Foundation

Created a modular backend structure:

```text
backend/
├── __init__.py
├── main.py
├── api/
│   ├── __init__.py
│   ├── research.py
│   └── health.py
├── schemas/
│   └── __init__.py
└── core/
    └── __init__.py
```

### Technologies

- FastAPI — REST API framework
- Uvicorn — ASGI server
- Neo4j Python Driver — Graph database connectivity
- Google GenAI SDK — Gemini integration

### Application Lifecycle

Implemented FastAPI's lifespan mechanism to:

1. Initialize the Neo4j driver during application startup.
2. Initialize the Gemini client.
3. Store shared resources in `app.state`.
4. Close the Neo4j driver during application shutdown.

This avoids repeatedly creating database and LLM clients for individual requests.

## 8.2 — Pydantic Request and Response Schemas

Implemented request and response validation using Pydantic.

### ResearchRequest

```python
class ResearchRequest(BaseModel):
    query: str = Field(min_length=3, max_length=500)
```

Validates incoming research queries.

### ResearchResponse

```python
class ResearchResponse(BaseModel):
    query: str
    status: str
    final_report: str
```

Defines the expected response structure.

## 8.3 — Research API Endpoint

Implemented:

`POST /api/research`

### Workflow

1. Accepts a research query.
2. Retrieves the shared Neo4j driver and Gemini client from application state.
3. Calls the existing `run_research_workflow()` orchestrator.
4. Retrieves the generated research report.
5. Returns a structured JSON response.

### Example Request

```json
{
  "query": "Analyze NVIDIA's AI chip position"
}
```

### Example Response Structure

```json
{
  "query": "Analyze NVIDIA's AI chip position",
  "status": "completed",
  "final_report": "Generated research report..."
}
```

Successfully tested the endpoint using a real research request through FastAPI Swagger UI.

## 8.4 — Health and Status Endpoints

Implemented two endpoints:

### GET /health

Basic application liveness check.

Example:

```json
{
  "status": "healthy"
}
```

### GET /status

Checks application and Neo4j database connectivity.

Example:

```json
{
  "status": "healthy",
  "database": "connected"
}
```

The status endpoint uses Neo4j's `verify_connectivity()` method.

## 8.5 — Error Handling

Implemented exception handling around the research orchestrator.

If the research workflow fails, the API returns HTTP 500 with a safe error message rather than exposing internal exception details.

Example:

```json
{
  "detail": "Research workflow failed. Please try again later."
}
```

Pydantic validation errors are handled automatically by FastAPI, returning HTTP 422 for invalid requests.

## 8.6 — Testing

Created:

`tests/backend/test_research_api.py`

Implemented three API tests:

| Test | Expected result |
|---|---|
| Successful research request | HTTP 200 |
| Research workflow failure | HTTP 500 |
| Invalid research query | HTTP 422 |

Used:
- Pytest
- FastAPI TestClient
- Mock Neo4j driver
- Mock Gemini client
- Mock research orchestrator

**Final result: 3/3 tests passed.**

## 8.7 — Docker Integration

Integrated the FastAPI backend into the existing Docker environment.

### Configuration

- Container: `aurix-app`
- Service: `aurix`
- Internal API port: `8000`
- Host port: `8000`

Port mapping:

```yaml
ports:
  - "8000:8000"
```

Started the application using:

```bash
docker compose exec -T aurix uvicorn backend.main:app --host 0.0.0.0 --port 8000
```

Verified:
- Docker container starts successfully.
- Port mapping is configured correctly.
- Uvicorn starts successfully.
- FastAPI Swagger UI is accessible.

Swagger UI:

`http://localhost:8000/docs`
