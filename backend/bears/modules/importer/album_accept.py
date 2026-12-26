"""Acting on an Incoming album (`.scratch/album-review/spec.md`, "Accept album" to "Reject
album"): placing a member by hand, taking one out, Break up, the library check, Accept album
(a background job) and Reject album with its Undo, and the album entries of Recently handled.

State keys it keeps on the album (`IncomingAlbum.state`, the importer's README lists them):
`placements`, `left_out`, `accept`, `rejected`.

**Accept album** first works out a plan in the request (`start_accept`): per member, the tags
Accept writes (`album_review.release_tags`), its library path and the PID verdict for what
sits there (Navidrome PID rule: nothing moves before every verdict is known and, for a file
that would replace a library track, the user said Replace anyway). The plan goes into the
`accept` state and the job (`run_accept_album`) carries it out file by file, so a job that a
stop interrupted runs again from the start and skips the members already accepted; a file
that fails stops it, the rest wait for Try again (a new plan for them, the count carried
over). Navidrome is asked to rescan once per run, and the dropped folder is deleted once the
album is in and the folder holds no audio."""

import logging
import shutil
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from bears.config import settings
from bears.core.db import async_session
from bears.core.jobs import JobQueue, current_job
from bears.core.navidrome_client import NavidromeClient
from bears.core.tags import AUDIO_EXTENSIONS, TrackTags
from bears.modules.importer import album_cover, album_review, requested_files, service
from bears.modules.importer.album_review import AlbumGone, Review
from bears.modules.importer.existing_album import album_tracks, existing_album
from bears.modules.importer.folder_albums import MIN_MEMBERS
from bears.modules.importer.models import IncomingAlbum, PendingImport
from bears.modules.importer.rejected_area import RETENTION
from bears.modules.importer.schemas import (
    AlbumAcceptOut,
    AlbumLibraryCheckOut,
    AlbumLibraryRow,
    HandledAlbumOut,
    IncomingAlbumDetail,
    IncomingAlbumOut,
)
from bears.modules.importer.service import LibraryCollision, LibraryTarget, PidCollisionError
from bears.modules.importer.status import TERMINAL_STATUSES, IncomingStatus

logger = logging.getLogger(__name__)

ACCEPT_JOB = "importer.accept_album"
# Its own lane, so an Accept album doesn't wait behind every file still matching.
ACCEPT_LANE = "importer-accept"
# How an accepted member names what it was accepted as (`PendingImport.chosen_candidate_id` is
# the album Candidate's id).
ACCEPTED_AS = "incoming_album"


class AlbumActionRefused(Exception):
    """The Incoming album can't do that now. The message is for the user."""


class MemberGone(LookupError):
    """No such member in flight in this Incoming album."""


def _now() -> str:
    return datetime.now(UTC).isoformat()


async def _in_flight(
    session: AsyncSession, album_id: str
) -> tuple[IncomingAlbum, list[PendingImport]]:
    """The album and its members in flight, path order. Raises `AlbumGone`."""
    album = await session.get(IncomingAlbum, album_id)
    if album is None:
        raise AlbumGone(album_id)
    rows = list(
        (
            await session.execute(
                select(PendingImport)
                .where(
                    PendingImport.incoming_album_id == album_id,
                    PendingImport.status.notin_(TERMINAL_STATUSES),
                )
                .order_by(PendingImport.source_path)
            )
        ).scalars()
    )
    if not album.shown_with(len(rows)):
        raise AlbumGone(album_id)
    return album, rows


# --- Placing, taking out, breaking up ---------------------------------------------------------


async def place_member(
    session: AsyncSession, album_id: str, member_id: str, track: str | None
) -> IncomingAlbumDetail:
    """Put a member on a Release track by hand ("<disc>-<position>"), or None: Not on this
    Release. Kept until another Release is chosen. Raises `AlbumGone`, `MemberGone`."""
    album, rows = await _in_flight(session, album_id)
    if all(r.id != member_id for r in rows):
        raise MemberGone(member_id)
    placements = dict(album.state.get("placements", {}))
    placements[member_id] = track
    album.set_state(placements=placements)
    await session.commit()
    return await album_review.album_detail(session, album_id)


