from fastapi import APIRouter

router = APIRouter(prefix="/api/downloader", tags=["downloader"])


@router.get("/status")
async def status() -> dict[str, str]:
    return {"module": "downloader", "status": "ok"}
