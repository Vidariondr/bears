import logging
from datetime import UTC, datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, UploadFile
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.ext.asyncio import AsyncSession

from bears.config import settings
from bears.core import cover_search, http, library_edits
from bears.core.cover_search import CoverSearchOut
from bears.core.covers import MAX_COVER_BYTES, CoverImage, cover_response
from bears.core.db import get_session
from bears.core.library import (
    LibraryAlbum,
    TagsLinked,
    TracklistUnavailable,
    download_requests,
    release_search,
    request_scan,
    scan_status,
)
from bears.core.library.audio import track_file
from bears.core.library.download_requests import RequestState
from bears.core.library_edits import EditFailed, EditRefused
from bears.core.tags import audio_media_type
from bears.modules.library import (
    album_edits,
    covers,
    gather,
    leftovers,
    link_all,
    service,
    track_edits,
)
from bears.modules.library import rename_artist as renaming
from bears.modules.library import spellings as spelling

ALBUM_GONE = track_edits.ALBUM_GONE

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
    tracklists: ScanProgress | None  # Getting tracklists, while queued or running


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
            "tracklists": ScanProgress(**vars(state.tracklists)) if state.tracklists else None,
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


class ProposalOut(BaseModel):
    """What Link all proposes for an unlinked album."""

    model_config = ConfigDict(from_attributes=True)

    kind: str  # "confident": one Release; "ambiguous": choose by hand from its search results
    source: str | None
    release_id: str | None
    url: str | None
    title: str | None
    date: str | None
    editions: int | None  # the Release stands for this many identical editions
    missing_count: int | None  # the Missing tracks linking it would add


class AlbumOut(BaseModel):
    id: int
    album: str | None
    # The release comment ("Streaming release") shown after the name; None: none.
    album_comment: str | None
    album_artist: str | None
    album_artist_names: list[str]  # the artists Navidrome makes of the album artist
    year: int | None
    track_count: int
    scattered: bool
    pending_move: bool  # a track of it waits on a Pending move
    release_source: str | None  # "musicbrainz" | "deezer"; None: no Release linked
    # Against the cached tracklist; None while none is cached (show a plain count then).
    release_track_count: int | None
    missing_count: int | None
    proposal: ProposalOut | None  # Link all's Proposed Release; None when linked or none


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
    pending_move: bool
    download: RequestState | None  # its Redownload, while requested, waiting in import or failed


class ReleaseLinkOut(BaseModel):
    source: str
    release_id: str
    origin: str  # "tags": named by the files' tags; "hand": picked in Bears


class AlbumDetailOut(AlbumOut):
    scattered_folders: list[str] | None
    has_folder_cover: bool  # Navidrome shows it before any Embedded cover
    release: ReleaseLinkOut | None
    # What the album offers ("find_download": Find download, Find all missing and their Retry;
    # "redownload": Retry of a track's failed Redownload); empty while nothing fulfils downloads.
    actions: list[str]
    tracks: list[TrackOut]


class ReleaseTrackOut(BaseModel):
    disc: int
    position: int
    title: str | None
    artist: str | None
    length: float | None
    track_id: int | None  # the album's track that is this one; None: a Missing track
    release_track_id: str | None
    download: RequestState | None  # a Missing track's Download request, while requested etc.


class ReleasePreviewOut(BaseModel):
    source: str
    release_id: str
    url: str  # the Release's page at its source
    title: str | None
    date: str | None
    status: str | None
    type: str | None
    tracks: list[ReleaseTrackOut]
    matched: int
    total: int
    unmatched_track_ids: list[int]  # the album's tracks that aren't on the Release


class AlbumReleaseOut(ReleasePreviewOut):
    origin: str  # "tags": named by the files' tags; "hand": picked in Bears


Filter = Literal["missing", "scattered", "unlinked", "pending_move", "proposed"]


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


@router.get("/albums/rows")
async def album_rows(
    id: Annotated[list[int], Query(max_length=500)],
    session: AsyncSession = Depends(get_session),
) -> list[AlbumOut]:
    """The rows of the albums `id` (repeated), as the list shows them; an album gone since is
    left out. The page refreshes the rows it shows with it while Getting tracklists runs."""
    return [AlbumOut(**vars(a)) for a in await service.album_rows(session, id)]


@router.get("/albums/{album_id}")
async def get_album(
    album_id: int, request: Request, session: AsyncSession = Depends(get_session)
) -> AlbumDetailOut:
    """One album with its tracks in disc and track order."""
    album = await service.get_album(session, album_id)
    if album is None:
        raise HTTPException(status_code=404, detail=ALBUM_GONE)
    return AlbumDetailOut(
        **{
            **vars(album),
            "release": ReleaseLinkOut(**vars(album.release)) if album.release else None,
            "tracks": [TrackOut(**vars(t)) for t in album.tracks],
            "actions": ["find_download", "redownload"] if _downloads(request) else [],
        }
    )


_TAGS_LINKED = "This album's Release comes from its files' tags."