async def group_by_hand(session: AsyncSession, member_ids: list[str]) -> IncomingAlbumOut:
    """Review as an album: these single Incoming tracks become one Incoming album grouped by
    hand (no folder). Raises `MemberGone` (one isn't in flight) and `AlbumActionRefused`
    (fewer than two, one already in an album, or a requested file)."""
    ids = sorted(set(member_ids))
    if len(ids) < MIN_MEMBERS:
        raise AlbumActionRefused(f"Pick at least {MIN_MEMBERS} files to review as an album.")
    rows = list(
        (
            await session.execute(
                select(PendingImport)
                .where(PendingImport.id.in_(ids), PendingImport.status.notin_(TERMINAL_STATUSES))
                .order_by(PendingImport.source_path)
            )
        ).scalars()
    )
    if len(rows) < len(ids):
        raise MemberGone(next(i for i in ids if all(r.id != i for r in rows)))
    for row in rows:
        if row.incoming_album_id is not None:
            raise AlbumActionRefused(f"{Path(row.source_path).name} is already in an album.")
        if await requested_files.is_requested(session, row):
            raise AlbumActionRefused(
                f"{Path(row.source_path).name} was requested: it already knows where it goes."
            )
    album = IncomingAlbum(id=str(uuid.uuid4()), folder=None)
    session.add(album)
    for row in rows:
        row.incoming_album_id = album.id
    await session.commit()
    return IncomingAlbumOut(id=album.id, folder=None, member_ids=[r.id for r in rows])


def _leave(album: IncomingAlbum, rows: list[PendingImport]) -> None:
    """These members become single Incoming tracks, and stay single: the watcher's folder
    grouping leaves the ids in `left_out` alone."""
    ids = [r.id for r in rows]
    for row in rows:
        row.incoming_album_id = None
    placements = {k: v for k, v in album.state.get("placements", {}).items() if k not in ids}
    left_out = sorted({*album.state.get("left_out", []), *ids})
    album.set_state(placements=placements or None, left_out=left_out)


async def take_out(session: AsyncSession, album_id: str, member_id: str) -> None:
    """Take out of album; an Incoming album left with one member dissolves. Raises
    `AlbumGone`, `MemberGone`."""
    album, rows = await _in_flight(session, album_id)
    row = next((r for r in rows if r.id == member_id), None)
    if row is None:
        raise MemberGone(member_id)
    rest = [r for r in rows if r is not row]
    _leave(album, [row, *rest] if len(rest) < MIN_MEMBERS else [row])
    await session.commit()


async def break_up(session: AsyncSession, album_id: str) -> None:
    """Break up: every member becomes a single Incoming track. Raises `AlbumGone`."""
    album, rows = await _in_flight(session, album_id)
    _leave(album, rows)
    await session.commit()


def left_out_ids(albums: list[IncomingAlbum]) -> set[str]:
    """The Incoming tracks taken out of these albums (or broken up from them)."""
    return {member_id for album in albums for member_id in album.state.get("left_out", [])}


# --- The library check ------------------------------------------------------------------------


async def _number_taken(session: AsyncSession, tags: TrackTags) -> bool:
    """Whether the Existing album these tags join has a track with their disc + number."""
    album = await existing_album(session, tags)
    if album is None or tags.track is None:
        return False
    disc = tags.disc or 1
    return any(t.track == tags.track and (t.disc or 1) == disc for t in album_tracks(album))


