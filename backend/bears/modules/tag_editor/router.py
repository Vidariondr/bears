from fastapi import APIRouter

router = APIRouter(prefix="/api/tag-editor", tags=["tag-editor"])


@router.get("/status")
async def status() -> dict[str, str]:
    return {"module": "tag_editor", "status": "ok"}
