
import logging
import os
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request

# Ensure application and retrieval instrumentation (logger.info/warning from
# retrieval, agents, and generation modules) is observable through uvicorn.
# Uvicorn's logging config only sets uvicorn logger levels; the root logger
# stays at WARNING unless configured here, which suppresses all INFO-level
# retrieval/orchestration/synthesis trace messages.
logging.basicConfig(
    level=logging.DEBUG,
    format="%(levelname)s %(name)s: %(message)s",
)
logging.getLogger().setLevel(logging.DEBUG)


from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware

from ingestion.neo4j_client import create_neo4j_driver
from ingestion.extraction.llm_client import create_gemini_client
from backend.api.research import router as research_router
from backend.api.health import router as health_router


@asynccontextmanager
async def lifespan(app: FastAPI):
    neo4j_driver = create_neo4j_driver()
    try:
        client = create_gemini_client()
        app.state.driver = neo4j_driver
        app.state.gemini_client = client
        app.state.graph_cache = {}
        yield
    finally:
        neo4j_driver.close()


app = FastAPI(
    title="AURIX API",
    description="AI-powered company research and intelligence platform.",
    lifespan=lifespan,
)
MAX_REQUEST_BODY_BYTES = 16 * 1024


@app.middleware("http")
async def limit_request_body(request: Request, call_next):
    if request.method == "POST" and request.url.path == "/api/research":
        content_length = request.headers.get("content-length")

        if content_length:
            try:
                if int(content_length) > MAX_REQUEST_BODY_BYTES:
                    return JSONResponse(
                        status_code=413,
                        content={"detail": "Request body is too large."},
                    )
            except ValueError:
                return JSONResponse(
                    status_code=400,
                    content={"detail": "Invalid Content-Length header."},
                )

        body = await request.body()

        if len(body) > MAX_REQUEST_BODY_BYTES:
            return JSONResponse(
                status_code=413,
                content={"detail": "Request body is too large."},
            )

    return await call_next(request)
allowed_origins = [
    origin.strip()
    for origin in os.getenv(
        "CORS_ORIGINS",
        "http://localhost:3000,http://127.0.0.1:3000,"
        "http://localhost:3001,http://127.0.0.1:3001,"
        "http://localhost:5173,http://127.0.0.1:5173,"
        "http://localhost:4173,http://127.0.0.1:4173",
    ).split(",")
    if origin.strip()
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins,
    allow_credentials=False,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["Content-Type"],
)

app.include_router(research_router, prefix="/api")
app.include_router(health_router)


@app.get("/health")
def health_check():
    return {"status": "alive"}
