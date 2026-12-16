import asyncio
import json
import logging
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from bears.config import settings
from bears.core.files import atomic_move
from bears.core.jobs import JobQueue
from bears.core.library_layout import render_library_path
from bears.core.navidrome_client import NavidromeClient
from bears.core.settings_store import get_setting
from bears.core.tags import TrackTags, UnsupportedTagFormatError, pid_impact, write_tags
from bears.modules.importer.candidate_sources import get_candidate_sources
from bears.modules.importer.existing_album import annotate_existing_album, layout_tags
from bears.modules.importer.matcher import dedupe_merge, read_existing_tags
from bears.modules.importer.models import PendingImport
from bears.modules.importer.rejected_area import RETENTION, mark_rejected_now, rejected_location
from bears.modules.importer.schemas import (
    AcceptRequest,
    LibraryTargetOut,
    LibraryTargetRequest,
    PendingImportOut,
    TrackCandidate,
)
from bears.modules.importer.status import HANDLED_STATUSES, REJECTABLE_STATUSES, IncomingStatus

logger = logging.getLogger(__name__)

MANUAL_SEARCH_LIMIT = 10  # per Candidate source


class RetryNotAllowedError(Exception):
    """Retry was asked for an Incoming track whose matching didn't error."""


class RejectNotAllowedError(Exception):
    """Reject was asked for an Incoming track that isn't awaiting review or errored."""


class PidCollisionError(Exception):
    """Accept would replace a file already in the library and wasn't forced. `reason` names the
    target path and the Navidrome PID verdict (changes / doesn't change / unknown)."""

    def __init__(self, reason: str) -> None:
        self.reason = reason
        super().__init__(reason)


async def _layout_template(session: AsyncSession) -> str:
    return await get_setting(session, "library.layout_template")


def _to_out(pending: PendingImport, layout_template: str) -> PendingImportOut:
    candidates = [TrackCandidate(**c) for c in json.loads(pending.candidates_json)]
    # Existing album details and existing_tags only matter while a row awaits review; skip the
    # blocking library-folder and file reads for every other row, whose source_path may not even
    # exist on disk any more.
    existing_tags: dict[str, Any] = {}
    if pending.status == IncomingStatus.NEEDS_REVIEW:
        annotate_existing_album(
            candidates, settings.library_dir, layout_template, Path(pending.source_path)
        )
        existing_tags = read_existing_tags(Path(pending.source_path)).as_dict()
    return PendingImportOut(
        id=pending.id,
        source_path=pending.source_path,
        status=pending.status,
        candidates=candidates,
        chosen_index=pending.chosen_index,
        error=pending.error,
        matching_step=pending.matching_step,
        existing_tags=existing_tags,
        rejected_path=pending.rejected_path,
        final_tags=json.loads(pending.final_tags_json) if pending.final_tags_json else None,
        library_path=pending.library_path,
        handled_at=pending.handled_at,
        created_at=pending.created_at,
        updated_at=pending.updated_at,
    )


async def list_pending(session: AsyncSession, status: str | None = None) -> list[PendingImportOut]:
    query = select(PendingImport).order_by(PendingImport.created_at)
    if status is not None:
        query = query.where(PendingImport.status == status)
    result = await session.execute(query)
    layout_template = await _layout_template(session)
    return [_to_out(row, layout_template) for row in result.scalars()]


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
    layout_template = await _layout_template(session)
    return [_to_out(row, layout_template) for row in result.scalars()]


async def get_pending(session: AsyncSession, pending_id: str) -> PendingImportOut | None:
    pending = await session.get(PendingImport, pending_id)
    return _to_out(pending, await _layout_template(session)) if pending is not None else None


