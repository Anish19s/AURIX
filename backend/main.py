from fastapi import FastAPI
from ingestion.neo4j_client import create_neo4j_driver
from ingestion.extraction.llm_client import create_gemini_client
from contextlib import asynccontextmanager
from backend.api.research import router as research_router
from backend.api.health import router as health_router

@asynccontextmanager
async def lifespan(app:FastAPI):
    neo4j_driver=create_neo4j_driver()
    try:
        client=create_gemini_client()
        app.state.driver=neo4j_driver
        app.state.gemini_client=client

        yield
    finally:
        neo4j_driver.close()


app=FastAPI(
        title="AURIX API",
        description="AI-powered company research and intelligence platform.",
        lifespan=lifespan
)
app.include_router(research_router,prefix="/api")
app.include_router(health_router)
@app.get("/health")
def health_check():
    return {"status":"healthy"}