def _unavailable(album_id: int, source: str, exc: TracklistUnavailable) -> HTTPException:
    logger.warning("could not load a Release for album %s: %s", album_id, exc)
    if isinstance(exc.__cause__, http.ServiceBusy):
        name = release_search.SOURCE_NAMES.get(source, source)
        return HTTPException(status_code=503, detail=f"{name} is busy, try again.")
    return HTTPException(status_code=502, detail="Couldn't load the Release.")


def _release_out(release: service.AlbumRelease) -> AlbumReleaseOut:
    return AlbumReleaseOut(
        **{**vars(release), "tracks": [ReleaseTrackOut(**vars(t)) for t in release.tracks]}
    )


async def _album_release(session: AsyncSession, album_id: int, refresh: bool) -> AlbumReleaseOut:
    try:
        release = await service.album_release(session, album_id, refresh=refresh)
    except TracklistUnavailable as exc:
        logger.warning("could not load the Release of album %s: %s", album_id, exc)
        raise HTTPException(status_code=502, detail="Couldn't load the Release.") from exc
    if release is None:
        raise HTTPException(status_code=404, detail="This album has no Release linked.")
    return _release_out(release)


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


# --- Linking a Release by hand ----------------------------------------------------------------

ReleaseSource = Literal["musicbrainz", "deezer"]


class ReleaseSearchRequest(BaseModel):
    # Each defaults to the album's own; an empty string leaves that field out of the queries.
    artist: str | None = None
    album: str | None = None


class ReleaseResultOut(BaseModel):
    source: str
    release_id: str
    url: str
    title: str | None
    artist: str | None
    date: str | None
    country: str | None
    format: str | None
    track_count: int | None
    status: str | None
    type: str | None


class ReleaseSearchOut(BaseModel):
    artist: str  # the query used
    album: str
    results: list[ReleaseResultOut]  # best fit first
    failed: list[str]  # a sentence per source that couldn't be searched


class ReleaseRefRequest(BaseModel):
    """A search result (`source` + `release_id`), or `ref`: a pasted release link or id."""

    source: ReleaseSource | None = None
    release_id: str | None = None
    ref: str | None = None


class ReleasePick(BaseModel):
    source: ReleaseSource
    release_id: str


def _resolve(body: ReleaseRefRequest) -> tuple[str, str]:
    if body.ref is not None:
        parsed = release_search.parse_release_ref(body.ref)
        if parsed is None:
            raise HTTPException(
                status_code=422, detail="That isn't a MusicBrainz or Deezer release link."
            )
        return parsed
    if body.source is None or not body.release_id:
        raise HTTPException(status_code=422, detail="Pick a Release or paste its link.")
    return body.source, body.release_id


@router.post("/albums/{album_id}/release-search")
async def search_album_releases(
    album_id: int, body: ReleaseSearchRequest, session: AsyncSession = Depends(get_session)
) -> ReleaseSearchOut:
    """Find Release: MusicBrainz and Deezer searched with fielded album artist + album queries,
    ranked by fit to the album's files. A source that fails is named in `failed`."""
    found = await service.search_releases(session, album_id, body.artist, body.album)
    if found is None:
        raise HTTPException(status_code=404, detail=ALBUM_GONE)
    return ReleaseSearchOut(
        artist=found.artist,
        album=found.album,
        results=[ReleaseResultOut(**vars(r)) for r in found.outcome.results],
        failed=found.outcome.failed,
    )


@router.post("/albums/{album_id}/release-preview")
async def preview_album_release(
    album_id: int, body: ReleaseRefRequest, session: AsyncSession = Depends(get_session)
) -> ReleasePreviewOut:
    """A Release's tracklist paired with the album's tracks, before linking: what's matched and
    the Missing tracks it would add. 409 when the album's tags name its Release, 422 for a
    pasted link that isn't a release, 502/503 when the source can't be reached or is busy."""
    source, release_id = _resolve(body)
    try:
        preview = await service.preview_release(session, album_id, source, release_id)
    except TagsLinked as exc:
        raise HTTPException(status_code=409, detail=_TAGS_LINKED) from exc
    except TracklistUnavailable as exc:
        raise _unavailable(album_id, source, exc) from exc
    if preview is None:
        raise HTTPException(status_code=404, detail=ALBUM_GONE)
    return ReleasePreviewOut(
        **{**vars(preview), "tracks": [ReleaseTrackOut(**vars(t)) for t in preview.tracks]}
    )


@router.put("/albums/{album_id}/release")
async def link_album_release(
    album_id: int, body: ReleasePick, session: AsyncSession = Depends(get_session)
) -> AlbumReleaseOut:
    """Link the album to this Release by hand and cache its tracklist. Only Bears' database
    changes: no file is written, so Navidrome is unaffected. 409 when the album's tags name its
    Release."""
    try:
        release = await service.link_release(session, album_id, body.source, body.release_id)
    except TagsLinked as exc:
        raise HTTPException(status_code=409, detail=_TAGS_LINKED) from exc
    except TracklistUnavailable as exc:
        raise _unavailable(album_id, body.source, exc) from exc
    if release is None:
        raise HTTPException(status_code=404, detail=ALBUM_GONE)
    return _release_out(release)


