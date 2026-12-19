from fastapi import APIRouter

router = APIRouter(prefix="/api/library", tags=["library"])


@router.get("/status")
async def status() -> dict[str, str]:
    return {"module": "library", "status": "ok"}
