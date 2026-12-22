from typing import Any

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel

from bears.config import settings
from bears.core.library.download_requests import NotRequestable
from bears.modules.downloader import service, supervisor, user_settings, youtube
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


@router.post("/requests/{row_id}/try-again", status_code=204)
async def try_again(row_id: int, request: Request) -> None:
    """A new Download request for a failed one's track, skipping the files it tried."""
    try:
        await service.try_again(row_id, request.app.state.job_queue)
    except service.NotFound:
        raise HTTPException(404, "This download isn't there any more.") from None
    except service.NotFailed:
        raise HTTPException(409, "Only a failed download can be tried again.") from None
    except NotRequestable:
        raise HTTPException(
            409, "This track can't be downloaded any more: it's gone from the Library."
        ) from None


class DownloaderSettings(BaseModel):
    downloads_at_once: int
    stuck_timeout_minutes: int
    # The Download sources, in the order requests try them: "soulseek" and/or "youtube".
    source_order: list[str]


class DownloaderSettingsChange(BaseModel):
    downloads_at_once: Any = None
    stuck_timeout_minutes: Any = None
    source_order: list[str] | None = None


@router.get("/settings")
async def get_settings() -> DownloaderSettings:
    """The Settings page's Downloader section."""
    return DownloaderSettings(
        **await user_settings.numbers(), source_order=await user_settings.source_order()
    )


@router.put("/settings")
async def put_settings(change: DownloaderSettingsChange) -> DownloaderSettings:
    """Change the settings given (each within its limits, or nothing is stored)."""
    values = change.model_dump(exclude_none=True)
    order = values.pop("source_order", None)
    try:
        if order is not None:
            user_settings.check_source_order(order)
        await user_settings.set_numbers(values)
        if order is not None:
            await user_settings.set_source_order(order)
    except user_settings.InvalidValue as exc:
        raise HTTPException(400, str(exc)) from None  # exc-text-ok: written for the user
    supervisor.wake()  # more downloads at once may start now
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
