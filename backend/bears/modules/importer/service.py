import asyncio
import json
import logging
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import mutagen
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from bears.config import settings
from bears.core.covers import (
    COVER_TOO_LARGE,
    MAX_COVER_BYTES,
    CoverDownloadError,
    CoverImage,
    UnsupportedImageError,
    clear_pictures,
    download_cover,
    find_folder_cover,
    find_front_cover,
    folder_cover_files,
    has_pictures,
    image_size,
    write_folder_cover,
    write_front_cover,
)
from bears.core.files import atomic_move
from bears.core.jobs import JobQueue
from bears.core.library import AlbumInLibrary, LibraryTrack, register_file
from bears.core.library_edits import EditFailed, EditRefused, set_aside
from bears.core.library_layout import UnusableLayoutError, layout_tags, render_library_path
from bears.core.navidrome_client import NavidromeClient
from bears.core.replaygain import LoudnessMeasurementError, measure_track_gain, write_track_gain
from bears.core.settings_store import get_setting, library_layout
from bears.core.tags import (
    TrackTags,
    UnsupportedTagFormatError,
    remove_leftover_tags,
    replacement_pid_impact,
    tags_after_write,
    write_tags,
)
from bears.modules.importer import chosen_cover, picked_recording, requested_files
from bears.modules.importer.candidate_sources import get_candidate_sources, with_disc_total
from bears.modules.importer.existing_album import (
    annotate_existing_album,
    existing_album,
    join_album_discs,
)
from bears.modules.importer.library_candidates import SOURCE as LIBRARY_SOURCE
from bears.modules.importer.library_candidates import album_name_candidates, library_candidates
from bears.modules.importer.matcher import MATCH_JOB, dedupe_merge, read_existing_tags
from bears.modules.importer.models import PendingImport
from bears.modules.importer.rejected_area import RETENTION, mark_rejected_now, rejected_location
from bears.modules.importer.schemas import (
    AcceptRequest,
    ChooseCoverRequest,
    ChosenCoverOut,
    LibraryTargetOut,
    LibraryTargetRequest,
    PendingImportOut,
    TrackCandidate,
)
from bears.modules.importer.status import HANDLED_STATUSES, REJECTABLE_STATUSES, IncomingStatus

logger = logging.getLogger(__name__)

MANUAL_SEARCH_LIMIT = 10  # per Candidate source


class RetryNotAllowedError(Exception):
    """Retry was asked for an Incoming track whose matching didn't error. The message is for
    the user."""


class RejectNotAllowedError(Exception):
    """Reject was asked for an Incoming track that isn't awaiting review or errored. The message
    is for the user."""


class SetAsideFailed(Exception):
    """Accept couldn't keep a copy of the library file it would replace, so it replaced nothing.
    The message is for the user."""


SET_ASIDE_FAILED = (
    "Couldn't keep a copy of the library file this would replace, so nothing was changed. "
    "Check that Bears' state folder has free space and can be written to."
)


class PidCollisionError(Exception):
    """Accept would replace a file already in the library and wasn't forced. `message` is plain
    copy for the user (`LibraryCollision.message()`): the target path and what replacing does to
    favorites, ratings and playlists. The technical PID verdict is `LibraryCollision.pid_reason`,
    shown only as a tooltip."""

    def __init__(self, message: str) -> None:
        self.message = message
        super().__init__(message)


def _file_length(path: Path) -> float | None:
    """How long the file plays, in seconds; None when mutagen can't read it."""
    try:
        audio = mutagen.File(path)
    except Exception:  # mutagen raises its own error per format
        return None
    return getattr(getattr(audio, "info", None), "length", None) or None


def _not_square_warning(cover: CoverImage | None) -> str | None:
    """The review page's word on a cover that isn't square, e.g. a video thumbnail a YouTube
    download embedded; None for a square one, or one whose size can't be read."""
    size = image_size(cover) if cover else None
    if size is None or size[0] == size[1]:
        return None
    return f"This cover isn't square ({size[0]} × {size[1]})."


async def _to_out(session: AsyncSession, pending: PendingImport) -> PendingImportOut:
    candidates = await _candidates(session, pending)
    # Existing album details and existing_tags only matter while a row awaits review; skip the
    # blocking library-folder and file reads for every other row, whose source_path may not even
    # exist on disk any more.
    existing_tags: dict[str, Any] = {}
    embedded: CoverImage | None = None
    has_embedded_pictures = False
    length: float | None = None
    review_warnings: list[str] = []
    cover_warning: str | None = None
    if pending.status == IncomingStatus.NEEDS_REVIEW:
        stored = [TrackCandidate(**c) for c in json.loads(pending.candidates_json)]
        _, not_picked = await picked_recording.picked_first(session, pending, stored)
        review_warnings = [not_picked] if not_picked else []
        source_path = Path(pending.source_path)
        file_tags = read_existing_tags(source_path)
        # Each Candidate as Accept would leave the file, so a kept track number counts too.
        final = [_final_tags(c.model_dump(), file_tags) for c in candidates]
        await annotate_existing_album(session, candidates, final)
        existing_tags = file_tags.as_dict()
        embedded = find_front_cover(source_path)
        has_embedded_pictures = has_pictures(source_path)
        length = _file_length(source_path)
        cover_warning = _not_square_warning(chosen_cover.load(pending.id) or embedded)
    return PendingImportOut(
        id=pending.id,
        source_path=pending.source_path,
        status=pending.status,
        candidates=candidates,
        chosen_candidate_id=pending.chosen_candidate_id,
        error=pending.error,
        matching_step=pending.matching_step,
        existing_tags=existing_tags,
        length=length,
        has_embedded_cover=embedded is not None,
        embedded_cover_is_jpeg_or_png=embedded is not None and _is_jpeg_or_png(embedded),
        has_embedded_pictures=has_embedded_pictures,
        chosen_cover=(
            ChosenCoverOut(source=pending.chosen_cover_source, url=pending.chosen_cover_url)
            if pending.chosen_cover_source and chosen_cover.exists(pending.id)
            else None
        ),
        rejected_path=pending.rejected_path,
        incoming_album_id=pending.incoming_album_id,
        requested=await requested_files.is_requested(session, pending),
        review_warnings=review_warnings,
        cover_warning=cover_warning,
        final_tags=json.loads(pending.final_tags_json) if pending.final_tags_json else None,
        library_path=pending.library_path,
        handled_at=pending.handled_at,
        created_at=pending.created_at,
        updated_at=pending.updated_at,
    )