@router.delete("/albums/{album_id}/release", status_code=204)
async def unlink_album_release(
    album_id: int, session: AsyncSession = Depends(get_session)
) -> Response:
    """Unlink: remove a hand link and its cached tracklist. Not an edit (no Undo). 404 when the
    album has no link, 409 when its tags name its Release."""
    try:
        removed = await service.unlink_release(session, album_id)
    except TagsLinked as exc:
        raise HTTPException(status_code=409, detail=_TAGS_LINKED) from exc
    if not removed:
        raise HTTPException(status_code=404, detail="This album has no Release linked.")
    return Response(status_code=204)


# --- Link all albums --------------------------------------------------------------------------


class LinkAllRequest(BaseModel):
    retry_skipped: bool = False  # also try albums an earlier run found nothing confident for


class LinkAllStarted(BaseModel):
    job_id: str
    started: bool  # False: a run was already queued or running, and this is that one


class LinkAllState(BaseModel):
    running: bool
    progress: ScanProgress | None  # albums done / total
    proposed: int  # albums with a Proposed Release waiting for review
    skipped: int  # albums tried without a confident result ("Retry skipped" tries them)


@router.post("/link-all")
async def start_link_all(body: LinkAllRequest, request: Request) -> LinkAllStarted:
    """Start "Link all albums": propose a Release for every unlinked album it is confident
    about. Nothing is linked until the user confirms (POST /proposals/link)."""
    job_id, started = await link_all.start(
        request.app.state.job_queue, retry_skipped=body.retry_skipped
    )
    return LinkAllStarted(job_id=job_id, started=started)


@router.get("/link-all")
async def get_link_all(
    request: Request, session: AsyncSession = Depends(get_session)
) -> LinkAllState:
    state = await link_all.status(session, request.app.state.job_queue)
    progress = state.progress
    return LinkAllState(
        **{**vars(state), "progress": ScanProgress(**vars(progress)) if progress else None}
    )


@router.post("/link-all/cancel", status_code=204)
async def cancel_link_all(request: Request) -> Response:
    """Stop Link all after the album it is on; what it proposed so far stays. 404: not
    running."""
    if not await link_all.cancel(request.app.state.job_queue):
        raise HTTPException(status_code=404, detail="Link all albums isn't running.")
    return Response(status_code=204)


class AlbumProposalOut(BaseModel):
    proposal: ProposalOut
    preview: ReleasePreviewOut | None  # a confident one's Release next to the album's tracks
    results: list[ReleaseResultOut]  # an ambiguous one's search results, best fit first


@router.get("/albums/{album_id}/proposal")
async def get_album_proposal(
    album_id: int, session: AsyncSession = Depends(get_session)
) -> AlbumProposalOut:
    """What Link all proposes for the album, with the Release's tracklist next to its files
    (stored with the proposal: no network). 404 when there is no proposal."""
    found = await service.album_proposal(session, album_id)
    if found is None:
        raise HTTPException(status_code=404, detail="Nothing is proposed for this album.")
    preview = found.preview
    return AlbumProposalOut(
        proposal=ProposalOut.model_validate(found.summary),
        preview=ReleasePreviewOut(
            **{**vars(preview), "tracks": [ReleaseTrackOut(**vars(t)) for t in preview.tracks]}
        )
        if preview
        else None,
        results=[ReleaseResultOut(**vars(r)) for r in found.results],
    )


class LinkProposalsRequest(BaseModel):
    album_ids: list[int]


class ProposalLinkedOut(BaseModel):
    album_id: int
    release_source: str
    release_track_count: int | None
    missing_count: int | None


class LinkProposalsOut(BaseModel):
    linked: list[ProposalLinkedOut]  # the albums now linked (others were gone or changed)


@router.post("/proposals/link")
async def link_proposals(
    body: LinkProposalsRequest, session: AsyncSession = Depends(get_session)
) -> LinkProposalsOut:
    """ "Link checked": link each album to its confident Proposed Release (by hand, its
    tracklist cached). Not an edit: no Undo, Unlink per album."""
    linked = await service.link_proposals(session, body.album_ids)
    return LinkProposalsOut(linked=[ProposalLinkedOut(**vars(x)) for x in linked])


@router.get("/albums/{album_id}/cover")
async def get_album_cover(album_id: int, session: AsyncSession = Depends(get_session)) -> Response:
    """The album's cover image; 204 when it has none, so the table's image falls back to the
    placeholder without an error in the browser console. A cover that isn't a JPEG or PNG is
    served as none (`cover_response`)."""
    response = cover_response(await service.album_cover(session, album_id))
    return response or Response(status_code=204)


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
        raise HTTPException(status_code=404, detail=ALBUM_GONE)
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


# --- Leftover folders -------------------------------------------------------------------------


class LeftoverFileOut(BaseModel):
    name: str  # relative to its folder, e.g. "Disc 2/cover.jpg"
    size: int  # bytes


class LeftoverFolderOut(BaseModel):
    path: str  # relative to the music folder
    files: list[LeftoverFileOut]
    empty_folders: list[str]  # relative to the folder


class DismissedFolderOut(BaseModel):
    path: str  # relative to the music folder; only ones still there are listed


