from fastapi import APIRouter, Request


router = APIRouter()

@router.get("/status")
def status(request:Request):
    driver=request.app.state.driver
    driver.verify_connectivity()

    return {"status": "healthy", "database": "connected"}