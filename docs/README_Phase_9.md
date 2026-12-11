# AURIX — Phase 9: Frontend & Dashboard Integration

## Overview

Phase 9 introduces the frontend interface for AURIX, transforming the underlying AI-powered research pipeline into an interactive research workspace.

The frontend connects to the FastAPI backend and allows users to initiate research, view generated reports, explore evidence, and inspect company relationships through graph visualizations.

## Technology Stack

- **React + TypeScript** — Frontend application
- **Vite** — Development and build tooling
- **FastAPI** — Backend API integration
- **React Markdown + remark-gfm** — Rendering structured research reports
- **Neo4j** — Graph data and relationship visualization

## Core Features

1. **Research Workspace:** Interface for submitting research queries and initiating the AURIX research pipeline.
2. **Live Research Integration:** Connects to the backend through `POST /api/research`.
3. **Executive Reports:** Displays generated research reports, summaries, and key findings.
4. **Evidence & Citations:** Presents supporting evidence with clickable citations and source references.
5. **Knowledge Graph Visualization:** Visualizes companies, products, entities, and their relationships using Neo4j data.
6. **Company Intelligence:** Provides an interface for exploring company information and connected entities.

## System Workflow

1. User submits a research query through the frontend.
2. The frontend sends the request to the FastAPI backend.
3. The backend executes the AURIX research pipeline.
4. Retrieved information, evidence, and generated findings are returned.
5. The frontend renders the research report, citations, sources, and graph visualizations.

## Project Structure

The frontend is maintained separately from the backend:

```text
AURIX/
├── frontend/
│   ├── src/
│   ├── public/
│   ├── package.json
│   └── vite.config.ts
├── backend/
├── agents/
├── ingestion/
└── README_Phase_9.md
```

*The structure above is a simplified representation.*

## Outcome

Phase 9 establishes the user-facing layer of AURIX, connecting its research capabilities and knowledge graph infrastructure to an accessible interactive interface.

The result is a functional research dashboard that makes evidence-backed AI intelligence easier to access, explore, and understand.
