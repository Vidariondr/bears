from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import FileResponse
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from bears.config import settings
from bears.core.db import get_session
from bears.core.library import download_requests
from bears.core.library.audio import track_file
from bears.core.tags import audio_media_type
from bears.modules.discovery import listenbrainz_check, playlists, preview, search
from bears.modules.discovery.series import InvalidRows

router = APIRouter(prefix="/api/discovery", tags=["discovery"])

_GONE = "This playlist isn't in Bears any more."
_TRACK_GONE = "This track isn't in Bears any more."


@router.get("/status")
async def status() -> dict[str, str]:
    return {"module": "discovery", "status": "ok"}


@router.get("/tracks/{track_id}/audio")
async def track_audio(track_id: int, session: AsyncSession = Depends(get_session)) -> FileResponse:
    """Preview of an In Library Playlist track: streams its Library file (FileResponse answers
    Range requests, so the player can seek)."""
    try:
        path = await preview.library_audio(session, track_id)
    except preview.TrackNotFound:
        raise HTTPException(status_code=404, detail=_TRACK_GONE) from None
    if path is None:
        raise HTTPException(status_code=404, detail="This track's file isn't in the Library.")
    return FileResponse(path, media_type=audio_media_type(path))


@router.get("/tracks/{track_id}/preview")
async def track_preview(track_id: int, session: AsyncSession = Depends(get_session)) -> dict:
    """Preview of any other Playlist track: `{"url"}` of Deezer's 30-second clip, looked up now
    (Deezer's URLs expire). 404 "No preview found" when Deezer has none that fits."""
    try:
        url = await preview.deezer_preview(session, track_id)
    except preview.TrackNotFound:
        raise HTTPException(status_code=404, detail=_TRACK_GONE) from None
    except preview.PreviewFailed:
        raise HTTPException(
            status_code=502, detail="Couldn't load a preview. Try again in a moment."
        ) from None
    if url is None:
        raise HTTPException(status_code=404, detail="No preview found")
    return {"url": url}


_NO_DEEZER = "Couldn't reach Deezer"
_NO_DOWNLOADS = "Downloads aren't available: the downloader is off."


@router.get("/search")
async def search_deezer(
    request: Request, q: str = Query(min_length=1), session: AsyncSession = Depends(get_session)
) -> dict:
    """Search Deezer for `q`: its artists and albums as cards, its tracks as rows. 502
    when Deezer can't be reached or answers an error."""
    if not q.strip():
        raise HTTPException(status_code=422, detail="Type something to search for.")
    try:
        found = await search.search(session, q.strip())
    except search.DeezerUnreachable:
        raise HTTPException(status_code=502, detail=_NO_DEEZER) from None
    return {**found, "downloads_available": _downloads(request)}


@router.get("/albums/{deezer_id}")
async def search_album_page(
    deezer_id: int, request: Request, session: AsyncSession = Depends(get_session)
) -> dict:
    """A Search album page: the album and its tracks as rows (`search.album_page`). 502 when
    Deezer can't be reached or answers an error (an unknown id too)."""
    try:
        found = await search.album_page(session, deezer_id)
    except search.DeezerUnreachable:
        raise HTTPException(status_code=502, detail=_NO_DEEZER) from None
    return {**found, "downloads_available": _downloads(request)}


@router.get("/artists/{deezer_id}")
async def search_artist_page(
    deezer_id: int, request: Request, session: AsyncSession = Depends(get_session)
) -> dict:
    """A Search artist page: the artist, its top songs as rows and its discography as cards
    (`search.artist_page`). 502 when Deezer can't be reached or answers an error (an unknown id
    too)."""
    try:
        found = await search.artist_page(session, deezer_id)
    except search.DeezerUnreachable:
        raise HTTPException(status_code=502, detail=_NO_DEEZER) from None
    return {**found, "downloads_available": _downloads(request)}


@router.get("/deezer/tracks/{deezer_id}/preview")
async def deezer_track_preview(deezer_id: int) -> dict:
    """Preview of a Search row: `{"url"}` of Deezer's clip of that Deezer track, looked up now
    (Deezer's URLs expire). 404 "No preview found" when it has none."""
    try:
        url = await search.deezer_preview(deezer_id)
    except search.DeezerUnreachable:
        raise HTTPException(status_code=502, detail=_NO_DEEZER) from None
    if url is None:
        raise HTTPException(status_code=404, detail="No preview found")
    return {"url": url}


class SearchPicks(BaseModel):
    deezer_ids: list[int]
    # The album page names its album; elsewhere each track's own Deezer album is used.
    album: str | None = None


