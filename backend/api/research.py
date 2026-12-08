from backend.schemas.research import ResearchRequest,ResearchResponse
from fastapi import APIRouter,Request,HTTPException 
from agents.research_orchestrator import run_research_workflow

router=APIRouter()

@router.post("/research", response_model=ResearchResponse)
def research(request:Request,research_request:ResearchRequest):
    client=request.app.state.gemini_client
    driver=request.app.state.driver
    query=research_request.query

    try:
        final=run_research_workflow(driver,client,query)
    except Exception:
        raise HTTPException(
        status_code=500,
        detail="Research workflow failed. Please try again later."
        )
    return {
        "query":query,
        "status":"completed",
        "final_report":final["final_report"]
    }