class LeftoverFoldersOut(BaseModel):
    folders: list[LeftoverFolderOut]  # never a Dismissed folder, nor one under or holding one
    dismissed: list[DismissedFolderOut]


class DeleteLeftoversRequest(BaseModel):
    paths: list[str]  # as listed: relative to the music folder


class DeleteLeftoversOut(BaseModel):
    entry_id: int  # the edit history entry, for Undo
    deleted: int  # folders


class DismissLeftoversRequest(BaseModel):
    paths: list[str]  # as listed: relative to the music folder


class BringBackRequest(BaseModel):
    path: str  # as listed among the Dismissed folders


@router.get("/leftover-folders")
async def list_leftover_folders(session: AsyncSession = Depends(get_session)) -> LeftoverFoldersOut:
    """Every Leftover folder in the music folder (no audio under it), outermost only, with the
    files in it and its empty sub-folders; and the Dismissed folders, which are left out of it
    with everything under them. A Dismissed folder that's gone is forgotten here."""
    root = settings.library_dir.resolve()
    found, dismissed = await leftovers.listed(session)
    return LeftoverFoldersOut(
        dismissed=[DismissedFolderOut(path=d) for d in dismissed],
        folders=[
            LeftoverFolderOut(
                path=str(f.path.relative_to(root)),
                files=[LeftoverFileOut(name=x.name, size=x.size) for x in f.files],
                empty_folders=f.empty_folders,
            )
            for f in found
        ],
    )


@router.post("/leftover-folders/delete", response_model=None)
async def delete_leftover_folders(
    body: DeleteLeftoversRequest, session: AsyncSession = Depends(get_session)
) -> DeleteLeftoversOut | JSONResponse:
    """Delete the picked Leftover folders and everything in them, as one Library edit (Undo puts
    them back). 409 (`edit_refused`) when one is gone, has gained audio since it was listed, or
    is, is in or holds a Dismissed folder (the list may be stale in another tab): nothing is
    deleted then."""
    try:
        result = await leftovers.delete_leftover_folders(session, body.paths)
    except _EDIT_ERRORS as exc:
        return library_edits.refused(exc)
    return DeleteLeftoversOut(entry_id=result.entry_id, deleted=len(set(body.paths)))


@router.post("/leftover-folders/dismiss", status_code=204, response_model=None)
async def dismiss_leftover_folders(
    body: DismissLeftoversRequest, session: AsyncSession = Depends(get_session)
) -> Response:
    """Dismiss the picked folders: off the list, with everything under them, and never deleted,
    until brought back. Changes no files (not a Library edit). 409 (`dismiss_refused`) when one
    is no longer in the music folder or isn't a Leftover folder as listed now (one already
    dismissed is fine): nothing is dismissed then."""
    try:
        await leftovers.dismiss(session, body.paths)
    except leftovers.DismissRefused as exc:
        return JSONResponse(
            {"detail": str(exc)}, status_code=409, headers={"X-Error-Code": "dismiss_refused"}
        )
    return Response(status_code=204)


@router.post("/leftover-folders/bring-back", status_code=204)
async def bring_back_leftover_folder(
    body: BringBackRequest, session: AsyncSession = Depends(get_session)
) -> Response:
    """Bring back a Dismissed folder: listed again if it's still a Leftover folder."""
    await leftovers.bring_back(session, body.path)
    return Response(status_code=204)


@router.get("/tracks/{track_id}/audio")
async def stream_track_audio(
    track_id: int, session: AsyncSession = Depends(get_session)
) -> FileResponse:
    """Streams a Library track's file for the preview player. FileResponse handles Range
    requests (206) so the player can seek."""
    path = await track_file(session, track_id)
    if path is None:
        raise HTTPException(status_code=404, detail="This track's file is no longer there.")
    return FileResponse(path, media_type=audio_media_type(path))


# --- The track modal: one track's tags, saving them, Recent edits and Undo ---------------------


class TrackDetailOut(BaseModel):
    id: int
    tags: dict[str, str | int | list[str] | None]  # every tag Bears writes, plus isrc (read-only)
    path: str  # relative to the music folder
    format: str
    bitrate: int | None
    length: float | None
    pending_move: str | None  # where a Pending move takes the file, relative
    actions: list[str]  # "redownload" when something fulfils downloads


class TagChanges(BaseModel):
    """The fields to change; a field sent blank (null, "", []) is removed from the file."""

    model_config = ConfigDict(extra="forbid")

    title: str | None = None
    artist: str | None = None
    artists: list[str] | None = None
    album: str | None = None
    album_artist: str | None = None
    album_artists: list[str] | None = None
    track: int | None = None
    disc: int | None = None
    year: int | None = None
    genre: list[str] | None = None
    musicbrainz_trackid: str | None = None
    musicbrainz_releasetrackid: str | None = None
    musicbrainz_albumid: str | None = None


class TrackPatch(BaseModel):
    tags: TagChanges
    dry_run: bool = False  # only preview: nothing is written
    confirm: str | None = None  # the preview's `confirm`, when its verdict isn't "unchanged"


