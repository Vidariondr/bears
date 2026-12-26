from fastapi import APIRouter, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel

from bears.config import settings
from bears.core.library.download_requests import NotRequestable
from bears.core.tags import audio_media_type
from bears.modules.downloader import (
    pasted,
    quality,
    service,
    supervisor,
    user_settings,
    youtube,
)
from bears.modules.downloader.slskd import SlskdState, slskd_status
from bears.modules.downloader.youtube_port import YouTubeFailed

router = APIRouter(prefix="/api/downloader", tags=["downloader"])


class Connection(BaseModel):
    slskd: SlskdState
    # The slskd status in plain words, for the Settings page.
    message: str
    # How to fix it, naming slskd and its settings (the Settings page's tooltip); None when
    # connected.
    detail: str | None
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


class PasteBody(BaseModel):
    url: str


class PlaylistQuestion(BaseModel):
    title: str
    count: int  # the videos it would download
    unavailable: int  # private or removed: skipped
    on_its_way: int  # already on their way: skipped
    text: str  # the question to ask, for the user


class Pasted(BaseModel):
    # How many downloads were made; for a playlist link, none yet: `confirm` asks first.
    made: int
    confirm: PlaylistQuestion | None


async def _pasting(action):
    """Run a paste, turning its refusals into 4xx with the message for the user. A video already
    on its way is a 409 (`X-Error-Code: on_its_way`) whose `request_id` names its request on
    this page (null while it isn't listed yet)."""
    try:
        return await action()
    except youtube.BadLink as exc:
        raise HTTPException(422, str(exc)) from None  # exc-text-ok: BadLink is for the user
    except YouTubeFailed as exc:
        raise HTTPException(422, str(exc)) from None  # exc-text-ok: written for the user
    except pasted.NothingToDownload as exc:
        raise HTTPException(409, str(exc)) from None  # exc-text-ok: written for the user
    except pasted.OnItsWay as exc:
        return JSONResponse(
            {"detail": pasted.ON_ITS_WAY, "request_id": exc.row_id},
            status_code=409,
            headers={"X-Error-Code": "on_its_way"},
        )


@router.post("/paste", response_model=None)
async def paste(body: PasteBody, request: Request) -> Pasted | JSONResponse:
    """A pasted YouTube link: a video is downloaded at once; a playlist is read and its counts
    come back to confirm (`/paste/playlist` downloads it)."""

    async def run():
        confirm = await pasted.paste(body.url, request.app.state.job_queue)
        if confirm is None:
            return Pasted(made=1, confirm=None)
        return Pasted(
            made=0,
            confirm=PlaylistQuestion(
                title=confirm.title,
                count=confirm.count,
                unavailable=confirm.unavailable,
                on_its_way=confirm.on_its_way,
                text=confirm.text,
            ),
        )

    return await _pasting(run)


@router.post("/paste/playlist", response_model=None)
async def paste_playlist(body: PasteBody, request: Request) -> Pasted | JSONResponse:
    """A confirmed playlist: one download per video still to download, in playlist order."""

    async def run():
        made = await pasted.download_playlist(body.url, request.app.state.job_queue)
        return Pasted(made=made, confirm=None)

    return await _pasting(run)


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
    except service.AlreadyTriedAgain:
        raise HTTPException(409, "This download has already been tried again.") from None
    except NotRequestable:
        raise HTTPException(
            409, "This track can't be downloaded any more: it's gone from the Library."
        ) from None


@router.post("/requests/{row_id}/unverified/{unverified_id}/let-through", status_code=204)
async def let_through(row_id: int, unverified_id: int) -> None:
    """Send a file that wasn't confirmed to the importer anyway; the request ends."""
    try:
        await service.let_through(row_id, unverified_id)
    except service.NotFound:
        raise HTTPException(404, "This file isn't there any more.") from None
    except service.FileGone:
        raise HTTPException(
            410, "This file is gone from the downloads folder: it was deleted outside Bears."
        ) from None
    except service.AlreadyFinished:
        raise HTTPException(409, "This download has already ended.") from None


@router.get("/requests/{row_id}/unverified/{unverified_id}/audio")
async def unverified_audio(row_id: int, unverified_id: int) -> FileResponse:
    """Streams an Unverified download for the page's player. FileResponse handles Range requests
    (206) so the player can seek."""
    try:
        path = await service.unverified_file(row_id, unverified_id)
    except (service.NotFound, service.FileGone):
        raise HTTPException(404, "This file isn't there any more.") from None
    return FileResponse(path, media_type=audio_media_type(path))


@router.post("/requests/{row_id}/unverified/{unverified_id}/discard", status_code=204)
async def discard(row_id: int, unverified_id: int) -> None:
    """Delete a file that wasn't confirmed."""
    try:
        await service.discard(row_id, unverified_id)
    except service.NotFound:
        raise HTTPException(404, "This file isn't there any more.") from None
    except service.AlreadyFinished:
        raise HTTPException(409, "This download has already ended.") from None


class NeedsYou(BaseModel):
    count: int


@router.get("/needs-you")
async def needs_you() -> NeedsYou:
    """For the nav badge: how many requests wait for the user."""
    return NeedsYou(count=await service.needs_you_count())


class DownloaderSettings(BaseModel):
    downloads_at_once: int
    stuck_timeout_minutes: int
    # How many YouTube videos a request reaching YouTube is offered.
    youtube_option_count: int
    # The Download sources, in the order requests try them: "soulseek" and/or "youtube".
    source_order: list[str]
    # Whether a YouTube cookies file is uploaded (its contents are never sent back).
    youtube_cookies: bool


class DownloaderSettingsChange(BaseModel):
    # Numbers (a fraction too, so `user_settings` can refuse it with a message for the user).
    # Only the settings given are changed.
    downloads_at_once: int | float | None = None
    stuck_timeout_minutes: int | float | None = None
    youtube_option_count: int | float | None = None
    source_order: list[str] | None = None


@router.get("/settings")
async def get_settings() -> DownloaderSettings:
    """The Settings page's Downloader section."""
    return DownloaderSettings(
        **await user_settings.numbers(),
        source_order=await user_settings.source_order(),
        youtube_cookies=user_settings.cookies_file() is not None,
    )


@router.put("/settings/youtube-cookies")
async def upload_youtube_cookies(file: UploadFile) -> DownloaderSettings:
    """Keep an uploaded YouTube cookies file (multipart field `file`, Netscape format) for
    yt-dlp, replacing any before; 422 with a message for the user when it isn't one."""
    # One byte past the cap is enough to know it's too large, without reading all of it.
    data = await file.read(user_settings.MAX_COOKIES_BYTES + 1)
    try:
        user_settings.save_cookies_file(data)
    except user_settings.InvalidValue as exc:
        raise HTTPException(422, str(exc)) from None  # exc-text-ok: written for the user
    return await get_settings()


@router.delete("/settings/youtube-cookies")
async def remove_youtube_cookies() -> DownloaderSettings:
    user_settings.remove_cookies_file()
    return await get_settings()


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
    floor, ceiling = await user_settings.quality_range()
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
        await user_settings.set_quality_range(body.quality_floor, body.quality_ceiling)
    except user_settings.InvalidValue as exc:
        raise HTTPException(400, str(exc)) from None  # exc-text-ok: written for the user
    return await _quality_settings()


@router.get("/connection")
async def connection() -> Connection:
    """For the Settings page's Downloader section: slskd reachable and logged in to Soulseek."""
    slskd = await slskd_status()
    return Connection(
        slskd=slskd.state,
        message=slskd.message,
        detail=slskd.detail,
        verification=bool(settings.acoustid_api_key),
    )
