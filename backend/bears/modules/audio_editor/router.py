from fastapi import APIRouter

router = APIRouter(prefix="/api/audio-editor", tags=["audio-editor"])


@router.get("/status")
async def status() -> dict[str, str]:
    return {"module": "audio_editor", "status": "ok"}
