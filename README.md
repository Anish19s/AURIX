# AURIX — AI-Powered Company Intelligence

AURIX is an AI-powered research platform that investigates companies, technologies, markets, and competitive landscapes using **Knowledge Graphs, Vector Search, and Multi-Agent AI**.

## Key Features

- **Knowledge Graph Intelligence:** Uses Neo4j to connect companies, products, technologies, people, partnerships, and investments.
- **Curated Knowledge Base**: Built on an ingested collection of 50–60 documents, providing structured source material for graph construction and semantic retrieval.
- **Hybrid Retrieval:** Combines graph-based retrieval, multi-hop relationship exploration, and semantic vector search.
- **Multi-Agent Research:** Decomposes complex queries, coordinates research tasks, identifies information gaps, and synthesizes findings.
- **Web Research:** Integrates Tavily for targeted external research and knowledge-gap filling.
- **AI-Powered Synthesis:** Generates structured reports with strategic analysis, comparisons, opportunities, and risks.
- **Evidence Traceability:** Maintains evidence and source associations throughout the research pipeline.

## High-Level Research Flow

1. **Query Understanding:** Interprets the user's research question and identifies key requirements.
2. **Task Decomposition:** Breaks complex questions into focused research tasks.
3. **Hybrid Retrieval:** Retrieves relevant information through Neo4j graph queries and semantic vector search.
4. **Gap Analysis:** Identifies areas where available information may be insufficient.
5. **Web Research:** Uses Tavily for targeted external research and additional evidence.
6. **Evidence Integration:** Consolidates and prioritises retrieved information.
7. **AI Synthesis:** Generates a structured report with findings, comparisons, and strategic insights.
8. **Validation:** Performs evidence-reference and report consistency checks.

## System Architecture

```mermaid id="db7pxh"
flowchart TD
    A[User Query] --> B[Research Planner]
    B --> C[Task Decomposition]
    C --> D[Multi-Agent Orchestrator]
    D --> E[Neo4j Graph Retrieval]
    D --> F[Vector Search]
    E --> G[Hybrid Evidence Selection]
    F --> G
    G --> H[Gap Analysis]
    H --> I[Tavily Web Research]
    I --> J[Evidence Integration]
    J --> K[LLM Synthesis and Validation]
    K --> L[Structured Research Report]
```

## Tech Stack

| Component | Technologies |
|---|---|
| Frontend | React, TypeScript, Vite |
| Backend | Python, FastAPI |
| Knowledge Graph | Neo4j |
| Vector Search | Neo4j Vector Index |
| LLMs | Google Gemini, Groq |
| Embeddings | Gemini Embedding API |
| Web Research | Tavily |
| Document Processing | PyMuPDF |
| Deployment | Docker, Render |

## Live Demo

**[Launch AURIX](https://aurix-frontend-8s4l.onrender.com)**

## Running Locally

```bash
git clone https://github.com/Anish19s/AURIX.git
cd AURIX
```

Configure the required environment variables using `.env.example`, install the backend dependencies, and start the FastAPI server.

Then start the frontend:

```bash
cd frontend
npm install
npm run dev
```

Frontend: `http://localhost:3000`

Backend: `http://localhost:8000`

## Future Scope

- Improving research depth, answer quality, and evidence utilisation.
- Reducing end-to-end research latency.
- Improving inline citation presentation and source attribution.
- Expanding the ingested knowledge base to approximately 100 high-quality documents.