def _is_jpeg_or_png(image: CoverImage) -> bool:
    """Whether the bytes really are a JPEG or PNG (an embedded picture may only claim to be)."""
    try:
        CoverImage.from_bytes(image.data)
    except UnsupportedImageError:
        return False
    return True


async def folder_cover(
    session: AsyncSession, pending_id: str, body: LibraryTargetRequest
) -> Path | None:
    """The Folder cover of the album the Incoming track would join (the selected Candidate plus
    any manual-edit tags, `_album_folder_cover`), or None when there is none. Raises LookupError
    for an unknown track, UnknownCandidateError for an unknown Candidate."""
    pending = await session.get(PendingImport, pending_id)
    if pending is None:
        raise LookupError(pending_id)
    try:
        target = await _library_target(session, pending, body)
    except UnusableLayoutError:
        # A layout template that can't render has no album folder; Accept reports it.
        return None
    return await _album_folder_cover(session, target)


async def _album_folder_cover(session: AsyncSession, target: "LibraryTarget") -> Path | None:
    """The Folder cover of the Existing album these tags join (its folder in the Library, the
    first one of a Scattered album), else of the folder Accept would put the track in; None when
    that folder doesn't exist yet or has none. Matches the Candidate's `folder_cover`."""
    album = await existing_album(session, target.final_tags)
    return find_folder_cover(album.folder if album is not None else target.path.parent)


class ChooseCoverError(Exception):
    """The picked cover can't become the Chosen cover: it's missing, can't be downloaded, or
    isn't a JPEG or PNG. The message is for the user."""


class NotAwaitingReviewError(Exception):
    """The Chosen cover was picked or cleared for an Incoming track that isn't awaiting review.
    The message is for the user."""


async def choose_cover(
    session: AsyncSession, pending_id: str, body: ChooseCoverRequest
) -> PendingImportOut | None:
    """Make the picked cover the Chosen cover: fetch it, check it's a JPEG or PNG, and store it
    in Bears' data folder, so a bad pick fails now rather than at Accept."""
    pending = await _reviewable(session, pending_id)
    if pending is None:
        return None
    image, source, url = await _picked_cover(session, pending, body)
    chosen_cover.store(pending.id, image)
    pending.chosen_cover_source = source
    pending.chosen_cover_url = url
    await session.commit()
    return await _to_out(session, pending)


async def choose_uploaded_cover(
    session: AsyncSession, pending_id: str, data: bytes
) -> PendingImportOut | None:
    """Make an uploaded image the Chosen cover, after the same JPEG/PNG check and size cap as a
    downloaded one."""
    pending = await _reviewable(session, pending_id)
    if pending is None:
        return None
    if len(data) > MAX_COVER_BYTES:
        raise ChooseCoverError(_sentence(COVER_TOO_LARGE))
    chosen_cover.store(pending.id, _checked(data))
    pending.chosen_cover_source = "upload"
    pending.chosen_cover_url = None
    await session.commit()
    return await _to_out(session, pending)


async def clear_chosen_cover(session: AsyncSession, pending_id: str) -> PendingImportOut | None:
    """Use default: forget the Chosen cover, so Accept goes back to the Cover art mode's rules."""
    pending = await _reviewable(session, pending_id)
    if pending is None:
        return None
    chosen_cover.remove(pending.id)
    pending.chosen_cover_source = None
    pending.chosen_cover_url = None
    await session.commit()
    return await _to_out(session, pending)


async def _reviewable(session: AsyncSession, pending_id: str) -> PendingImport | None:
    pending = await session.get(PendingImport, pending_id)
    if pending is not None and pending.status != IncomingStatus.NEEDS_REVIEW:
        logger.info("cover change refused for %s: status is %s", pending_id, pending.status)
        raise NotAwaitingReviewError(
            "The cover can only be changed while the track is waiting for review."
        )
    return pending


async def _picked_cover(
    session: AsyncSession, pending: PendingImport, body: ChooseCoverRequest
) -> tuple[CoverImage, str, str | None]:
    """The image a pick refers to, checked, the source it's recorded under, and the link it was
    downloaded from (None when it came from a file)."""
    if body.kind == "embedded":
        embedded = find_front_cover(Path(pending.source_path))
        if embedded is None:
            raise ChooseCoverError("This file has no embedded cover.")
        return _checked(embedded.data), "embedded", None

    if body.kind == "url":
        if not body.url or not body.url.startswith(("http://", "https://")):
            raise ChooseCoverError("The cover link must start with http:// or https://.")
        return await _downloaded(body.url), body.source or "url", body.url

    if body.kind == "folder":
        path = await folder_cover(session, pending.id, body)
        if path is None:
            raise ChooseCoverError("This album has no cover file.")
        try:
            data = path.read_bytes()
        except OSError as exc:
            logger.warning("album cover file %s not readable: %s", path, exc)
            raise ChooseCoverError("Couldn't read the album's cover file.") from exc
        return _checked(data), "folder", None

    if body.candidate_id is None:
        raise UnknownCandidateError(_UNKNOWN_CANDIDATE)
    candidate = TrackCandidate.model_validate(
        await _candidate_by_id(session, pending, body.candidate_id)
    )
    if not candidate.cover_url:
        raise ChooseCoverError("This result has no cover.")
    return await _downloaded(candidate.cover_url), candidate.source, candidate.cover_url