async def _planned(
    session: AsyncSession, found: Review
) -> list[tuple[PendingImport, LibraryTarget, LibraryCollision | None, bool]]:
    """Per member on a track, in tracklist order: where Accept album puts it, the Navidrome PID
    verdict for the library file already there (`service.collision_at`, which calls
    `bears.core.pid.check_pid_impact`), and whether its track number is taken in the Existing
    album it joins. Raises UnusableLayoutError."""
    if found.tracklist is None or found.chosen is None:
        return []
    rows = {m.id: m.row for m in found.members}
    candidate = {"id": found.chosen.id, "source": ACCEPTED_AS, "cover_url": found.chosen.cover_url}
    planned = []
    for track, ids in zip(found.tracklist.tracks, found.placed, strict=True):
        for member_id in ids:
            row = rows[member_id]
            source = Path(row.source_path)
            tags = album_review.release_tags(found, track)
            target = LibraryTarget(
                candidate=candidate,
                tags=tags,
                path=await service.library_path_for(session, tags, source),
                clear_fields=album_review.cleared_fields(found),
            )
            planned.append(
                (
                    row,
                    target,
                    service.collision_at(target, source),
                    await _number_taken(session, tags),
                )
            )
    return planned


def _relative_to_library(path: Path) -> str:
    if path.is_relative_to(settings.library_dir):
        return path.relative_to(settings.library_dir).as_posix()
    return str(path)


async def library_check(session: AsyncSession, album_id: str) -> AlbumLibraryCheckOut:
    """Before Accept album: where each member goes and what's there already. Raises
    `AlbumGone`, UnusableLayoutError."""
    found = await album_review.review(session, album_id)
    rows = []
    for row, target, collision, taken in await _planned(session, found):
        rows.append(
            AlbumLibraryRow(
                member_id=row.id,
                file_name=Path(row.source_path).name,
                target_path=_relative_to_library(target.path),
                exists=collision is not None,
                pid_changes=collision.pid_changes if collision else None,
                album_pid_changes=collision.album_pid_changes if collision else None,
                pid_reason=collision.pid_reason if collision else None,
                replace_verdict=collision.verdict() if collision else None,
                track_number_taken=taken,
            )
        )
    return AlbumLibraryCheckOut(rows=rows)


# --- Accept album -----------------------------------------------------------------------------


async def _accepted(session: AsyncSession, member_ids: list[str]) -> list[str]:
    if not member_ids:
        return []
    rows = await session.execute(
        select(PendingImport.id).where(
            PendingImport.id.in_(member_ids), PendingImport.status == IncomingStatus.ACCEPTED
        )
    )
    return [member_id for (member_id,) in rows]


async def start_accept(
    session: AsyncSession, album_id: str, force: bool, queue: JobQueue
) -> IncomingAlbumDetail:
    """Accept album (or Try again after a failure): check, plan, and queue the job. Raises
    `AlbumGone`, `AlbumActionRefused` (something holds it back), `PidCollisionError` (files
    would replace library tracks and `force` wasn't given), UnusableLayoutError."""
    found = await album_review.review(session, album_id)
    album = found.album
    previous = album.state.get("accept")
    if previous is not None and previous.get("status") == "running":
        raise AlbumActionRefused("Accept album is already adding these files.")
    blockers = found.blockers()
    if blockers:
        raise AlbumActionRefused(f"Accept album has to wait: {'; '.join(blockers)}.")
    planned = await _planned(session, found)
    replacing = [target for _, target, collision, _ in planned if collision is not None]
    if replacing and not force:
        files = "1 file" if len(replacing) == 1 else f"{len(replacing)} files"
        raise PidCollisionError(
            f"{files} would replace tracks already in your library. Check them below, then "
            "Replace anyway."
        )

    # Try again after a failure: the files already in count towards the same Accept album.
    earlier = previous.get("member_ids", []) if previous and previous["status"] == "failed" else []
    done = len(await _accepted(session, earlier))
    plan = [
        {
            "member_id": row.id,
            "path": str(target.path),
            "tags": target.tags.as_dict(),
            "clear": list(target.clear),
        }
        for row, target, _, _ in planned
    ]
    member_ids = list(dict.fromkeys([*earlier, *(step["member_id"] for step in plan)]))
    album.set_state(
        accept={
            "status": "running",
            "done": done,
            "total": done + len(plan),
            "error": None,
            "warnings": [],
            "album": found.name,
            "candidate": planned[0][1].candidate,
            "cover": album_cover.accept_cover(
                found, await album_cover.file_mode(session), planned[0][1].path.parent
            ),
            "member_ids": member_ids,
            "plan": plan,
            "at": _now(),
        }
    )
    await session.commit()
    await queue.enqueue(ACCEPT_JOB, {"album_id": album_id})
    return await album_review.album_detail(session, album_id)