class EditPreviewOut(library_edits.EditPreviewOut):
    moves_to: str | None  # where the file goes, relative; None: it stays put
    move_waits: bool  # the move waits for Navidrome to rescan (a Pending move)


class UndoRequest(BaseModel):
    dry_run: bool = False
    confirm: str | None = None


class UndoneOut(BaseModel):
    entry_id: int


class HistoryFileOut(BaseModel):
    track_id: int
    path: str  # where the edit left the file, relative
    move_to: str | None  # a Pending move's destination, relative
    outcome: str  # "done" | "pending_move" | "not_moved"
    note: str | None  # e.g. "not moved: changed outside Bears"


class UndoOut(BaseModel):
    """The Undo of a Recent edit, shown on that edit's line rather than as its own."""

    id: int
    created_at: datetime
    waiting_for_navidrome: bool
    files: list[HistoryFileOut]  # its own outcomes: a move back can wait, or not happen


class HistoryEntryOut(BaseModel):
    id: int
    label: str
    created_at: datetime
    undone: bool
    undo_of: int | None  # set on an Undo listed alone (the edit it undid is past the list)
    waiting_for_navidrome: bool
    files: list[HistoryFileOut]
    undo: UndoOut | None


def _preview_out(preview: library_edits.EditPreview) -> EditPreviewOut:
    moving = next((f for f in preview.files if f.new_path != f.path), None)
    return EditPreviewOut(
        verdict=preview.verdict,
        messages=preview.messages,
        blocked=preview.blocked,
        confirm=preview.confirm,
        moves_to=track_edits.relative(moving.new_path) if moving else None,
        move_waits=bool(moving and moving.move_waits),
    )


_EDIT_ERRORS = (library_edits.EditRefused, library_edits.EditFailed)
_TRACK_GONE = "This track is no longer in your library."


@router.get("/tracks/{track_id}")
async def get_track(
    track_id: int, request: Request, session: AsyncSession = Depends(get_session)
) -> TrackDetailOut:
    track = await track_edits.get_track(session, track_id)
    if track is None:
        raise HTTPException(status_code=404, detail=_TRACK_GONE)
    return _track_out(request, track)


@router.patch("/tracks/{track_id}", response_model=None)
async def edit_track(
    track_id: int, body: TrackPatch, request: Request, session: AsyncSession = Depends(get_session)
) -> TrackDetailOut | EditPreviewOut | JSONResponse:
    """Change the track's tags: with `dry_run`, the preview (verdict, plain-words messages, where
    the file moves); otherwise save, which needs the preview's `confirm` back unless the verdict
    is "unchanged" (409 `confirmation_needed`, the messages as `detail`). Returns the track as
    saved."""
    try:
        edit = await track_edits.track_edit(
            session, track_id, body.tags.model_dump(exclude_unset=True)
        )
    except track_edits.TrackGoneError as exc:
        raise HTTPException(status_code=404, detail=_TRACK_GONE) from exc
    try:
        if body.dry_run:
            return _preview_out(await library_edits.preview(edit))
        await library_edits.apply(edit, confirm=body.confirm)
    except _EDIT_ERRORS as exc:
        return library_edits.refused(exc)
    track = await track_edits.get_track(session, track_id)
    if track is None:
        raise HTTPException(status_code=404, detail=_TRACK_GONE)
    return _track_out(request, track)


class MoveToAlbumRequest(BaseModel):
    album_id: int
    dry_run: bool = False  # only preview: nothing is written
    confirm: str | None = None  # the preview's `confirm`, when its verdict isn't "unchanged"


class MoveToAlbumPreviewOut(EditPreviewOut):
    warnings: list[str]  # plain words, e.g. the track's number is already taken there


@router.post("/tracks/{track_id}/move-to-album", response_model=None)
async def move_track_to_album(
    track_id: int,
    body: MoveToAlbumRequest,
    request: Request,
    session: AsyncSession = Depends(get_session),
) -> TrackDetailOut | MoveToAlbumPreviewOut | JSONResponse:
    """Move the track to another Library album: it takes that album's album-level tags (and,
    when it is one of the album's Missing tracks, its number from the Release) and moves to its
    layout path. `dry_run` and `confirm` as in PATCH /tracks/{id}."""
    try:
        move = await track_edits.move_to_album(session, track_id, body.album_id)
    except track_edits.TrackGoneError as exc:
        raise HTTPException(status_code=404, detail=_TRACK_GONE) from exc
    except track_edits.AlbumGoneError as exc:
        raise HTTPException(status_code=404, detail=ALBUM_GONE) from exc
    try:
        if body.dry_run:
            preview = _preview_out(await library_edits.preview(move.edit))
            return MoveToAlbumPreviewOut(**preview.model_dump(), warnings=move.warnings)
        await library_edits.apply(move.edit, confirm=body.confirm)
    except _EDIT_ERRORS as exc:
        return library_edits.refused(exc)
    track = await track_edits.get_track(session, track_id)
    if track is None:
        raise HTTPException(status_code=404, detail=_TRACK_GONE)
    return _track_out(request, track)


