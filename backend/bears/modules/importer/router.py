from fastapi import APIRouter

router = APIRouter(prefix="/api/importer", tags=["importer"])


@router.get("/status")
async def status() -> dict[str, str]:
    return {"module": "importer", "status": "ok"}