def _checked(data: bytes) -> CoverImage:
    try:
        return CoverImage.from_bytes(data)
    except UnsupportedImageError as exc:
        raise ChooseCoverError("That cover isn't a JPEG or PNG image.") from exc


async def _downloaded(url: str) -> CoverImage:
    try:
        return await download_cover(url)
    except CoverDownloadError as exc:
        raise ChooseCoverError(_sentence(str(exc))) from exc


def _sentence(message: str) -> str:
    """A core message ("the image is larger than 20 MB") as a sentence for the user."""
    return message[:1].upper() + message[1:] + "."


async def list_pending(session: AsyncSession, status: str | None = None) -> list[PendingImportOut]:
    query = select(PendingImport).order_by(PendingImport.created_at)
    if status is not None:
        query = query.where(PendingImport.status == status)
    result = await session.execute(query)
    return [await _to_out(session, row) for row in result.scalars().all()]


async def list_recently_handled(session: AsyncSession) -> list[PendingImportOut]:
    """Incoming tracks accepted or rejected within the retention window, newest first. Status
    tells the entries apart. Rows accepted before handled_at was recorded fall back to their
    last update time, so they still show up (as "details not recorded")."""
    cutoff = datetime.now(UTC) - RETENTION
    handled_at = func.coalesce(PendingImport.handled_at, PendingImport.updated_at)
    query = (
        select(PendingImport)
        .where(
            PendingImport.status.in_(HANDLED_STATUSES),
            or_(
                PendingImport.handled_at.is_not(None),
                PendingImport.status == IncomingStatus.ACCEPTED,
            ),
            handled_at >= cutoff,
        )
        .order_by(handled_at.desc())
    )
    result = await session.execute(query)
    return [await _to_out(session, row) for row in result.scalars().all()]


async def get_pending(session: AsyncSession, pending_id: str) -> PendingImportOut | None:
    pending = await session.get(PendingImport, pending_id)
    return await _to_out(session, pending) if pending is not None else None


async def reject_pending(session: AsyncSession, pending_id: str) -> PendingImportOut | None:
    pending = await session.get(PendingImport, pending_id)
    if pending is None:
        return None
    if pending.status not in REJECTABLE_STATUSES:
        logger.info("reject refused for %s: status is %s", pending_id, pending.status)
        raise RejectNotAllowedError(  # copy-ok: "error" is a plain word here
            "Only tracks waiting for review or with an error can be rejected."
        )
    source = Path(pending.source_path)
    if source.is_file():
        destination = rejected_location(settings.import_dir, pending.id, source)
        atomic_move(source, destination)
        mark_rejected_now(destination)
        pending.rejected_path = str(destination)
    pending.status = IncomingStatus.REJECTED
    pending.handled_at = datetime.now(UTC)
    await session.commit()
    # The Library row goes back to before the request (Missing, or the track as it was).
    await requested_files.close(pending)
    return await _to_out(session, pending)


class UndoRejectError(Exception):
    """Undo reject can't put the file back. The message is for the user."""


async def undo_reject(session: AsyncSession, pending_id: str) -> PendingImportOut | None:
    """Moves a rejected Incoming track's file back to where it was in the import folder and puts
    it back up for review with its existing Candidates (or back in error, if it had errored)."""
    pending = await session.get(PendingImport, pending_id)
    if pending is None:
        return None
    if pending.status != IncomingStatus.REJECTED:
        logger.info("undo reject refused for %s: status is %s", pending_id, pending.status)
        raise UndoRejectError("Only a rejected track can be restored.")  # copy-ok: plain word
    if pending.rejected_path is None or not Path(pending.rejected_path).is_file():
        raise UndoRejectError(  # copy-ok: "rejected" is a plain word here
            "The rejected file is gone: it was deleted, or cleaned up after 7 days."
        )
    rejected = Path(pending.rejected_path)
    destination = Path(pending.source_path)
    if destination.exists():
        logger.info("undo reject of %s refused: %s is taken", pending_id, destination)
        raise UndoRejectError(
            f"Can't restore it: another file named {destination.name} is now in its place."
        )

    atomic_move(rejected, destination)
    try:
        rejected.parent.rmdir()  # the per-track folder in the rejected area, now empty
    except OSError:
        pass
    pending.status = IncomingStatus.ERROR if pending.error else IncomingStatus.NEEDS_REVIEW
    pending.rejected_path = None
    pending.handled_at = None
    await session.commit()
    return await _to_out(session, pending)


async def retry_pending(
    session: AsyncSession, pending_id: str, job_queue: JobQueue
) -> PendingImportOut | None:
    """Re-run matching for an errored Incoming track: clears the error, puts it back to
    still-matching, and re-enqueues the match job. Refused for any other state."""
    pending = await session.get(PendingImport, pending_id)
    if pending is None:
        return None
    if pending.status != IncomingStatus.ERROR:
        logger.info("retry refused for %s: status is %s", pending_id, pending.status)
        raise RetryNotAllowedError(
            "Only a track whose matching hit an error can be retried."  # copy-ok: plain word
        )
    pending.status = IncomingStatus.SCANNING
    pending.error = None
    pending.matching_step = None
    await session.commit()
    await job_queue.enqueue(
        MATCH_JOB, {"pending_import_id": pending.id, "source_path": pending.source_path}
    )
    return await _to_out(session, pending)


async def search_candidates(
    session: AsyncSession, pending_id: str, query: str
) -> PendingImportOut | None:
    pending = await session.get(PendingImport, pending_id)
    if pending is None:
        return None

    existing = [TrackCandidate(**c) for c in json.loads(pending.candidates_json)]
    results = await asyncio.gather(
        *(
            source.search(query, MANUAL_SEARCH_LIMIT)
            for source in get_candidate_sources().manual_search
        )
    )
    new_candidates = [candidate for source_results in results for candidate in source_results]

    merged = dedupe_merge(existing, new_candidates)
    pending.candidates_json = json.dumps([c.model_dump() for c in merged])
    await session.commit()
    return await _to_out(session, pending)