@router.post("/search/downloads")
async def download_search_picks(
    body: SearchPicks, request: Request, session: AsyncSession = Depends(get_session)
) -> dict:
    """Download the picked Search tracks, by Deezer id: one request per track (one already on
    its way for the same song is kept). Returns `{"tracks"}`: those tracks as rows with their
    request. 409 when nothing fulfils downloads or a track is In Library; 502 when Deezer can't
    be reached (nothing is requested then)."""
    if not _downloads(request):
        raise HTTPException(status_code=409, detail=_NO_DOWNLOADS)
    try:
        tracks = await search.request_downloads(
            session, request.app.state.job_queue, body.deezer_ids, body.album
        )
    except search.DeezerUnreachable:
        raise HTTPException(status_code=502, detail=_NO_DEEZER) from None
    except search.NotPickable as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return {"tracks": tracks}


@router.get("/library/{library_track_id}/audio")
async def library_track_audio(
    library_track_id: int, session: AsyncSession = Depends(get_session)
) -> FileResponse:
    """Preview of an In Library Search row: streams that Library track's file (never one outside
    the music folder)."""
    path = await track_file(session, library_track_id)
    if path is None:
        raise HTTPException(status_code=404, detail="This track's file isn't in the Library.")
    return FileResponse(path, media_type=audio_media_type(path))


@router.get("/rows")
async def rows(request: Request, session: AsyncSession = Depends(get_session)) -> dict:
    """Discovery's home: one row of Playlists per series (`playlists.home_rows`)."""
    return await playlists.home_rows(session, request.app.state.job_queue)


class RowLayout(BaseModel):
    order: list[str]
    hidden: list[str]


@router.put("/rows")
async def edit_rows(
    body: RowLayout, request: Request, session: AsyncSession = Depends(get_session)
) -> dict:
    """Edit rows: store the row order and hidden set; showing a hidden series starts a check.
    Returns the home as `GET /rows` does."""
    queue = request.app.state.job_queue
    try:
        await playlists.edit_rows(session, queue, body.order, body.hidden)
    except InvalidRows as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return await playlists.home_rows(session, queue)


@router.delete("/rows/{series}/opened")
async def delete_opened(
    series: str, request: Request, session: AsyncSession = Depends(get_session)
) -> dict:
    """A row's "Delete opened": delete that series' opened Playlists for good. Returns the home
    as `GET /rows` does."""
    try:
        await playlists.delete_opened(session, series)
    except playlists.UnknownSeries:
        raise HTTPException(status_code=404, detail="Discovery has no such row.") from None
    return await playlists.home_rows(session, request.app.state.job_queue)


@router.post("/refresh", status_code=202)
async def refresh(request: Request) -> dict:
    """Check ListenBrainz for new Playlists now (Refresh, or a changed username)."""
    job_id, started = await listenbrainz_check.request_refresh(request.app.state.job_queue)
    return {"job_id": job_id, "started": started}


def _downloads(request: Request) -> bool:
    """Whether tracks can be picked to download: the downloader module is on and something
    fulfils Download requests (a `download.request` handler is registered)."""
    return settings.module_downloader_enabled and download_requests.downloads_available(
        request.app.state.job_queue
    )


@router.get("/playlists/{playlist_id}")
async def playlist(
    playlist_id: int, request: Request, session: AsyncSession = Depends(get_session)
) -> dict:
    """A Playlist's page: its tracks, each marked when the Library has it or it was asked for."""
    try:
        return await playlists.playlist_page(
            session, playlist_id, downloads_available=_downloads(request)
        )
    except playlists.PlaylistNotFound:
        raise HTTPException(status_code=404, detail=_GONE) from None


class Picks(BaseModel):
    track_ids: list[int]


@router.post("/playlists/{playlist_id}/downloads")
async def download_picks(
    playlist_id: int,
    body: Picks,
    request: Request,
    session: AsyncSession = Depends(get_session),
) -> dict:
    """Download the picked tracks: one request per track (one already on its way is kept).
    Returns the Playlist's page. 409 when nothing fulfils downloads or a track is In Library."""
    if not _downloads(request):
        raise HTTPException(status_code=409, detail=_NO_DOWNLOADS)
    try:
        await playlists.request_downloads(
            session, request.app.state.job_queue, playlist_id, body.track_ids
        )
        return await playlists.playlist_page(session, playlist_id, downloads_available=True)
    except playlists.PlaylistNotFound:
        raise HTTPException(status_code=404, detail=_GONE) from None
    except playlists.PickGone:
        raise HTTPException(status_code=404, detail=_TRACK_GONE) from None
    except playlists.NotPickable as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@router.post("/playlists/{playlist_id}/opened", status_code=204)
async def opened(playlist_id: int, session: AsyncSession = Depends(get_session)) -> None:
    """The Playlist page was opened: clear its "New" mark."""
    try:
        await playlists.mark_opened(session, playlist_id)
    except playlists.PlaylistNotFound:
        raise HTTPException(status_code=404, detail=_GONE) from None


@router.delete("/playlists/{playlist_id}", status_code=204)
async def delete_playlist(playlist_id: int, session: AsyncSession = Depends(get_session)) -> None:
    """Delete a Playlist for good: a later check doesn't bring it back."""
    try:
        await playlists.delete_playlist(session, playlist_id)
    except playlists.PlaylistNotFound:
        raise HTTPException(status_code=404, detail=_GONE) from None