def _files_out(files: list[library_edits.HistoryFile]) -> list[HistoryFileOut]:
    return [
        HistoryFileOut(
            track_id=f.track_id,
            path=track_edits.relative(f.after_path),
            move_to=track_edits.relative(f.move_to) if f.move_to else None,
            outcome=f.outcome,
            note=f.note,
        )
        for f in files
    ]


@router.get("/edits")
async def list_edits(limit: Annotated[int, Query(ge=1, le=200)] = 50) -> list[HistoryEntryOut]:
    """Recent edits, newest first, one line each: an undone edit carries its Undo (`undo`), which
    isn't listed again."""
    return [
        HistoryEntryOut(
            id=e.id,
            label=e.label,
            created_at=_utc(e.created_at),
            undone=e.undone,
            undo_of=e.undo_of,
            waiting_for_navidrome=e.waiting_for_navidrome,
            files=_files_out(e.files),
            undo=UndoOut(
                id=e.undo.id,
                created_at=_utc(e.undo.created_at),
                waiting_for_navidrome=e.undo.waiting_for_navidrome,
                files=_files_out(e.undo.files),
            )
            if e.undo
            else None,
        )
        for e in await library_edits.recent_edits(limit=limit)
    ]


@router.post("/edits/{entry_id}/undo", response_model=None)
async def undo_edit(
    entry_id: int, body: UndoRequest | None = None
) -> UndoneOut | EditPreviewOut | JSONResponse:
    """Undo an edit (a new edit back to its "before"); with `dry_run`, its preview. 409 when it
    can't be (changed outside Bears, already undone, itself an Undo, a Pending move; code
    `edit_refused`) or wants the preview's `confirm` back (code `confirmation_needed`); 500 when
    a write failed."""
    body = body or UndoRequest()
    try:
        if body.dry_run:
            return _preview_out(await library_edits.preview_undo(entry_id))
        result = await library_edits.undo(entry_id, confirm=body.confirm)
    except _EDIT_ERRORS as exc:
        return library_edits.refused(exc)
    return UndoneOut(entry_id=result.entry_id)


# --- Download requests: Redownload, Find download, Find all missing ----------------------------

_NO_DOWNLOADS = "Downloads aren't available: the downloader is off."


def _downloads(request: Request) -> bool:
    """Whether the Library offers Download requests: the downloader module is on and something
    fulfils them (a `download.request` handler is registered)."""
    return settings.module_enabled("downloader") and download_requests.downloads_available(
        request.app.state.job_queue
    )


def _track_out(request: Request, track: track_edits.TrackDetail) -> TrackDetailOut:
    return TrackDetailOut(**vars(track), actions=["redownload"] if _downloads(request) else [])


class DownloadRequestOut(BaseModel):
    id: int
    status: str


class FindDownloadRequest(BaseModel):
    # The Missing tracks to request; None: every Missing track of the album (Find all missing).
    release_track_ids: list[str] | None = None


def _request_out(row) -> DownloadRequestOut:
    return DownloadRequestOut(id=row.id, status=row.status)


@router.post("/tracks/{track_id}/redownload")
async def redownload_track(
    track_id: int, request: Request, session: AsyncSession = Depends(get_session)
) -> DownloadRequestOut:
    """Ask for a new copy of the track's audio (or return the request already on its way).
    409 when nothing fulfils downloads."""
    if not _downloads(request):
        raise HTTPException(status_code=409, detail=_NO_DOWNLOADS)
    try:
        row = await download_requests.request_redownload(
            session, request.app.state.job_queue, track_id
        )
    except download_requests.NotRequestable as exc:
        raise HTTPException(status_code=404, detail=_TRACK_GONE) from exc
    return _request_out(row)


@router.post("/albums/{album_id}/missing/download")
async def find_download(
    album_id: int,
    request: Request,
    body: FindDownloadRequest | None = None,
    session: AsyncSession = Depends(get_session),
) -> list[DownloadRequestOut]:
    """Find download for the album's Missing tracks named, or all of them: one Download request
    per track (a request already on its way is returned as it is). 409 when nothing fulfils
    downloads or one of them isn't missing (any more)."""
    if not _downloads(request):
        raise HTTPException(status_code=409, detail=_NO_DOWNLOADS)
    album = await session.get(LibraryAlbum, album_id)
    if album is None:
        raise HTTPException(status_code=404, detail=ALBUM_GONE)
    key = album.key
    wanted = (body or FindDownloadRequest()).release_track_ids
    if wanted is None:
        missing = await download_requests.missing_tracks(session, key)
        wanted = [t.release_track_id for t in missing if t.release_track_id]
    try:
        rows = await download_requests.request_missing(
            session, request.app.state.job_queue, key, wanted
        )
    except download_requests.NotRequestable as exc:
        raise HTTPException(
            status_code=409,
            detail="This track isn't missing from the album any more.",  # copy-ok: plain word
        ) from exc
    return [_request_out(r) for r in rows]


# --- Edit album: the album-level fields of every track ------------------------------------------


class AlbumFieldOut(BaseModel):
    value: str | int | list[str] | None  # the tracks' common value; None when unset or mixed
    mixed: bool  # the tracks differ: the form shows "(mixed)" and leaves it alone


