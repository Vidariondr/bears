import logging
import mimetypes
from datetime import UTC, datetime
from pathlib import Path
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from bears.config import settings
from bears.core import cover_search, http
from bears.core.cover_search import CoverSearchOut
from bears.core.covers import MAX_COVER_BYTES, CoverImage
from bears.core.db import get_session
from bears.core.library import TracklistUnavailable, request_scan, scan_status
from bears.core.library_edits import EditFailed, EditRefused, undo
from bears.core.tags import audio_media_type
from bears.modules.library import covers, gather, service

ALBUM_GONE = "This album is no longer in your library."

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/library", tags=["library"])


@router.get("/status")
async def status() -> dict[str, str]:
    return {"module": "library", "status": "ok"}


class ScanRequest(BaseModel):
    full: bool = False  # read every file's tags again, changed or not


class ScanStarted(BaseModel):
    job_id: str
    started: bool  # False: a scan was already queued or running, and this is that one


class ScanProgress(BaseModel):
    done: int
    total: int | None
    text: str


class ScanState(BaseModel):
    running: bool
    progress: ScanProgress | None
    started_at: datetime | None
    finished_at: datetime | None
    added: int
    removed: int
    changed: int
    unreadable: int
    unreadable_paths: list[str]
    first_scan_done: bool


@router.post("/scan")
async def start_scan(body: ScanRequest, request: Request) -> ScanStarted:
    job_id, started = await request_scan(request.app.state.job_queue, full=body.full)
    return ScanStarted(job_id=job_id, started=started)


@router.get("/scan")
async def get_scan(request: Request) -> ScanState:
    state = await scan_status(request.app.state.job_queue)
    progress = state.progress
    return ScanState(
        **{
            **vars(state),
            "progress": ScanProgress(**vars(progress)) if progress else None,
            "started_at": _utc(state.started_at),
            "finished_at": _utc(state.finished_at),
        }
    )


def _utc(moment: datetime | None) -> datetime | None:
    """SQLite hands back the UTC times it stores without their zone; put it back, so the
    browser shows them in local time."""
    if moment is None or moment.tzinfo is not None:
        return moment
    return moment.replace(tzinfo=UTC)


# --- The album table --------------------------------------------------------------------------


class AlbumOut(BaseModel):
    id: int
    album: str | None
    album_artist: str | None
    album_artist_names: list[str]  # the artists Navidrome makes of the album artist
    year: int | None
    track_count: int
    scattered: bool
    release_source: str | None  # "musicbrainz" | "deezer"; None: no Release linked
    # Against the cached tracklist; None while none is cached (show a plain count then).
    release_track_count: int | None
    missing_count: int | None


class ArtistStripOut(BaseModel):
    name: str
    albums: int
    tracks: int  # tracks crediting the artist, as track artist or album artist


class AlbumPageOut(BaseModel):
    albums: list[AlbumOut]
    next_cursor: str | None
    total: int
    counts: dict[str, int]
    artist: ArtistStripOut | None
    music_folder: str


class TrackOut(BaseModel):
    id: int
    disc: int | None
    track: int | None
    title: str | None
    artist: str | None
    artist_names: list[str]
    length: float | None
    format: str
    folder: str


class ReleaseLinkOut(BaseModel):
    source: str
    release_id: str
    origin: str  # "tags": named by the files' tags; "hand": picked in Bears


class AlbumDetailOut(AlbumOut):
    scattered_folders: list[str] | None
    has_folder_cover: bool  # Navidrome shows it before any Embedded cover
    release: ReleaseLinkOut | None
    tracks: list[TrackOut]


class ReleaseTrackOut(BaseModel):
    disc: int
    position: int
    title: str | None
    artist: str | None
    length: float | None
    track_id: int | None  # the album's track that is this one; None: a Missing track


class AlbumReleaseOut(ReleaseLinkOut):
    url: str  # the Release's page at its source
    title: str | None
    date: str | None
    status: str | None
    type: str | None
    tracks: list[ReleaseTrackOut]
    matched: int
    total: int


Filter = Literal["missing", "scattered", "unlinked"]


