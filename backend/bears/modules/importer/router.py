import json
import logging
import mimetypes
from dataclasses import asdict
from pathlib import Path
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Request, UploadFile
from fastapi import Path as PathParam
from fastapi.responses import FileResponse, Response
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.requests import ClientDisconnect

from bears.config import settings
from bears.core import cover_search, http
from bears.core.cover_search import CoverSearchOut
from bears.core.covers import MAX_COVER_BYTES, find_front_cover
from bears.core.db import get_session
from bears.core.library_layout import UnusableLayoutError
from bears.core.metadata_apis import acoustid
from bears.core.tags import UnsupportedTagFormatError, audio_media_type
from bears.modules.importer import (
    album_accept,
    album_cover,
    album_review,
    album_state,
    chosen_cover,
    incoming_albums,
    service,
    uploads,
)
from bears.modules.importer.models import PendingImport
from bears.modules.importer.schemas import (
    AcceptRequest,
    AlbumAcceptOut,
    AlbumAcceptRequest,
    AlbumCandidate,
    AlbumCoverPick,
    AlbumLibraryCheckOut,
    AlbumPlacementRequest,
    AlbumReleaseSearchOut,
    AlbumReleaseSearchRequest,
    AlbumTagEdits,
    ChooseCoverRequest,
    GroupByHandRequest,
    HandledAlbumOut,
    HandTags,
    IncomingAlbumDetail,
    IncomingAlbumOut,
    LibraryTargetOut,
    LibraryTargetRequest,
    PendingImportOut,
    SearchRequest,
)
from bears.modules.importer.service import (
    ChooseCoverError,
    NotAwaitingReviewError,
    PidCollisionError,
    RejectNotAllowedError,
    ReplacementFailed,
    ReplacementRefused,
    RetryNotAllowedError,
    UndoRejectError,
    UnknownCandidateError,
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/importer", tags=["importer"])

_UNTAGGABLE = "Bears can't write tags to this file, so it can't be accepted."  # copy-ok: plain word
# The 404 for an Incoming track that's gone: the page acted on one that's been accepted,
# rejected or removed since it loaded.
TRACK_GONE = "This track is no longer waiting for review. Reload the page."


def _unusable_layout(pending_id: str, exc: UnusableLayoutError) -> HTTPException:
    """A 400 in plain words; the template error itself goes to the log."""
    logger.warning("library target for %s refused: %s", pending_id, exc)
    return HTTPException(
        status_code=400,
        detail="The library layout in Settings can't place this track. Check it for a typo, or "
        "a folder that leads outside your music library.",
    )


def _refused(exc: Exception) -> HTTPException:
    """409: the Incoming album can't do that now (Accept album runs, or it changed meanwhile)."""
    return HTTPException(status_code=409, detail=str(exc))


def _candidate_gone(exc: UnknownCandidateError) -> HTTPException:
    """A 409 for a request naming a Candidate the track no longer has (the page is out of date).
    `X-Error-Code` tells it apart from Accept's "already in your library" 409."""
    return HTTPException(
        status_code=409, detail=str(exc), headers={"X-Error-Code": "candidate_gone"}
    )


@router.get("/status")
async def status() -> dict[str, str | dict[str, str | None] | list[str]]:
    return {
        "module": "importer",
        "status": "ok",
        # Off (no user key), on, or a key AcoustID refused, with what the Incoming page shows.
        "acoustid": asdict(acoustid.status()),
        # The review page splits a Candidate's artist string by these, as Navidrome will.
        "artist_split": settings.navidrome_artist_split,
    }


@router.post("/rescan")
async def rescan(request: Request) -> dict[str, str]:
    await request.app.state.import_watcher.poll_once()
    return {"status": "ok"}


@router.put("/uploads/{upload_id}", status_code=201)
async def upload_file(
    request: Request, upload_id: str = PathParam(pattern=r"^[A-Za-z0-9-]{1,64}$"), path: str = ""
) -> dict[str, str]:
    """One file of an upload from the browser, as the raw request body, streamed to disk.
    `path` is the file's path inside the upload (`Album/CD2/01.flac`, or just `01.flac`);
    `upload_id` ties one upload's files together, so its folders are named once. 422 for a
    path or kind of file Bears won't take, 507 when the disk is full."""
    try:
        landed = await uploads.uploads.receive(
            settings.import_dir, upload_id, path, request.stream()
        )
    except uploads.UploadRefused as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except uploads.OutOfSpace as exc:
        raise HTTPException(status_code=507, detail=str(exc)) from exc
    except ClientDisconnect:
        # Cancel, or the page was left: the partial file is gone and nobody reads the answer.
        return Response(status_code=400)
    return {"path": str(landed)}


@router.get("/pending")
async def list_pending(
    status_filter: str | None = None, session: AsyncSession = Depends(get_session)
) -> list[PendingImportOut]:
    return await service.list_pending(session, status_filter)


@router.get("/albums")
async def list_incoming_albums(
    session: AsyncSession = Depends(get_session),
) -> list[IncomingAlbumOut]:
    """The Incoming albums and which Incoming tracks (`GET /pending` ids) are their members."""
    return await incoming_albums.list_albums(session)


@router.get("/albums/handled")
async def list_handled_albums(
    session: AsyncSession = Depends(get_session),
) -> list[HandledAlbumOut]:
    """Recently handled's Incoming albums: each accepted or rejected one as one entry."""
    return await album_accept.handled_albums(session)


# The 404 for an Incoming album that's gone: accepted, rejected, broken up or down to one file.
ALBUM_GONE = "This Incoming album is no longer waiting for review. Reload the page."
# The 404 for a member that's gone from its Incoming album (taken out, handled) meanwhile.
MEMBER_GONE = "This file is no longer in the Incoming album. Reload the page."


@router.post("/albums")
async def group_by_hand(
    body: GroupByHandRequest, session: AsyncSession = Depends(get_session)
) -> IncomingAlbumOut:
    """Review as an album: two or more single Incoming tracks become an Incoming album grouped
    by hand. 409 for fewer than two, one already in an album, or a requested file."""
    try:
        return await album_accept.group_by_hand(session, body.member_ids)
    except album_accept.MemberGone:
        raise HTTPException(status_code=404, detail=TRACK_GONE) from None
    except album_state.AlbumActionRefused as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@router.get("/albums/{album_id}")
async def get_incoming_album(
    album_id: str, session: AsyncSession = Depends(get_session)
) -> IncomingAlbumDetail:
    """The album panel: album Candidates and the chosen Release's tracks with the files on
    them."""
    try:
        return await album_review.album_detail(session, album_id)
    except album_review.AlbumGone:
        raise HTTPException(status_code=404, detail=ALBUM_GONE) from None


@router.put("/albums/{album_id}/release")
async def choose_album_release(
    album_id: str, body: AlbumCandidate, session: AsyncSession = Depends(get_session)
) -> IncomingAlbumDetail:
    """Choose another Release (one of the album Candidates, or a search result)."""
    if body.source not in album_review.SOURCES:
        raise HTTPException(status_code=400, detail="Bears doesn't know that Release source.")
    try:
        return await album_review.choose_release(session, album_id, body)
    except album_review.AlbumGone:
        raise HTTPException(status_code=404, detail=ALBUM_GONE) from None
    except album_state.AlbumActionRefused as exc:
        raise _refused(exc) from exc


@router.put("/albums/{album_id}/tag-edits")
async def edit_album_tags(
    album_id: str, body: AlbumTagEdits, session: AsyncSession = Depends(get_session)
) -> IncomingAlbumDetail:
    """Edit tags: the user's changes over the chosen Release's tags (all of them; empty: Undo
    my changes)."""
    try:
        return await album_review.edit_tags(session, album_id, body)
    except album_review.AlbumGone:
        raise HTTPException(status_code=404, detail=ALBUM_GONE) from None
    except album_state.AlbumActionRefused as exc:
        raise _refused(exc) from exc


@router.post("/albums/{album_id}/tag-by-hand")
async def start_album_tag_by_hand(
    album_id: str, session: AsyncSession = Depends(get_session)
) -> IncomingAlbumDetail:
    """Tag by hand: no Release, a form prefilled from the files (choosing a Release leaves
    it)."""
    try:
        return await album_review.start_tag_by_hand(session, album_id)
    except album_review.AlbumGone:
        raise HTTPException(status_code=404, detail=ALBUM_GONE) from None
    except album_state.AlbumActionRefused as exc:
        raise _refused(exc) from exc


@router.put("/albums/{album_id}/tag-by-hand")
async def save_album_tag_by_hand(
    album_id: str, body: HandTags, session: AsyncSession = Depends(get_session)
) -> IncomingAlbumDetail:
    """Store Tag by hand's form."""
    try:
        return await album_review.save_tag_by_hand(session, album_id, body)
    except album_review.AlbumGone:
        raise HTTPException(status_code=404, detail=ALBUM_GONE) from None
    except album_state.AlbumActionRefused as exc:
        raise _refused(exc) from exc


@router.post("/albums/{album_id}/release-search")
async def search_album_releases(
    album_id: str, body: AlbumReleaseSearchRequest, session: AsyncSession = Depends(get_session)
) -> AlbumReleaseSearchOut:
    try:
        return await album_review.search_releases(session, album_id, body.query)
    except album_review.AlbumGone:
        raise HTTPException(status_code=404, detail=ALBUM_GONE) from None


@router.put("/albums/{album_id}/placements/{member_id}")
async def place_album_member(
    album_id: str,
    member_id: str,
    body: AlbumPlacementRequest,
    session: AsyncSession = Depends(get_session),
) -> IncomingAlbumDetail:
    """Put a member on a Release track by hand ("<disc>-<position>"; null: Not on this
    Release)."""
    try:
        return await album_accept.place_member(session, album_id, member_id, body.track)
    except album_review.AlbumGone:
        raise HTTPException(status_code=404, detail=ALBUM_GONE) from None
    except album_accept.MemberGone:
        raise HTTPException(status_code=404, detail=MEMBER_GONE) from None
    except album_state.AlbumActionRefused as exc:
        raise _refused(exc) from exc


@router.post("/albums/{album_id}/members/{member_id}/take-out")
async def take_out_of_album(
    album_id: str, member_id: str, session: AsyncSession = Depends(get_session)
) -> dict[str, str]:
    """Take out of album: the member becomes a single Incoming track."""
    try:
        await album_accept.take_out(session, album_id, member_id)
    except album_review.AlbumGone:
        raise HTTPException(status_code=404, detail=ALBUM_GONE) from None
    except album_accept.MemberGone:
        raise HTTPException(status_code=404, detail=MEMBER_GONE) from None
    except album_state.AlbumActionRefused as exc:
        raise _refused(exc) from exc
    return {"status": "ok"}


@router.post("/albums/{album_id}/break-up")
async def break_up_album(
    album_id: str, session: AsyncSession = Depends(get_session)
) -> dict[str, str]:
    """Break up: every member becomes a single Incoming track."""
    try:
        await album_accept.break_up(session, album_id)
    except album_review.AlbumGone:
        raise HTTPException(status_code=404, detail=ALBUM_GONE) from None
    except album_state.AlbumActionRefused as exc:
        raise _refused(exc) from exc
    return {"status": "ok"}


@router.post("/albums/{album_id}/library-check")
async def check_album_library(
    album_id: str, session: AsyncSession = Depends(get_session)
) -> AlbumLibraryCheckOut:
    """Before Accept album: where each file goes, and the Navidrome PID verdicts for the ones
    whose library path holds a track already."""
    try:
        return await album_accept.library_check(session, album_id)
    except album_review.AlbumGone:
        raise HTTPException(status_code=404, detail=ALBUM_GONE) from None
    except UnusableLayoutError as exc:
        raise _unusable_layout(album_id, exc) from exc


@router.post("/albums/{album_id}/accept")
async def accept_album(
    album_id: str,
    body: AlbumAcceptRequest,
    request: Request,
    session: AsyncSession = Depends(get_session),
) -> IncomingAlbumDetail:
    """Accept album (and Try again): queues the job that puts every file into the library; the
    panel follows its `accept` progress. 409 when something holds it back, or when files would
    replace library tracks without `force` (Replace anyway)."""
    try:
        return await album_accept.start_accept(
            session, album_id, body.force, request.app.state.job_queue
        )
    except album_review.AlbumGone:
        raise HTTPException(status_code=404, detail=ALBUM_GONE) from None
    except album_state.AlbumActionRefused as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except PidCollisionError as exc:
        raise HTTPException(
            status_code=409, detail=exc.message, headers={"X-Error-Code": "replaces_tracks"}
        ) from exc
    except UnusableLayoutError as exc:
        raise _unusable_layout(album_id, exc) from exc


@router.get("/albums/{album_id}/accept")
async def album_accept_progress(
    album_id: str, session: AsyncSession = Depends(get_session)
) -> AlbumAcceptOut:
    """Accept album's progress; still answers once every file is in and the album is gone."""
    try:
        return await album_accept.accept_progress(session, album_id)
    except album_review.AlbumGone:
        raise HTTPException(status_code=404, detail=ALBUM_GONE) from None


@router.post("/albums/{album_id}/reject")
async def reject_album(
    album_id: str, session: AsyncSession = Depends(get_session)
) -> dict[str, str]:
    """Reject album: every member Rejected, one entry in Recently handled."""
    try:
        await album_accept.reject_album(session, album_id)
    except album_review.AlbumGone:
        raise HTTPException(status_code=404, detail=ALBUM_GONE) from None
    except album_state.AlbumActionRefused as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return {"status": "ok"}


@router.post("/albums/{album_id}/undo-reject")
async def undo_reject_album(
    album_id: str, session: AsyncSession = Depends(get_session)
) -> dict[str, str]:
    """Undo on a rejected Incoming album: every member back up for review, together."""
    try:
        await album_accept.undo_reject_album(session, album_id)
    except album_review.AlbumGone:
        raise HTTPException(status_code=404, detail="Nothing to undo here.") from None
    except UndoRejectError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return {"status": "ok"}


async def _album_review(
    session: AsyncSession, album_id: str
) -> tuple[album_review.Review, Path | None]:
    """The album and its library album folder, for its cover. 404 when it's gone."""
    try:
        found = await album_review.review(session, album_id)
    except album_review.AlbumGone:
        raise HTTPException(status_code=404, detail=ALBUM_GONE) from None
    return found, await album_review.target_folder(session, found)


@router.get("/albums/{album_id}/cover/{kind}")
async def get_album_cover(
    album_id: str,
    kind: Literal["chosen", "dropped", "folder"],
    session: AsyncSession = Depends(get_session),
) -> Response:
    """The album band's cover images: its stored Chosen cover, the dropped folder's cover
    image, or the library album folder's Folder cover; 404 when there's none. The file comes
    from the album's row and the library layout, never from the request."""
    found, folder = await _album_review(session, album_id)
    image = album_cover.image_file(found, kind, folder)
    if image is None:
        raise HTTPException(status_code=404, detail="no such cover")
    if isinstance(image, Path):
        media_type = mimetypes.guess_type(image.name)[0] or "application/octet-stream"
        return FileResponse(image, media_type=media_type)
    return Response(content=image.data, media_type=image.mime)


@router.put("/albums/{album_id}/chosen-cover")
async def choose_album_cover(
    album_id: str, body: AlbumCoverPick, session: AsyncSession = Depends(get_session)
) -> IncomingAlbumDetail:
    """Change cover: pick the cover every member gets. Fetched and checked right away: 422
    with a message for the user when it can't be used."""
    found, folder = await _album_review(session, album_id)
    try:
        await album_cover.choose(session, found, body, folder)
    except ChooseCoverError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except album_state.AlbumActionRefused as exc:
        raise _refused(exc) from exc
    return await get_incoming_album(album_id, session)


@router.put("/albums/{album_id}/chosen-cover/upload")
async def upload_album_cover(
    album_id: str, file: UploadFile, session: AsyncSession = Depends(get_session)
) -> IncomingAlbumDetail:
    """Upload an image (multipart field `file`) as the album's Chosen cover; 422 when it
    isn't a JPEG or PNG or is over the size cap."""
    found, _ = await _album_review(session, album_id)
    data = await file.read(MAX_COVER_BYTES + 1)
    try:
        await album_cover.choose_upload(session, found.album, data)
    except ChooseCoverError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except album_state.AlbumActionRefused as exc:
        raise _refused(exc) from exc
    return await get_incoming_album(album_id, session)


@router.delete("/albums/{album_id}/chosen-cover")
async def clear_album_cover(
    album_id: str, session: AsyncSession = Depends(get_session)
) -> IncomingAlbumDetail:
    """Use default: drop the album's Chosen cover."""
    found, _ = await _album_review(session, album_id)
    try:
        await album_cover.clear(session, found.album)
    except album_state.AlbumActionRefused as exc:
        raise _refused(exc) from exc
    return await get_incoming_album(album_id, session)


@router.get("/pending/{pending_id}")
async def get_pending(
    pending_id: str, session: AsyncSession = Depends(get_session)
) -> PendingImportOut:
    result = await service.get_pending(session, pending_id)
    if result is None:
        raise HTTPException(status_code=404, detail=TRACK_GONE)
    return result


@router.post("/pending/{pending_id}/library-target")
async def check_library_target(
    pending_id: str, body: LibraryTargetRequest, session: AsyncSession = Depends(get_session)
) -> LibraryTargetOut:
    """Pre-Accept "already in library" check for the selected Candidate / manual-edit tags."""
    try:
        result = await service.check_library_target(session, pending_id, body)
    except UnusableLayoutError as exc:
        raise _unusable_layout(pending_id, exc) from exc
    except UnknownCandidateError as exc:
        raise _candidate_gone(exc) from exc
    if result is None:
        raise HTTPException(status_code=404, detail=TRACK_GONE)
    return result


@router.post("/pending/{pending_id}/accept")
async def accept_pending(
    pending_id: str, body: AcceptRequest, session: AsyncSession = Depends(get_session)
) -> PendingImportOut:
    try:
        result = await service.accept_pending(session, pending_id, body)
    except PidCollisionError as exc:
        raise HTTPException(status_code=409, detail=exc.message) from exc
    except ReplacementRefused as exc:
        raise HTTPException(
            status_code=409, detail=str(exc), headers={"X-Error-Code": "replacement_refused"}
        ) from exc
    except ReplacementFailed as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc
    except UnsupportedTagFormatError as exc:
        logger.warning("accept of %s refused: %s", pending_id, exc)
        raise HTTPException(status_code=422, detail=_UNTAGGABLE) from exc
    except UnusableLayoutError as exc:
        raise _unusable_layout(pending_id, exc) from exc
    except UnknownCandidateError as exc:
        raise _candidate_gone(exc) from exc
    if result is None:
        raise HTTPException(status_code=404, detail=TRACK_GONE)
    return result


@router.post("/pending/{pending_id}/search")
async def search_pending(
    pending_id: str, body: SearchRequest, session: AsyncSession = Depends(get_session)
) -> PendingImportOut:
    with http.user_waiting():
        result = await service.search_candidates(session, pending_id, body.query)
    if result is None:
        raise HTTPException(status_code=404, detail=TRACK_GONE)
    return result


@router.post("/pending/{pending_id}/reject")
async def reject_pending(
    pending_id: str, session: AsyncSession = Depends(get_session)
) -> PendingImportOut:
    try:
        result = await service.reject_pending(session, pending_id)
    except RejectNotAllowedError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    if result is None:
        raise HTTPException(status_code=404, detail=TRACK_GONE)
    return result


@router.post("/pending/{pending_id}/retry")
async def retry_pending(
    pending_id: str, request: Request, session: AsyncSession = Depends(get_session)
) -> PendingImportOut:
    try:
        result = await service.retry_pending(session, pending_id, request.app.state.job_queue)
    except RetryNotAllowedError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    if result is None:
        raise HTTPException(status_code=404, detail=TRACK_GONE)
    return result


@router.post("/pending/{pending_id}/undo-reject")
async def undo_reject(
    pending_id: str, session: AsyncSession = Depends(get_session)
) -> PendingImportOut:
    try:
        result = await service.undo_reject(session, pending_id)
    except UndoRejectError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    if result is None:
        raise HTTPException(status_code=404, detail=TRACK_GONE)
    return result


@router.get("/handled")
async def list_recently_handled(
    session: AsyncSession = Depends(get_session),
) -> list[PendingImportOut]:
    """Recently handled: Incoming tracks accepted or rejected in the last 7 days."""
    return await service.list_recently_handled(session)


async def _incoming_file(session: AsyncSession, pending_id: str) -> Path:
    """An Incoming track's file. The path comes only from the row, never the request, and must
    still sit inside the import folder."""
    pending = await session.get(PendingImport, pending_id)
    if pending is None:
        raise HTTPException(status_code=404, detail=TRACK_GONE)
    path = Path(pending.source_path).resolve()
    if not path.is_relative_to(settings.import_dir.resolve()) or not path.is_file():
        raise HTTPException(status_code=404, detail="audio file not found")
    return path


@router.get("/pending/{pending_id}/audio")
async def stream_pending_audio(
    pending_id: str, session: AsyncSession = Depends(get_session)
) -> FileResponse:
    """Streams an Incoming track's file for in-browser preview. FileResponse handles Range
    requests (206) so the player can seek."""
    path = await _incoming_file(session, pending_id)
    return FileResponse(path, media_type=audio_media_type(path))


@router.get("/pending/{pending_id}/cover")
async def get_embedded_cover(
    pending_id: str, session: AsyncSession = Depends(get_session)
) -> Response:
    """An Incoming track's current Embedded cover; 404 when it has none."""
    path = await _incoming_file(session, pending_id)
    cover = find_front_cover(path)
    if cover is None:
        raise HTTPException(status_code=404, detail="no embedded cover")
    return Response(content=cover.data, media_type=cover.mime)


@router.get("/pending/{pending_id}/folder-cover")
async def get_folder_cover(
    pending_id: str,
    candidate_id: str | None = None,
    tags: str | None = None,
    session: AsyncSession = Depends(get_session),
) -> FileResponse:
    """The Folder cover of the album folder Accept would put the track in, for the given
    Candidate plus any manual-edit `tags` (a JSON object, as Accept's `tags_override`); 404 when
    that folder doesn't exist yet or has none. The path comes from the library layout, never
    straight from the request."""
    try:
        tags_override = json.loads(tags) if tags else None
        body = LibraryTargetRequest(candidate_id=candidate_id, tags_override=tags_override)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail="tags must be a JSON object") from exc
    try:
        path = await service.folder_cover(session, pending_id, body)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=TRACK_GONE) from exc
    except UnknownCandidateError as exc:
        raise _candidate_gone(exc) from exc
    if path is None:
        raise HTTPException(status_code=404, detail="no folder cover")
    media_type = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
    return FileResponse(path, media_type=media_type)