async def accept_progress(session: AsyncSession, album_id: str) -> AlbumAcceptOut:
    """Accept album's progress, also once the album has left the list (every file in). Raises
    `AlbumGone` when it has none."""
    album = await session.get(IncomingAlbum, album_id)
    accept = album.state.get("accept") if album is not None else None
    if accept is None:
        raise AlbumGone(album_id)
    return AlbumAcceptOut.model_validate(accept)


def _failure(path: Path) -> str:
    """A file that couldn't go in, for the user."""
    return (
        f"Couldn't add {path.name} to your library. The files before it are in; Try again "
        "carries on from it."
    )


async def run_accept_album(payload: dict[str, Any]) -> None:
    """The Accept album job: carry out the `accept` plan, file by file (`service.accept_into_
    library`), skipping members already handled, so running it again resumes. A failure stops
    it with the error in the state. Then one Navidrome rescan, and the dropped folder goes."""
    async with async_session() as session:
        album = await session.get(IncomingAlbum, payload["album_id"])
        accept = album.state.get("accept") if album is not None else None
        if album is None or accept is None or accept.get("status") != "running":
            return
        job = current_job()
        warnings: list[str] = list(accept.get("warnings", []))
        # The album's one cover, fetched once for every file; its warning shows once.
        cover = accept.get("cover")
        one_cover = None
        if cover is not None:
            image, warning = await album_cover.image_for(session, album.id, cover["plan"])
            one_cover = service.AlbumCover(image, cover["chosen"])
            if warning and warning not in warnings:
                warnings.append(warning)
        error = None
        moved = 0
        for step in accept["plan"]:
            row = await session.get(PendingImport, step["member_id"])
            if row is None or row.status in TERMINAL_STATUSES:
                continue  # in already (the job ran before a stop), or handled meanwhile
            source = Path(row.source_path)
            done = len(await _accepted(session, accept["member_ids"]))
            job.report(done, accept["total"], f"Adding {source.name}")
            target = LibraryTarget(
                candidate=accept["candidate"],
                tags=TrackTags.from_mapping(step["tags"]),
                path=Path(step["path"]),
                clear_fields=tuple(step["clear"]),
            )
            try:
                found = await service.accept_into_library(session, row, target, one_cover)
            except Exception:
                logger.exception("Accept album %s: %s not accepted", payload["album_id"], source)
                await session.rollback()
                await session.refresh(album)
                error = _failure(source)
                break
            moved += 1
            warnings += [w for w in found if w not in warnings]
            album.set_state(
                accept={
                    **accept,
                    "done": len(await _accepted(session, accept["member_ids"])),
                    "warnings": warnings,
                    "at": _now(),
                }
            )
            await session.commit()

        done = len(await _accepted(session, accept["member_ids"]))
        album.set_state(
            accept={
                **accept,
                "status": "failed" if error else "done",
                "done": done,
                "error": error,
                "warnings": warnings,
                "at": _now(),
                "plan": accept["plan"] if error else [],
            }
        )
        if error is None:
            album_cover.forget(album)
        await session.commit()
        folder = album.folder

    if moved:
        try:
            await NavidromeClient().start_scan()
        except Exception as exc:
            logger.warning("Navidrome rescan trigger failed (non-fatal): %s", exc)
    if error is None:
        remove_dropped_folder(folder)


def register_accept_album_job(queue: JobQueue) -> None:
    queue.register(ACCEPT_JOB, run_accept_album, lane=ACCEPT_LANE)


