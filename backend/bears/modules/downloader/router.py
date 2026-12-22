from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from bears.config import settings
from bears.modules.downloader import downloader_settings, quality, service
from bears.modules.downloader.slskd import SlskdState, slskd_status

router = APIRouter(prefix="/api/downloader", tags=["downloader"])


class Connection(BaseModel):
    slskd: SlskdState
    # The slskd status in plain words, for the Settings page.
    message: str
    # Whether downloads are checked against AcoustID: only with a key set.
    verification: bool


@router.get("/requests")
async def requests() -> service.Sections:
    """The Downloader page: Needs you, Active, Queued and Finished in the last 7 days."""
    return await service.sections()


@router.post("/requests/{row_id}/cancel", status_code=204)
async def cancel(row_id: int) -> None:
    try:
        await service.cancel(row_id)
    except service.NotFound:
        raise HTTPException(404, "This download isn't there any more.") from None
    except service.AlreadyFinished:
        raise HTTPException(409, "This download has already ended.") from None


class QualityChoice(BaseModel):
    id: str
    label: str


class QualitySettings(BaseModel):
    """Soulseek files outside `floor`..`ceiling` (ids on `scale`, best first) are ignored."""

    quality_floor: str
    quality_ceiling: str
    quality_scale: list[QualityChoice]


class QualitySettingsUpdate(BaseModel):
    quality_floor: str
    quality_ceiling: str


async def _quality_settings() -> QualitySettings:
    floor, ceiling = await downloader_settings.quality_range()
    return QualitySettings(
        quality_floor=floor,
        quality_ceiling=ceiling,
        quality_scale=[QualityChoice(id=r.id, label=r.label) for r in quality.SCALE],
    )


@router.get("/settings/quality")
async def quality_settings() -> QualitySettings:
    return await _quality_settings()


@router.put("/settings/quality")
async def update_quality_settings(body: QualitySettingsUpdate) -> QualitySettings:
    try:
        await downloader_settings.set_quality_range(body.quality_floor, body.quality_ceiling)
    except downloader_settings.InvalidSettings as exc:
        raise HTTPException(422, str(exc)) from exc  # exc-text-ok: written for the user
    return await _quality_settings()


@router.get("/connection")
async def connection() -> Connection:
    """For the Settings page's Downloader section: slskd reachable and logged in to Soulseek."""
    slskd = await slskd_status()
    return Connection(
        slskd=slskd.state,
        message=slskd.message,
        verification=bool(settings.acoustid_api_key),
    )