@dataclass(frozen=True)
class LibraryCollision:
    """A library file already sits where Accept would put the Incoming track: the Navidrome PID
    verdicts for replacing it, each True / False, or None when unknown (the existing file's tags
    can't be read).

    The message depends on `album_pid_changes` only, not on the track PID, on purpose. Replace
    writes to the library file's own path, and Navidrome 0.65 and 0.66 keep a file's
    `media_file.id` at the same path whatever its PID does; favorites, ratings and playlist
    entries point at that id. An album PID change does show: the album gets a new id, its star
    and rating go with the replaced track, and an album with other tracks splits in two.
    Measured: importer backlog issue 25, `docs/navidrome-pid.md`. The track PID check still runs
    (CLAUDE.md's Navidrome PID rule) and stays in `pid_reason`: it is what matters once a file
    moves."""

    target_path: Path
    pid_changes: bool | None
    album_pid_changes: bool | None
    pid_reason: str
    # The new file is of another format, so it takes the place of `target_path` under another
    # file name: Navidrome then matches it to the old track only by the track PID.
    new_file: bool = False

    def verdict(self) -> str:
        """What replacing does, in plain words: the inline warning shows it (`replace_verdict`)
        and the 409 ends with it, so the two never disagree. `pid_reason` stays out of it."""
        if self.new_file and self.pid_changes is not False:
            lost = "don't" if self.pid_changes else "may not"
            return (
                "The new file is of another format, so it gets another file name, and Navidrome "
                f"{'can' if self.pid_changes else 'may'}not tell it's the same track: its "
                f"favorites, ratings and playlist entries {lost} carry over."
            )
        return {
            False: "Replacing it is safe: favorites, ratings and playlists carry over.",
            True: (
                "Replacing it keeps the track's favorites, ratings and playlist entries, but "
                "changes its album's identity in Navidrome: if the album has other tracks, it "
                "splits in two, and the album's favorite and rating go with this track only."
            ),
            None: (
                "Bears couldn't read the existing file. Replacing it keeps the track's "
                "favorites, ratings and playlist entries, but Bears can't tell whether its "
                "album's favorite and rating carry over."
            ),
        }[self.album_pid_changes]

    def message(self) -> str:
        """User-facing text for the 409."""
        return f"This track is already in your library at {self.target_path}. {self.verdict()}"


class UnknownCandidateError(ValueError):
    """A request named a Candidate the Incoming track doesn't have (the page is out of date).
    The message is for the user."""


_UNKNOWN_CANDIDATE = "This result is gone. Reload the track and pick again."


async def _candidates(session: AsyncSession, pending: PendingImport) -> list[TrackCandidate]:
    """The Incoming track's Candidates as served: while it awaits review, what its Download
    request asks for (a Replacement Candidate or a pinned Library Candidate, `requested_files`;
    for a Discovery request, its picked recording's Candidate, `picked_recording`) on top,
    then its Library Candidates (computed now), then the stored ones in their order, with the
    Library Candidates found by album name right below the first stored one not already on top
    (when the picked recording's Candidate is the best stored one, that's the second best).
    Never first, so never the default pick."""
    stored = [TrackCandidate(**c) for c in json.loads(pending.candidates_json)]
    if pending.status != IncomingStatus.NEEDS_REVIEW:
        return stored
    source_path = Path(pending.source_path)
    requested = await requested_files.requested_candidate(session, pending)
    picked, _ = await picked_recording.picked_first(session, pending, stored)
    top = [c for c in (requested, picked) if c is not None]
    rest = [c for c in stored if c is not picked]
    library = [
        c
        for c in await library_candidates(session, stored, source_path)
        if all(c.id != t.id for t in top)
    ]
    first = top + library + rest[:1]
    if not first:
        return []
    by_name = await album_name_candidates(session, stored, source_path, top + library)
    served = first + by_name + rest[1:]
    # Each with the disc it takes in the Library album it joins, so the tag comparison, the
    # library path and Accept all use it (issue 39).
    file_tags = read_existing_tags(source_path)
    final = [_final_tags(c.model_dump(), file_tags) for c in served]
    await join_album_discs(session, served, final, source_path.stem)
    return served


async def _candidate_by_id(
    session: AsyncSession, pending: PendingImport, candidate_id: str
) -> dict[str, Any]:
    """The Incoming track's Candidate with this `id` (a Library Candidate included);
    UnknownCandidateError when there's none."""
    candidates = await _candidates(session, pending)
    for candidate in candidates:
        if candidate.id == candidate_id:
            return candidate.model_dump()
    logger.info("no Candidate %r for %s (it has %d)", candidate_id, pending.id, len(candidates))
    raise UnknownCandidateError(_UNKNOWN_CANDIDATE)


@dataclass(frozen=True)
class LibraryTarget:
    """What Accept builds on: the selected Candidate (or {} without one), the tags it writes,
    and the library path the file goes to. `replaces`: the Library file a duplicate Library
    Candidate replaces, when that is another file than `path` (another format)."""

    candidate: dict[str, Any]
    tags: TrackTags
    path: Path
    replaces: Path | None = None
    # The fields to clear, when the caller decides them (Accept album: by the Release's source).
    clear_fields: tuple[str, ...] | None = None
    # The Incoming file's own tags, before Accept (issue 38: they fill `final_tags`).
    file_tags: TrackTags = TrackTags()

    @property
    def final_tags(self) -> TrackTags:
        """The tags the file holds after Accept writes `tags`: where they leave a field blank,
        the file keeps its own value unless Accept clears it. What places the file."""
        return tags_after_write(self.file_tags, self.tags, clear=self.clear)

    @property
    def clear(self) -> tuple[str, ...]:
        """The fields Accept removes from the file where `tags` leaves them blank: a Library
        Candidate takes the album's Release ids, so where the album has none, neither may the
        file keep its own (it would put the track on another Navidrome album). The PID check
        uses the same, so its verdict describes the file Accept writes. And a disc the Library
        album it joins has none of (`disc_cleared`, issue 39)."""
        return self.clear_fields if self.clear_fields is not None else _cleared(self.candidate)