@router.get("/albums")
async def list_albums(
    q: str = "",
    artist: str = "",
    filter: Annotated[list[Filter] | None, Query()] = None,
    cursor: str | None = None,
    limit: Annotated[int, Query(ge=1, le=500)] = 100,
    session: AsyncSession = Depends(get_session),
) -> AlbumPageOut:
    """Albums sorted by album artist, year and album, `limit` at a time: pass `next_cursor` back
    as `cursor` for the next page. `artist` keeps albums where that whole name is the album
    artist or a track artist; each `filter` (a chip) keeps albums with that flag."""
    try:
        page = await service.list_albums(
            session, q=q, artist=artist, filters=filter or [], cursor=cursor, limit=limit
        )
    except service.BadCursorError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return AlbumPageOut(
        albums=[AlbumOut(**vars(a)) for a in page.albums],
        next_cursor=page.next_cursor,
        total=page.total,
        counts=page.counts,
        artist=ArtistStripOut(**vars(page.artist)) if page.artist else None,
        music_folder=str(settings.library_dir),
    )


@router.get("/albums/{album_id}")
async def get_album(album_id: int, session: AsyncSession = Depends(get_session)) -> AlbumDetailOut:
    """One album with its tracks in disc and track order."""
    album = await service.get_album(session, album_id)
    if album is None:
        raise HTTPException(status_code=404, detail=ALBUM_GONE)
    return AlbumDetailOut(
        **{
            **vars(album),
            "release": ReleaseLinkOut(**vars(album.release)) if album.release else None,
            "tracks": [TrackOut(**vars(t)) for t in album.tracks],
        }
    )


async def _album_release(session: AsyncSession, album_id: int, refresh: bool) -> AlbumReleaseOut:
    try:
        release = await service.album_release(session, album_id, refresh=refresh)
    except TracklistUnavailable as exc:
        logger.warning("could not load the Release of album %s: %s", album_id, exc)
        raise HTTPException(status_code=502, detail="Couldn't load the Release.") from exc
    if release is None:
        raise HTTPException(status_code=404, detail="This album has no Release linked.")
    return AlbumReleaseOut(
        **{**vars(release), "tracks": [ReleaseTrackOut(**vars(t)) for t in release.tracks]}
    )


@router.get("/albums/{album_id}/release")
async def get_album_release(
    album_id: int, session: AsyncSession = Depends(get_session)
) -> AlbumReleaseOut:
    """The album's linked Release and its tracklist, each release track paired with the album's
    track that is it (none: a Missing track). Fetched from the source the first time, then
    cached. 404: no Release linked; 502: the source couldn't be reached."""
    return await _album_release(session, album_id, refresh=False)


@router.post("/albums/{album_id}/release/refresh")
async def refresh_album_release(
    album_id: int, session: AsyncSession = Depends(get_session)
) -> AlbumReleaseOut:
    """Fetch the linked Release's tracklist again ("Refresh Release")."""
    return await _album_release(session, album_id, refresh=True)


@router.get("/albums/{album_id}/cover")
async def get_album_cover(album_id: int, session: AsyncSession = Depends(get_session)) -> Response:
    """The album's cover image; 204 when it has none, so the table's image falls back to the
    placeholder without an error in the browser console."""
    cover = await service.album_cover(session, album_id)
    if cover is None:
        return Response(status_code=204)
    if isinstance(cover, Path):
        media_type = mimetypes.guess_type(cover.name)[0] or "application/octet-stream"
        return FileResponse(cover, media_type=media_type)
    return Response(content=cover.data, media_type=cover.mime)


# --- Change cover -----------------------------------------------------------------------------


@router.get("/cover-search")
async def search_covers(q: str) -> CoverSearchOut:
    """Album covers from every cover search source; the ones that failed are named in `failed`
    rather than failing the search."""
    with http.user_waiting():
        return await cover_search.cover_search(q)


class CoverLinkRequest(BaseModel):
    url: str
    source: str = "url"  # where it came from ("itunes", ... or "url" for a pasted link)


class EditDone(BaseModel):
    entry_id: int  # the edit history entry: POST /edits/{entry_id}/undo undoes it


async def _change_cover(session: AsyncSession, album_id: int, image: CoverImage) -> EditDone:
    try:
        entry_id = await covers.change_album_cover(session, album_id, image)
    except EditRefused as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except EditFailed as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc
    if entry_id is None:
        raise HTTPException(status_code=404, detail=ALBUM_GONE)
    return EditDone(entry_id=entry_id)


@router.put("/albums/{album_id}/cover")
async def change_cover_to_link(
    album_id: int, body: CoverLinkRequest, session: AsyncSession = Depends(get_session)
) -> EditDone:
    """Make the image at `url` the album's cover, following the Cover art mode (`covers.py`).
    422 with a message for the user when it can't be downloaded or isn't a JPEG or PNG."""
    try:
        with http.user_waiting():
            image = await covers.image_from_link(body.url)
    except covers.CoverPickError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return await _change_cover(session, album_id, image)


