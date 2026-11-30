from fastapi import APIRouter

router = APIRouter(prefix="/api/discovery", tags=["discovery"])


@router.get("/status")
async def status() -> dict[str, str]:
    return {"module": "discovery", "status": "ok"}