def _cleared(candidate: dict[str, Any]) -> tuple[str, ...]:
    """The fields Accept with this Candidate clears, unless its caller decides them."""
    fields = _RELEASE_ID_FIELDS if candidate.get("source") == LIBRARY_SOURCE else ()
    return (*fields, "disc") if candidate.get("disc_cleared") else fields


async def _library_target(
    session: AsyncSession, pending: PendingImport, body: LibraryTargetRequest
) -> LibraryTarget:
    """Where Accept would put the Incoming track: the selected Candidate (else the first, else
    none) plus any manual-edit overrides. A duplicate Library Candidate goes where the Library
    track it duplicates is (ticket 03: Replace it, or Reject); a track joining an Existing album
    goes into that album's folder (so it doesn't become Scattered); else the layout template
    places it. A MusicBrainz Candidate brings its Release's disc total (`with_disc_total`)."""
    candidate = await with_disc_total(
        await _selected_candidate(session, pending, body.candidate_id)
    )
    tags = _written_tags(candidate, body.tags_override)
    source_path = Path(pending.source_path)
    target = LibraryTarget(candidate, tags, source_path, file_tags=read_existing_tags(source_path))
    present = await _duplicated_track(session, candidate)
    if present is not None:
        here = present.with_suffix(source_path.suffix)
        return replace(target, path=here, replaces=present if here != present else None)
    # Placed by the tags the file will have, so a value kept from the file reaches its path.
    return replace(target, path=await library_path_for(session, target.final_tags, source_path))


def _written_tags(candidate: dict[str, Any], overrides: dict[str, Any] | None = None) -> TrackTags:
    """The tags Accept writes for this Candidate plus any manual-edit overrides."""
    # Both lists always set, so Accept never leaves the download's own (a Candidate stored before
    # it had lists counts as having none).
    no_lists = {"artists": [], "album_artists": []}
    return TrackTags.from_mapping({**no_lists, **candidate, **(overrides or {})})


def _final_tags(candidate: dict[str, Any], file_tags: TrackTags) -> TrackTags:
    """The tags a file with `file_tags` would hold after Accept with this Candidate."""
    return tags_after_write(file_tags, _written_tags(candidate), clear=_cleared(candidate))


async def library_path_for(session: AsyncSession, tags: TrackTags, source_path: Path) -> Path:
    """Where a file with these tags goes: into the Existing album it joins (its folder, so it
    doesn't become Scattered), else where the library layout template places it. Raises
    UnusableLayoutError."""
    path = render_library_path(
        settings.library_dir,
        await library_layout(session),
        layout_tags(tags.as_dict(), source_path),
    )
    folder = _album_folder_for(await existing_album(session, tags), tags.disc)
    return folder / path.name if folder is not None else path


async def _duplicated_track(session: AsyncSession, candidate: dict[str, Any]) -> Path | None:
    """The file of the Library track a duplicate Library Candidate duplicates, if still there."""
    fit = candidate.get("library_fit") or {}
    if candidate.get("source") != LIBRARY_SOURCE or fit.get("kind") != "duplicate":
        return None
    track_id = fit.get("present_track_id")
    row = await session.get(LibraryTrack, track_id) if track_id is not None else None
    return Path(row.path) if row is not None else None


def _album_folder_for(album: AlbumInLibrary | None, disc: int | None) -> Path | None:
    """The folder a track joining this Library album goes into: the album's one folder, or (per-
    disc folders) its disc's folder; None for a Scattered album or a new disc."""
    if album is None:
        return None
    folders = {Path(t.path).parent for t in album.tracks}
    if len(folders) == 1:
        return folders.pop()
    by_disc: dict[int, set[Path]] = {}
    for t in album.tracks:
        by_disc.setdefault(t.disc or 1, set()).add(Path(t.path).parent)
    if any(len(f) != 1 for f in by_disc.values()) or len(by_disc) != len(folders):
        return None  # Scattered
    disc_folder = by_disc.get(disc or 1)
    return next(iter(disc_folder)) if disc_folder else None


async def _resolve_library_target(
    session: AsyncSession, pending: PendingImport, body: LibraryTargetRequest
) -> tuple[LibraryTarget, LibraryCollision | None]:
    """The library target and (if a file already sits there) the Navidrome PID verdict for
    replacing it. Shared by the pre-Accept check and Accept itself so the warning the user sees
    and the conflict Accept raises can never disagree."""
    target = await _library_target(session, pending, body)
    return target, collision_at(target, Path(pending.source_path))


def collision_at(target: LibraryTarget, source: Path) -> LibraryCollision | None:
    """The Navidrome PID verdict for writing `source` with `target.tags` over the library file
    at the target, or None when no file sits there."""
    target_path = target.replaces or target.path
    if not target_path.exists():
        # A brand-new import has no Navidrome PID to protect.
        return None
    # A file already sits at the target, i.e. a re-import of a track Navidrome may already
    # have a Persistent ID for (Navidrome PID rule, CLAUDE.md). Accept retags the Incoming file
    # and moves it over the library file, so compare against what that file will hold.
    try:
        impact = replacement_pid_impact(target_path, source, target.tags, clear=target.clear)
        collision = LibraryCollision(
            target_path,
            impact.track.changes,
            impact.album.changes,
            f"track PID: {impact.track.reason}; album PID: {impact.album.reason}",
            new_file=target.replaces is not None,
        )
    except UnsupportedTagFormatError as exc:
        logger.warning("can't check the Navidrome PID of %s: %s", target_path, exc)
        collision = LibraryCollision(
            target_path,
            None,
            None,
            "unknown: can't read the existing library file's tags to check its Navidrome PID",
            new_file=target.replaces is not None,
        )
    return collision


