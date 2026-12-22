from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from bears.config import settings
from bears.modules.downloader import service, youtube
from bears.modules.downloader import settings as downloader_settings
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


class PickBody(BaseModel):
    # One of the request's YouTube videos (its id), or a pasted link.
    option_id: str | None = None
    url: str | None = None


@router.post("/requests/{row_id}/pick", status_code=204)
async def pick(row_id: int, body: PickBody) -> None:
    try:
        await service.pick(row_id, option_id=body.option_id, url=body.url)
    except service.NotFound:
        raise HTTPException(404, "This download isn't there any more.") from None
    except youtube.NotWaiting:
        raise HTTPException(409, "This download isn't waiting for a pick.") from None
    except youtube.BadLink as exc:
        raise HTTPException(422, str(exc)) from None  # exc-text-ok: BadLink is for the user


class DownloaderSettings(BaseModel):
    # The Download sources, in the order requests try them: "soulseek" and/or "youtube".
    source_order: list[str]


class DownloaderSettingsChange(BaseModel):
    source_order: list[str] | None = None


@router.get("/settings")
async def get_settings() -> DownloaderSettings:
    return DownloaderSettings(source_order=await downloader_settings.source_order())


@router.put("/settings")
async def put_settings(change: DownloaderSettingsChange) -> DownloaderSettings:
    try:
        if change.source_order is not None:
            await downloader_settings.set_source_order(change.source_order)
    except downloader_settings.InvalidSetting as exc:
        raise HTTPException(422, str(exc)) from None  # exc-text-ok: InvalidSetting is for the user
    return await get_settings()


@router.get("/connection")
async def connection() -> Connection:
    """For the Settings page's Downloader section: slskd reachable and logged in to Soulseek."""
    slskd = await slskd_status()
    return Connection(
        slskd=slskd.state,
        message=slskd.message,
        verification=bool(settings.acoustid_api_key),
    )
