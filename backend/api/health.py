
from fastapi import APIRouter, HTTPException, Request

router = APIRouter()


@router.get("/status")
def status(request: Request):
    driver = request.app.state.driver

    try:
        driver.verify_connectivity()
    except Exception as exc:
        raise HTTPException(
            status_code=503,
            detail="Neo4j database connectivity check failed.",
        ) from exc

    return {"status": "healthy", "database": "connected"}