async def check_library_target(
    session: AsyncSession, pending_id: str, body: LibraryTargetRequest
) -> LibraryTargetOut | None:
    """What Accept would do with these tags, without doing it: target path, whether a library
    track already exists there, the PID verdict for replacing it, and the album folder's
    Folder cover."""
    pending = await session.get(PendingImport, pending_id)
    if pending is None:
        return None
    selected = await _selected_candidate(session, pending, body.candidate_id)
    if selected.get("source") == requested_files.SOURCE:
        # A Replacement takes the Library track's place on purpose (no Replace prompt).
        path = await requested_files.replacement_path(
            session, TrackCandidate(**selected), Path(pending.source_path)
        )
        if path is not None:
            folder = find_folder_cover(path.parent)
            return LibraryTargetOut(
                target_path=str(path),
                exists=False,
                folder_cover=folder.name if folder is not None else None,
            )
    target, collision = await _resolve_library_target(session, pending, body)
    folder = await _album_folder_cover(session, target)
    return LibraryTargetOut(
        target_path=str(target.path),
        exists=collision is not None,
        pid_changes=collision.pid_changes if collision is not None else None,
        album_pid_changes=collision.album_pid_changes if collision is not None else None,
        replace_verdict=collision.verdict() if collision is not None else None,
        pid_reason=collision.pid_reason if collision is not None else None,
        folder_cover=folder.name if folder is not None else None,
    )


_RELEASE_ID_FIELDS = ("musicbrainz_albumid", "musicbrainz_releasetrackid")


async def accept_pending(
    session: AsyncSession, pending_id: str, body: AcceptRequest
) -> PendingImportOut | None:
    pending = await session.get(PendingImport, pending_id)
    if pending is None:
        return None
    selected = await _selected_candidate(session, pending, body.candidate_id)
    if selected.get("source") == requested_files.SOURCE:
        return await _accept_replacement(session, pending, TrackCandidate(**selected))

    target, collision = await _resolve_library_target(session, pending, body)
    # Replacing a library track always needs explicit confirmation, whatever the PID verdict:
    # the inline warning can be missed (spec story 40).
    if collision is not None and not body.force:
        raise PidCollisionError(collision.message())

    warnings = await accept_into_library(session, pending, target)
    disc_warning = target.candidate.get("disc_warning")
    if disc_warning and target.final_tags.disc is None:
        warnings.insert(0, disc_warning)

    try:
        await NavidromeClient().start_scan()
    except Exception as exc:
        logger.warning("Navidrome rescan trigger failed (non-fatal): %s", exc)

    out = await _to_out(session, pending)
    out.warning = " ".join(warnings) or None
    return out


@dataclass(frozen=True)
class AlbumCover:
    """The one cover Accept album gives every member, fetched once (None: nothing to write,
    e.g. it couldn't be had, or the library album's Folder cover is kept); `chosen`: the user
    picked it, so in file mode it replaces the album's Folder cover."""

    image: CoverImage | None
    chosen: bool = False


async def accept_into_library(
    session: AsyncSession,
    pending: PendingImport,
    target: LibraryTarget,
    album_cover: AlbumCover | None = None,
) -> list[str]:
    """Accept's work on one file, after the PID check: Leftover tags out, `target.tags` in,
    ReplayGain, the move into its album folder, its cover (the album's one cover when
    `album_cover` is given, else the track's own by today's rules); the row ACCEPTED and
    committed, the track registered in the Library. No Navidrome rescan: the caller asks for
    one (Accept album asks once for all its files). Returns the warnings for the user. Raises
    `SetAsideFailed`, with nothing changed, when the library file it replaces can't be kept."""
    source_path = Path(pending.source_path)
    if target.path.is_file():
        # The library file the move replaces (a Replace of the same format, or a confirmed
        # collision at the layout path): a copy kept a while in the set-aside area, made first
        # so nothing changes if it fails. A copy, so the library path is never empty.
        try:
            set_aside.copy_aside(set_aside.new_folder(), target.path)
        except OSError as exc:
            logger.warning("can't set %s aside before Accept", target.path, exc_info=True)
            raise SetAsideFailed(SET_ASIDE_FAILED) from exc
    # Leftover tags go first, so a field the Candidate leaves blank keeps the file's value.
    remove_leftover_tags(source_path)
    write_tags(source_path, target.tags, clear=target.clear)
    # Before the move, so the Navidrome scan Accept triggers sees the ReplayGain tags too.
    replaygain_warning = await _apply_replaygain(session, source_path)
    # Read back rather than `target.tags`, so a value kept from the file is recorded too.
    final_tags = read_existing_tags(source_path)
    atomic_move(source_path, target.path)
    if target.replaces is not None:
        # The file of another format it replaces: kept a while in the set-aside area, not lost.
        set_aside.move_aside(set_aside.new_folder(), target.replaces)
    # Only once the track is in its album folder: a failed move must leave nothing behind there.
    if album_cover is not None:
        cover_warning = await _apply_album_cover(session, target.path, album_cover)
    else:
        cover_warning = await _apply_cover(session, pending, target.path, target.candidate)

    if target.candidate.get("source") == LIBRARY_SOURCE:
        # Library Candidates aren't stored; keep the one accepted, so the record names it.
        stored = json.loads(pending.candidates_json)
        pending.candidates_json = json.dumps([target.candidate, *stored])
    pending.status = IncomingStatus.ACCEPTED
    pending.chosen_candidate_id = target.candidate.get("id")
    pending.final_tags_json = json.dumps(final_tags.as_dict())
    pending.library_path = str(target.path)
    pending.handled_at = datetime.now(UTC)
    pending.chosen_cover_source = None
    pending.chosen_cover_url = None
    await session.commit()
    chosen_cover.remove(pending.id)
    # Before registering: a Missing track it fills would otherwise cancel its request first.
    await requested_files.close(pending)
    await _register_in_library(target.path, moved_from=target.replaces)
    return [w for w in (replaygain_warning, cover_warning) if w]