class AlbumTagsOut(BaseModel):
    fields: dict[str, AlbumFieldOut]  # album, album_artist, album_artists, year


class AlbumTagChanges(BaseModel):
    """The album fields to change on every track; one sent blank (null, "", []) is removed."""

    model_config = ConfigDict(extra="forbid")

    album: str | None = None
    album_artist: str | None = None
    album_artists: list[str] | None = None
    year: int | None = None


class AlbumPatch(BaseModel):
    tags: AlbumTagChanges
    dry_run: bool = False
    confirm: str | None = None


class AlbumEditPreviewOut(EditPreviewOut):
    moving: int  # how many of the album's files move


class AlbumEditedOut(BaseModel):
    entry_id: int  # the edit history entry, for Undo
    album_id: int | None  # the album's id now (a renamed album gets a new one)


@router.get("/albums/{album_id}/tags")
async def get_album_tags(
    album_id: int, session: AsyncSession = Depends(get_session)
) -> AlbumTagsOut:
    """The Edit album form: each album-level field, or "mixed" when the tracks differ."""
    try:
        fields = await album_edits.album_fields(session, album_id)
    except track_edits.AlbumGoneError as exc:
        raise HTTPException(status_code=404, detail=ALBUM_GONE) from exc
    return AlbumTagsOut(fields={k: AlbumFieldOut(**vars(f)) for k, f in fields.items()})


@router.patch("/albums/{album_id}", response_model=None)
async def edit_album(
    album_id: int, body: AlbumPatch, session: AsyncSession = Depends(get_session)
) -> AlbumEditedOut | AlbumEditPreviewOut | JSONResponse:
    """Change album fields on every track of the album, all or none: with `dry_run`, the
    preview; otherwise save, which needs the preview's `confirm` back unless its verdict is
    "unchanged" (409 `confirmation_needed`). Errors as for PATCH /tracks/{id}."""
    try:
        edit = await album_edits.album_edit(
            session, album_id, body.tags.model_dump(exclude_unset=True)
        )
    except track_edits.AlbumGoneError as exc:
        raise HTTPException(status_code=404, detail=ALBUM_GONE) from exc
    try:
        if body.dry_run:
            preview = await library_edits.preview(edit)
            return AlbumEditPreviewOut(
                **_preview_out(preview).model_dump(),
                moving=sum(f.new_path != f.path for f in preview.files),
            )
        result = await library_edits.apply(edit, confirm=body.confirm)
    except _EDIT_ERRORS as exc:
        return library_edits.refused(exc)
    return AlbumEditedOut(
        entry_id=result.entry_id,
        album_id=await album_edits.album_of(session, edit.files[0].track_id),
    )


# --- Rename artist: every whole-name credit of an artist, Library-wide ---------------------------


class RenameArtistRequest(BaseModel):
    name: str  # the artist as the Library credits it now
    new_name: str
    also: list[str] = []  # other names renamed in the same edit (Spelled two ways)
    dry_run: bool = False  # only preview: nothing is written
    confirm: str | None = None  # the preview's `confirm`, when there is one


class CreditChangeOut(BaseModel):
    old: str
    new: str


class AlbumCreditsOut(BaseModel):
    album_id: int | None
    album: str | None
    album_artist: str | None
    album_comment: str | None  # the release comment, shown after the album's name
    changes: list[CreditChangeOut]  # every distinct string changed on the album, old → new


class MergeOut(BaseModel):
    name: str
    albums: int  # albums already crediting the new name


class ClashOut(BaseModel):
    from_: str = Field(serialization_alias="from")
    to: str


class RenameArtistPreviewOut(BaseModel):
    albums: list[AlbumCreditsOut]
    merges_with: MergeOut | None
    new_album_ids: int  # albums whose Navidrome id changes; their star moves to it
    moving: int  # tracks that move to another folder
    move_waits: bool  # the moves wait for Navidrome to rescan (Pending moves)
    messages: list[str]  # the prompt: the artist's star is lost, albums re-keyed, tracks moving
    blocked: list[str]  # why Rename is disabled, in plain words
    clashes: list[ClashOut]  # files already where tracks would go (never overwritten)
    confirm: str | None


class ArtistRenamedOut(BaseModel):
    entry_id: int  # the edit history entry, for Undo