@router.put("/albums/{album_id}/cover/upload")
async def change_cover_to_upload(
    album_id: int, file: UploadFile, session: AsyncSession = Depends(get_session)
) -> EditDone:
    """Make an uploaded image (multipart field `file`) the album's cover; 422 with a message for
    the user when it isn't a JPEG or PNG or is over the size cap."""
    # One byte past the cap is enough to know it's too large, without reading all of it.
    data = await file.read(MAX_COVER_BYTES + 1)
    try:
        image = covers.image_from_upload(data)
    except covers.CoverPickError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return await _change_cover(session, album_id, image)


# --- Gather a Scattered album -----------------------------------------------------------------


class GatherTrackOut(BaseModel):
    track_id: int
    title: str | None
    from_: str = Field(serialization_alias="from")
    to: str
    clash: bool


class GatherFileOut(BaseModel):
    from_: str = Field(serialization_alias="from")
    to: str
    clash: bool


class LeftBehindOut(BaseModel):
    folder: str
    files: list[str]  # names; a sub-folder ends in "/"


class GatherPreviewOut(BaseModel):
    into: str | None  # relative to the music folder
    folder_count: int
    tracks: list[GatherTrackOut]
    files: list[GatherFileOut]  # sidecars and a Folder cover moving along
    left_behind: list[LeftBehindOut]
    blocked: list[str]  # why Gather is disabled, in plain words


class GatherResultOut(BaseModel):
    entry_id: int  # the edit history entry, for Undo
    moved: int
    removed_folders: list[str]
    left_behind: list[LeftBehindOut]


def _left_out(left: list[gather.LeftBehind]) -> list[LeftBehindOut]:
    return [LeftBehindOut(folder=gather.relative(b.folder), files=b.files) for b in left]


@router.get("/albums/{album_id}/gather")
async def preview_gather(
    album_id: int, session: AsyncSession = Depends(get_session)
) -> GatherPreviewOut:
    """What "Gather into one folder" would do: each track's from → to, the sidecars and Folder
    cover moving along, clashes and the files that will stay behind."""
    try:
        plan = await gather.plan_gather(session, album_id)
    except gather.NotScatteredError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except EditRefused as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    if plan is None:
        raise HTTPException(status_code=404, detail="This album is no longer in your library.")
    return GatherPreviewOut(
        into=gather.relative(plan.into) if plan.into else None,
        folder_count=plan.folder_count,
        tracks=[
            GatherTrackOut(
                track_id=t.track_id,
                title=t.title,
                from_=gather.relative(t.src),
                to=gather.relative(t.dst),
                clash=t.clash,
            )
            for t in plan.tracks
        ],
        files=[
            GatherFileOut(from_=gather.relative(m.src), to=gather.relative(m.dst), clash=m.clash)
            for m in plan.others
        ],
        left_behind=_left_out(plan.left_behind),
        blocked=plan.blocked,
    )


@router.post("/albums/{album_id}/gather")
async def run_gather(
    album_id: int, session: AsyncSession = Depends(get_session)
) -> GatherResultOut:
    """Gather the album: every move or none. 409 when Gather is blocked (clashes, a Pending
    move, tags that differ), 500 when a move failed and everything was put back."""
    try:
        result, left = await gather.gather(session, album_id)
    except (gather.NotScatteredError, EditRefused) as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except EditFailed as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc
    return GatherResultOut(
        entry_id=result.entry_id,
        moved=len(result.files),
        removed_folders=[gather.relative(f) for f in result.removed_folders],
        left_behind=_left_out(left),
    )


# --- Undo -------------------------------------------------------------------------------------


class UndoRequest(BaseModel):
    confirm: str | None = None  # the Undo preview's `confirm`, when it asked for one


class UndoResultOut(BaseModel):
    entry_id: int


@router.post("/edits/{entry_id}/undo")
async def undo_edit(entry_id: int, body: UndoRequest | None = None) -> UndoResultOut:
    """Undo one edit-history entry. 409 when it can't be (changed outside Bears, already undone,
    a Pending move) or needs the preview's confirmation; 500 when a write failed."""
    try:
        result = await undo(entry_id, body.confirm if body else None)
    except EditRefused as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except EditFailed as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc
    return UndoResultOut(entry_id=result.entry_id)


@router.get("/tracks/{track_id}/audio")
async def stream_track_audio(
    track_id: int, session: AsyncSession = Depends(get_session)
) -> FileResponse:
    """Streams a Library track's file for the preview player. FileResponse handles Range
    requests (206) so the player can seek."""
    path = await service.track_audio(session, track_id)
    if path is None:
        raise HTTPException(status_code=404, detail="This track's file is no longer there.")
    return FileResponse(path, media_type=audio_media_type(path))