class ReplacementRefused(Exception):
    """Accept of a Replacement Candidate can't be done now (a Pending move, the track gone, a
    Library edit refused). The message is for the user."""


class ReplacementFailed(Exception):
    """Accept of a Replacement Candidate failed and every file was put back. The message is for
    the user."""


async def _accept_replacement(
    session: AsyncSession, pending: PendingImport, candidate: TrackCandidate
) -> PendingImportOut:
    """Accept = Replace for a Redownload: the new audio swapped in as an undoable Library edit
    under the Library track's tags as they are now (`requested_files.accept_replacement`)."""
    replaygain_on = await get_setting(session, "library.replaygain") == "on"
    # The edit engine writes with its own session; an open read here would block it.
    await session.commit()

    async def replaygain(path: Path) -> str | None:
        return await _measure_replaygain(path) if replaygain_on else None

    try:
        path, warning = await requested_files.accept_replacement(
            candidate, Path(pending.source_path), replaygain
        )
    except (requested_files.ReplacementWaiting, EditRefused) as exc:
        raise ReplacementRefused(str(exc)) from exc
    except EditFailed as exc:
        raise ReplacementFailed(str(exc)) from exc

    stored = json.loads(pending.candidates_json)
    pending.candidates_json = json.dumps([candidate.model_dump(), *stored])
    pending.status = IncomingStatus.ACCEPTED
    pending.chosen_candidate_id = candidate.id
    pending.final_tags_json = json.dumps(read_existing_tags(path).as_dict())
    pending.library_path = str(path)
    pending.handled_at = datetime.now(UTC)
    pending.chosen_cover_source = None
    pending.chosen_cover_url = None
    await session.commit()
    chosen_cover.remove(pending.id)
    await requested_files.close(pending)
    out = await _to_out(session, pending)
    out.warning = warning
    return out


async def _selected_candidate(
    session: AsyncSession, pending: PendingImport, candidate_id: str | None
) -> dict[str, Any]:
    """The Candidate named (else the first, else {} without any)."""
    if candidate_id is not None:
        return await _candidate_by_id(session, pending, candidate_id)
    candidates = await _candidates(session, pending)
    return candidates[0].model_dump() if candidates else {}


async def _register_in_library(path: Path, moved_from: Path | None = None) -> None:
    """Put the accepted track (after its cover step, which may have changed the file) in the
    Library tables now rather than at the next scan; a Replace updates the existing row (the one
    at `moved_from` when it replaced a file of another format), keeping its id. A failure is only
    logged: the next Library scan catches it up."""
    try:
        await register_file(path, moved_from=moved_from)
    except Exception:
        logger.warning("accepted track %s not registered in the Library", path, exc_info=True)


async def _apply_replaygain(session: AsyncSession, path: Path) -> str | None:
    """With the ReplayGain setting on, measure the Incoming track and write its ReplayGain track
    gain/peak (removing any album gain it brought along). Returns a warning for the user when
    that didn't work out (plain words; the detail goes to the log); a ReplayGain problem never
    stops Accept. Loudness tags aren't in any Navidrome PID expression, so this can't change the
    track's PID (docs/navidrome-pid.md)."""
    if await get_setting(session, "library.replaygain") != "on":
        return None
    return await _measure_replaygain(path)


async def _measure_replaygain(path: Path) -> str | None:
    """Measure and write the track's ReplayGain. Returns a warning for the user when that didn't
    work out."""
    try:
        gain = await asyncio.to_thread(measure_track_gain, path)
    except LoudnessMeasurementError as exc:
        logger.warning("ReplayGain for %s not measured: %s", path, exc)
        return "Accepted without ReplayGain: couldn't measure the track's loudness."
    try:
        await asyncio.to_thread(write_track_gain, path, gain)
    except UnsupportedTagFormatError as exc:
        logger.warning("ReplayGain for %s not written: %s", path, exc)
        return "Accepted without ReplayGain: this file type can't store it."
    except Exception:
        logger.warning("ReplayGain for %s not written", path, exc_info=True)
        return "Accepted without ReplayGain: couldn't save it to the file."
    return None


async def _apply_cover(
    session: AsyncSession, pending: PendingImport, path: Path, candidate: dict[str, Any]
) -> str | None:
    """Give the accepted track, already moved to `path` in its album folder, the cover Accept
    promises (GLOSSARY.md, Cover art): the Chosen cover when there is one, else the Cover art
    mode's default. Returns a warning for the user when that didn't work out; a cover problem
    never stops Accept. Pictures aren't in any Navidrome PID expression, so this can't change
    the track's PID (docs/navidrome-pid.md)."""
    chosen = chosen_cover.load(pending.id) if pending.chosen_cover_source else None
    lost = None
    if pending.chosen_cover_source and chosen is None:
        logger.warning("stored Chosen cover for %s is missing or unreadable", pending.id)
        lost = "The cover you chose couldn't be found, so the default cover was used."
    candidate_cover_url = candidate.get("cover_url")
    if await get_setting(session, "library.cover_art_mode") == "file":
        warning = await _apply_folder_cover(path, candidate_cover_url, chosen)
    else:
        warning = await _apply_embedded_cover(path, candidate_cover_url, chosen)
    return " ".join(w for w in (lost, warning) if w) or None