@router.post("/artists/rename", response_model=None)
async def rename_artist(
    body: RenameArtistRequest, session: AsyncSession = Depends(get_session)
) -> ArtistRenamedOut | RenameArtistPreviewOut | JSONResponse:
    """Rename an artist across the Library, all or none: with `dry_run`, the preview (every
    changed string by album, a merge onto an existing name, the prompt); otherwise rename,
    which needs the preview's `confirm` back when it has one. 404 when no track credits the
    name, 400 for no new name; other errors as for PATCH /tracks/{id}."""
    try:
        plan = await renaming.plan_rename(session, body.name, body.new_name, body.also)
    except renaming.RenameRefused as exc:
        status = 404 if str(exc) == renaming.NOTHING_CREDITED else 400
        raise HTTPException(status_code=status, detail=str(exc)) from exc
    except _EDIT_ERRORS as exc:
        return library_edits.refused(exc)
    if body.dry_run:
        moving = [f for f in plan.preview.files if f.new_path != f.path]
        return RenameArtistPreviewOut(
            albums=[
                AlbumCreditsOut(
                    album_id=a.album_id,
                    album=a.album,
                    album_artist=a.album_artist,
                    album_comment=a.album_comment,
                    changes=[CreditChangeOut(old=c.old, new=c.new) for c in a.changes],
                )
                for a in plan.albums
            ],
            merges_with=MergeOut(**vars(plan.merges_with)) if plan.merges_with else None,
            new_album_ids=plan.new_album_ids,
            moving=plan.moving,
            move_waits=any(f.move_waits for f in moving),
            messages=plan.messages,
            blocked=plan.preview.blocked,
            clashes=[
                ClashOut(from_=track_edits.relative(f.path), to=track_edits.relative(f.new_path))
                for f in plan.preview.files
                if f.clash
            ],
            confirm=plan.preview.confirm,
        )
    try:
        result = await library_edits.apply(plan.edit, confirm=body.confirm)
    except _EDIT_ERRORS as exc:
        return library_edits.refused(exc)
    return ArtistRenamedOut(entry_id=result.entry_id)


# --- Spelled two ways -------------------------------------------------------------------------


class SpellingOut(BaseModel):
    name: str
    tracks: int  # tracks crediting it, as artist or album artist


class SpellingGroupOut(BaseModel):
    spellings: list[SpellingOut]  # most tracks first; on a tie, an ASCII-only spelling first


class SpellingGroupsOut(BaseModel):
    groups: list[SpellingGroupOut]
    hidden: list[SpellingGroupOut]  # Not the same artist, until a new spelling joins


class SpellingsRequest(BaseModel):
    spellings: list[str] = Field(min_length=2)  # every spelling of the group, as listed


def _groups_out(groups: list[spelling.SpellingGroup]) -> list[SpellingGroupOut]:
    return [
        SpellingGroupOut(spellings=[SpellingOut(name=s.name, tracks=s.tracks) for s in g.spellings])
        for g in groups
    ]


@router.get("/spellings")
async def list_spellings(session: AsyncSession = Depends(get_session)) -> SpellingGroupsOut:
    """Artists Spelled two ways: names Navidrome makes into separate artists that differ only in
    case, accents, hyphens and dashes, or punctuation. Rename artist keeps one spelling."""
    shown, hidden = await spelling.spelling_groups(session)
    return SpellingGroupsOut(groups=_groups_out(shown), hidden=_groups_out(hidden))


@router.post("/spellings/dismiss", status_code=204)
async def dismiss_spellings(
    body: SpellingsRequest, session: AsyncSession = Depends(get_session)
) -> Response:
    """Not the same artist: hide this group of spellings, until another spelling joins it."""
    await spelling.dismiss(session, body.spellings)
    return Response(status_code=204)


@router.post("/spellings/flag", status_code=204)
async def flag_spellings(
    body: SpellingsRequest, session: AsyncSession = Depends(get_session)
) -> Response:
    """Flag again: show a hidden group of spellings again."""
    await spelling.undismiss(session, body.spellings)
    return Response(status_code=204)


# --- Write Release to files -------------------------------------------------------------------


class WriteReleaseRequest(BaseModel):
    dry_run: bool = False
    confirm: str | None = None


class WriteReleasePreviewOut(AlbumEditPreviewOut):
    matched: int  # tracks that get their release track id too
    unmatched: int  # tracks not on the Release: only the album id
    notes: list[str]  # plain words: which tracks get which id


@router.post("/albums/{album_id}/write-release", response_model=None)
async def write_album_release(
    album_id: int, body: WriteReleaseRequest, session: AsyncSession = Depends(get_session)
) -> AlbumEditedOut | WriteReleasePreviewOut | JSONResponse:
    """Write a hand-linked MusicBrainz Release's ids into the album's files: its Release id on
    every track, each matched track's release track id. One album-wide edit (PID prompt, one
    Undo entry); the link then comes from the tags. `dry_run` and `confirm` as in PATCH
    /albums/{id}. 409 when the album has no hand link to a MusicBrainz Release."""
    try:
        write = await album_edits.write_release(session, album_id)
    except track_edits.AlbumGoneError as exc:
        raise HTTPException(status_code=404, detail=ALBUM_GONE) from exc
    except album_edits.ReleaseNotWritable as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except TracklistUnavailable as exc:
        raise _unavailable(album_id, "musicbrainz", exc) from exc
    try:
        if body.dry_run:
            preview = await library_edits.preview(write.edit)
            return WriteReleasePreviewOut(
                **_preview_out(preview).model_dump(),
                moving=sum(f.new_path != f.path for f in preview.files),
                matched=write.matched,
                unmatched=write.unmatched,
                notes=write.notes,
            )
        result = await library_edits.apply(write.edit, confirm=body.confirm)
    except _EDIT_ERRORS as exc:
        return library_edits.refused(exc)
    return AlbumEditedOut(
        entry_id=result.entry_id,
        album_id=await album_edits.album_of(session, write.edit.files[0].track_id),
    )