def remove_dropped_folder(folder: str | None) -> None:
    """Delete the folder an Incoming album was dropped as, once it holds no audio (its cover,
    `.cue`, `.log`, `.nfo`, `.m3u` go with it), then any folder above it left empty. Only ever
    inside the import folder, and never the import folder itself."""
    if folder is None:
        return
    root = settings.import_dir.resolve()
    path = Path(folder).resolve()
    if path == root or not path.is_relative_to(root) or not path.is_dir():
        return
    if any(f.suffix.lower() in AUDIO_EXTENSIONS for f in path.rglob("*") if f.is_file()):
        return
    shutil.rmtree(path, ignore_errors=True)
    parent = path.parent
    while parent != root and parent.is_relative_to(root):
        try:
            parent.rmdir()
        except OSError:
            break
        parent = parent.parent


# --- Reject album -----------------------------------------------------------------------------


async def reject_album(session: AsyncSession, album_id: str) -> None:
    """Reject every member. Raises `AlbumGone`, `AlbumActionRefused` (a member still
    matching)."""
    found = await album_review.review(session, album_id)
    if found.matching:
        raise AlbumActionRefused("Wait until every file has finished matching, then Reject album.")
    album = found.album
    ids = [m.id for m in found.members]
    name = found.name
    for member_id in ids:
        await service.reject_pending(session, member_id)
    album.set_state(rejected={"member_ids": ids, "album": name, "at": _now()})
    await session.commit()


async def undo_reject_album(session: AsyncSession, album_id: str) -> None:
    """Undo on a rejected Incoming album: every member back, the album with them. Raises
    `AlbumGone` (nothing to undo), `service.UndoRejectError` (some couldn't come back; the
    rest did)."""
    album = await session.get(IncomingAlbum, album_id)
    rejected = album.state.get("rejected") if album is not None else None
    if album is None or rejected is None:
        raise AlbumGone(album_id)
    failed: list[str] = []
    problem: service.UndoRejectError | None = None
    for member_id in rejected["member_ids"]:
        row = await session.get(PendingImport, member_id)
        if row is None or row.status != IncomingStatus.REJECTED:
            continue
        try:
            await service.undo_reject(session, member_id)
        except service.UndoRejectError as exc:
            failed.append(member_id)
            problem = exc
    album.set_state(rejected={**rejected, "member_ids": failed} if failed else None)
    await session.commit()
    if problem is not None:
        raise problem


# --- Recently handled -------------------------------------------------------------------------


async def handled_albums(session: AsyncSession) -> list[HandledAlbumOut]:
    """The Incoming albums accepted (some of their files at least) or rejected in the last
    7 days, newest first."""
    cutoff = datetime.now(UTC) - RETENTION
    albums = (
        await session.execute(
            select(IncomingAlbum).where(
                or_(
                    IncomingAlbum.state_json.contains('"accept"'),
                    IncomingAlbum.state_json.contains('"rejected"'),
                )
            )
        )
    ).scalars()
    entries = []
    for album in albums:
        for action, key, status in (
            ("accepted", "accept", IncomingStatus.ACCEPTED),
            ("rejected", "rejected", IncomingStatus.REJECTED),
        ):
            state = album.state.get(key)
            if not state:
                continue
            at = datetime.fromisoformat(state["at"])
            ids = list(
                (
                    await session.execute(
                        select(PendingImport.id).where(
                            PendingImport.id.in_(state["member_ids"]),
                            PendingImport.status == status,
                        )
                    )
                ).scalars()
            )
            if not ids or at < cutoff:
                continue
            entries.append(
                HandledAlbumOut(
                    id=album.id,
                    action=action,  # type: ignore[arg-type]
                    album=state.get("album"),
                    tracks=len(ids),
                    total=state.get("total", len(state["member_ids"])),
                    member_ids=ids,
                    handled_at=at,
                )
            )
    entries.sort(key=lambda e: e.handled_at, reverse=True)
    return entries