async def _apply_album_cover(session: AsyncSession, path: Path, cover: AlbumCover) -> str | None:
    """Give one member of an Incoming album, already at `path`, the album's one cover by the
    Cover art mode. Embedded mode: it becomes the file's front cover (other pictures stay).
    File mode: it becomes the album's Folder cover once, replacing any only when the user chose
    it, else filling a missing one; then the embedded pictures are cleared, as for a single
    track, only once the album has a Folder cover. Returns a warning for the user (the same
    words for every file, so Accept album shows it once). Pictures aren't in any Navidrome PID
    expression (docs/navidrome-pid.md)."""
    image = cover.image
    if await get_setting(session, "library.cover_art_mode") != "file":
        if image is None:
            return None
        try:
            write_front_cover(path, image)
        except Exception:
            logger.warning("album cover for %s not embedded", path, exc_info=True)
            return "Couldn't embed the album's cover in every file."
        return None

    album_dir = path.parent
    warning = None
    present = folder_cover_files(album_dir)
    already = len(present) == 1 and present[0].read_bytes() == image.data if image else False
    if image is not None and not already and (cover.chosen or not present):
        try:
            if cover.chosen:
                _replace_folder_cover(album_dir, image)
            else:
                write_folder_cover(album_dir, image)
        except OSError:
            logger.warning("album cover for %s not written", path, exc_info=True)
            warning = "Couldn't write the album's folder cover."
    if find_folder_cover(album_dir) is None and has_pictures(path):
        return warning
    return _clear_embedded(path) or warning


def _replace_folder_cover(album_dir: Path, image: CoverImage) -> None:
    """A Chosen cover becomes the album's only Folder cover; the old Folder cover files go to
    one set-aside folder (made only when there are any), not deleted."""
    folder: list[Path] = []

    def aside() -> Path:
        if not folder:
            folder.append(set_aside.new_folder())
        return folder[0]

    set_aside.replace_folder_cover(album_dir, image, aside)


async def _apply_embedded_cover(
    path: Path, candidate_cover_url: str | None, chosen: CoverImage | None
) -> str | None:
    """Embedded mode: a Chosen cover replaces the front cover (other pictures stay). Without
    one, an existing Embedded cover is kept and a missing one is filled from the selected
    Candidate's cover. A Folder cover is never touched. Returns a warning for the user when that
    didn't work out."""
    if chosen is not None:
        try:
            write_front_cover(path, chosen)
        except Exception:
            logger.warning("chosen cover for %s not embedded", path, exc_info=True)
            if find_front_cover(path) is not None:
                return "Couldn't embed the cover you chose. The embedded cover was kept."
            return "Accepted without a cover: couldn't embed the cover you chose."
        return None
    try:
        if find_front_cover(path) is not None or not candidate_cover_url:
            return None
        write_front_cover(path, await download_cover(candidate_cover_url))
    except CoverDownloadError as exc:
        logger.warning("cover for %s not embedded: %s", path, exc)
        return f"Accepted without a cover: {exc}."  # exc-text-ok: CoverDownloadError is copy
    except Exception:
        logger.warning("cover for %s not embedded", path, exc_info=True)
        return "Accepted without a cover: couldn't embed it."
    return None


async def _apply_folder_cover(
    path: Path, candidate_cover_url: str | None, chosen: CoverImage | None
) -> str | None:
    """File mode: a Chosen cover becomes the album's only Folder cover, replacing any there.
    Without one, an existing Folder cover is kept; otherwise `cover.<ext>` is written from the
    selected Candidate's cover, else from the file's Embedded cover. Then every embedded picture
    is cleared, but only once the album has a Folder cover or the file has no picture at all (a
    lone back cover counts), so art is never lost. Returns a warning for the user when that
    didn't work out."""
    album_dir = path.parent
    if chosen is not None:
        try:
            _replace_folder_cover(album_dir, chosen)
        except OSError:
            logger.warning("album cover for %s not replaced", path, exc_info=True)
            return "Couldn't replace the album cover. The embedded cover was kept."
        return _clear_embedded(path)

    warning = None
    if find_folder_cover(album_dir) is None:
        warning = await _write_default_folder_cover(path, candidate_cover_url)
    if find_folder_cover(album_dir) is None and has_pictures(path):
        return warning
    return _clear_embedded(path) or warning


async def _write_default_folder_cover(path: Path, candidate_cover_url: str | None) -> str | None:
    """Write the album's first Folder cover from the selected Candidate's cover, else from the
    file's Embedded cover. Returns a warning for the user when that didn't work out."""
    download_error = None
    if candidate_cover_url:
        try:
            return _write_folder_cover(path, await download_cover(candidate_cover_url))
        except CoverDownloadError as exc:
            logger.warning("candidate cover for %s not used: %s", path, exc)
            download_error = str(exc)
    embedded = find_front_cover(path)
    if embedded is None:
        return f"Accepted without a cover: {download_error}." if download_error else None
    if not _is_jpeg_or_png(embedded):
        return (
            "The embedded cover was kept: it isn't a JPEG or PNG, so it can't become the folder "
            "cover."
        )
    failed = _write_folder_cover(path, CoverImage.from_bytes(embedded.data))
    if failed or not download_error:
        return failed
    return f"The embedded cover became the folder cover: {download_error}."


def _write_folder_cover(path: Path, image: CoverImage) -> str | None:
    """Returns a warning for the user when the Folder cover couldn't be written."""
    try:
        write_folder_cover(path.parent, image)
    except OSError:
        logger.warning("folder cover for %s not written", path, exc_info=True)
        kept = " The embedded cover was kept." if has_pictures(path) else ""
        return f"Couldn't write the folder cover.{kept}"
    return None


def _clear_embedded(path: Path) -> str | None:
    """File mode's last step: clear every embedded picture. Returns a warning for the user if
    that failed."""
    try:
        clear_pictures(path)
    except UnsupportedTagFormatError:
        pass
    except Exception:
        logger.warning("embedded pictures in %s not cleared", path, exc_info=True)
        return "The embedded cover couldn't be cleared."
    return None
