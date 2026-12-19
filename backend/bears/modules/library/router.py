import logging
import mimetypes
from datetime import UTC, datetime
from pathlib import Path
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from fastapi.responses import FileResponse
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from bears.config import settings
from bears.core.db import get_session
from bears.core.library import TracklistUnavailable, request_scan, scan_status
from bears.modules.library import service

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
        raise HTTPException(status_code=404, detail="This album is no longer in your library.")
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