async def reject_pending(session: AsyncSession, pending_id: str) -> PendingImportOut | None:
    pending = await session.get(PendingImport, pending_id)
    if pending is None:
        return None
    if pending.status not in REJECTABLE_STATUSES:
        raise RejectNotAllowedError(
            f"only Incoming tracks awaiting review or errored can be rejected (status is '{pending.status}')"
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
    return _to_out(pending, await _layout_template(session))


class UndoRejectError(Exception):
    pass


async def undo_reject(session: AsyncSession, pending_id: str) -> PendingImportOut | None:
    """Moves a rejected Incoming track's file back to where it was in the import folder and puts
    it back up for review with its existing Candidates (or back in error, if it had errored)."""
    pending = await session.get(PendingImport, pending_id)
    if pending is None:
        return None
    if pending.status != IncomingStatus.REJECTED:
        raise UndoRejectError("only a rejected Incoming track can be restored")
    if pending.rejected_path is None or not Path(pending.rejected_path).is_file():
        raise UndoRejectError("the rejected file is gone (deleted or purged after 7 days)")
    rejected = Path(pending.rejected_path)
    destination = Path(pending.source_path)
    if destination.exists():
        raise UndoRejectError(f"another file now sits at {destination}")

    atomic_move(rejected, destination)
    try:
        rejected.parent.rmdir()  # the per-track folder in the rejected area, now empty
    except OSError:
        pass
    pending.status = IncomingStatus.ERROR if pending.error else IncomingStatus.NEEDS_REVIEW
    pending.rejected_path = None
    pending.handled_at = None
    await session.commit()
    return _to_out(pending, await _layout_template(session))


async def retry_pending(
    session: AsyncSession, pending_id: str, job_queue: JobQueue
) -> PendingImportOut | None:
    """Re-run matching for an errored Incoming track: clears the error, puts it back to
    still-matching, and re-enqueues the match job. Refused for any other state."""
    pending = await session.get(PendingImport, pending_id)
    if pending is None:
        return None
    if pending.status != IncomingStatus.ERROR:
        raise RetryNotAllowedError(
            f"only errored Incoming tracks can be retried (status is '{pending.status}')"
        )
    pending.status = IncomingStatus.SCANNING
    pending.error = None
    pending.matching_step = None
    await session.commit()
    await job_queue.enqueue(
        "importer.match", {"pending_import_id": pending.id, "source_path": pending.source_path}
    )
    return _to_out(pending, await _layout_template(session))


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
    return _to_out(pending, await _layout_template(session))


@dataclass(frozen=True)
class LibraryCollision:
    """A library file already sits where Accept would put the Incoming track. `pid_changes` is
    the Navidrome PID verdict for replacing it: True / False, or None when unknown (the existing
    file's tags can't be read)."""

    target_path: Path
    pid_changes: bool | None
    pid_reason: str

    def message(self) -> str:
        """User-facing text for the 409; the technical `pid_reason` stays out of it."""
        verdict = {
            True: (
                "Replacing it makes Navidrome treat it as a new track, so its favorites, ratings and "
                "playlist entries will be lost."
            ),
            False: "Replacing it is safe: favorites, ratings and playlists carry over.",
            None: (
                "Bears couldn't read the existing file, so it can't tell whether favorites, ratings and "
                "playlists will carry over."
            ),
        }[self.pid_changes]
        return f"This track is already in your library at {self.target_path}. {verdict}"


async def _resolve_library_target(
    session: AsyncSession, pending: PendingImport, body: LibraryTargetRequest
) -> tuple[TrackTags, Path, LibraryCollision | None]:
    """The final tags, rendered library path, and (if a file already sits there) the Navidrome
    PID verdict for replacing it. Shared by the pre-Accept check and Accept itself so the
    warning the user sees and the conflict Accept raises can never disagree."""
    candidates = json.loads(pending.candidates_json)
    base: dict[str, Any] = {}
    if body.candidate_index is not None:
        if not (0 <= body.candidate_index < len(candidates)):
            raise ValueError(f"candidate_index {body.candidate_index} out of range")
        base = candidates[body.candidate_index]
    elif candidates:
        base = candidates[0]

    final_tags = TrackTags.from_mapping({**base, **(body.tags_override or {})})
    source_path = Path(pending.source_path)
    target_path = render_library_path(
        settings.library_dir,
        await _layout_template(session),
        layout_tags(final_tags.as_dict(), source_path),
    )
    if not target_path.exists():
        # A brand-new import has no Navidrome PID to protect.
        return final_tags, target_path, None
    # A file already sits at the target, i.e. a re-import of a track Navidrome may already
    # have a Persistent ID for (Navidrome PID rule, CLAUDE.md).
    try:
        impact = pid_impact(target_path, final_tags)
        collision = LibraryCollision(target_path, impact.changes, impact.reason)
    except UnsupportedTagFormatError as exc:
        collision = LibraryCollision(
            target_path,
            None,
            f"unknown: can't read the existing library file's tags to check its Navidrome PID ({exc})",
        )
    return final_tags, target_path, collision


async def check_library_target(
    session: AsyncSession, pending_id: str, body: LibraryTargetRequest
) -> LibraryTargetOut | None:
    """What Accept would do with these tags, without doing it: target path, whether a library
    track already exists there, and the PID verdict for replacing it."""
    pending = await session.get(PendingImport, pending_id)
    if pending is None:
        return None
    _, target_path, collision = await _resolve_library_target(session, pending, body)
    return LibraryTargetOut(
        target_path=str(target_path),
        exists=collision is not None,
        pid_changes=collision.pid_changes if collision is not None else None,
        pid_reason=collision.pid_reason if collision is not None else None,
    )


async def accept_pending(
    session: AsyncSession, pending_id: str, body: AcceptRequest
) -> PendingImportOut | None:
    pending = await session.get(PendingImport, pending_id)
    if pending is None:
        return None

    source_path = Path(pending.source_path)
    final_tags, target_path, collision = await _resolve_library_target(session, pending, body)
    # Replacing a library track always needs explicit confirmation, whatever the PID verdict:
    # the inline warning can be missed (spec story 40).
    if collision is not None and not body.force:
        raise PidCollisionError(collision.message())

    write_tags(source_path, final_tags)
    atomic_move(source_path, target_path)

    pending.status = IncomingStatus.ACCEPTED
    pending.chosen_index = body.candidate_index
    pending.final_tags_json = json.dumps(final_tags.as_dict())
    pending.library_path = str(target_path)
    pending.handled_at = datetime.now(UTC)
    await session.commit()

    try:
        await NavidromeClient().start_scan()
    except Exception as exc:
        logger.warning("Navidrome rescan trigger failed (non-fatal): %s", exc)

    return _to_out(pending, await _layout_template(session))