@router.get("/cover-search")
async def search_covers(q: str) -> CoverSearchOut:
    """Album covers from every cover search source; the ones that failed are named in `failed`
    rather than failing the search."""
    with http.user_waiting():
        return await cover_search.cover_search(q)


@router.put("/pending/{pending_id}/chosen-cover")
async def choose_cover(
    pending_id: str, body: ChooseCoverRequest, session: AsyncSession = Depends(get_session)
) -> PendingImportOut:
    """Pick the Chosen cover. It's fetched and checked right away: 422 with a message for the
    user when it can't be used."""
    try:
        result = await service.choose_cover(session, pending_id, body)
    except ChooseCoverError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except NotAwaitingReviewError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except UnknownCandidateError as exc:
        raise _candidate_gone(exc) from exc
    if result is None:
        raise HTTPException(status_code=404, detail=TRACK_GONE)
    return result


@router.put("/pending/{pending_id}/chosen-cover/upload")
async def upload_chosen_cover(
    pending_id: str, file: UploadFile, session: AsyncSession = Depends(get_session)
) -> PendingImportOut:
    """Upload an image (multipart field `file`) as the Chosen cover: 422 with a message for the
    user when it isn't a JPEG or PNG or is over the size cap. The file name and declared type
    are ignored; the bytes decide."""
    # One byte past the cap is enough to know it's too large, without reading all of it.
    data = await file.read(MAX_COVER_BYTES + 1)
    try:
        result = await service.choose_uploaded_cover(session, pending_id, data)
    except ChooseCoverError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except NotAwaitingReviewError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    if result is None:
        raise HTTPException(status_code=404, detail=TRACK_GONE)
    return result


@router.delete("/pending/{pending_id}/chosen-cover")
async def clear_chosen_cover(
    pending_id: str, session: AsyncSession = Depends(get_session)
) -> PendingImportOut:
    """Use default: drop the Chosen cover."""
    try:
        result = await service.clear_chosen_cover(session, pending_id)
    except NotAwaitingReviewError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    if result is None:
        raise HTTPException(status_code=404, detail=TRACK_GONE)
    return result


@router.get("/pending/{pending_id}/chosen-cover")
async def get_chosen_cover(
    pending_id: str, session: AsyncSession = Depends(get_session)
) -> Response:
    """The stored Chosen cover; 404 when there is none. The stored file is found by the row's
    id, never by the raw request path."""
    pending = await session.get(PendingImport, pending_id)
    if pending is None:
        raise HTTPException(status_code=404, detail=TRACK_GONE)
    image = chosen_cover.load(pending.id)
    if image is None:
        raise HTTPException(status_code=404, detail="no chosen cover")
    return Response(content=image.data, media_type=image.mime)
