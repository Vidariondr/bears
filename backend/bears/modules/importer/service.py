import asyncio
import json
from datetime import UTC, datetime
import logging
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from bears.config import settings
from bears.core.files import atomic_move
from bears.core.jobs import JobQueue
from bears.core.library_layout import render_library_path
from bears.core.navidrome_client import NavidromeClient
from bears.core.settings_store import get_setting
from bears.core.tags import TrackTags, UnsupportedTagFormatError, pid_impact, write_tags
from bears.modules.importer.existing_album import annotate_existing_album, layout_tags
from bears.modules.importer.matcher import (
    dedupe_merge,
    read_existing_tags,
    search_deezer_candidates,
    search_itunes_candidates,
    search_musicbrainz_candidates,
)
from bears.modules.importer.models import PendingImport
from bears.modules.importer.rejected_area import RETENTION, mark_rejected_now, rejected_location
from bears.modules.importer.schemas import AcceptRequest, PendingImportOut, TrackCandidate

logger = logging.getLogger(__name__)


class RetryNotAllowedError(Exception):
    """Retry was asked for an Incoming track whose matching didn't error."""


# Statuses listed in Recently handled.
HANDLED_STATUSES = ("accepted", "rejected")


class PidCollisionError(Exception):
    def __init__(self, reason: str) -> None:
        self.reason = reason
        super().__init__(reason)


async def _layout_template(session: AsyncSession) -> str:
    return await get_setting(session, "library.layout_template")


def _to_out(pending: PendingImport, layout_template: str) -> PendingImportOut:
    candidates = [TrackCandidate(**c) for c in json.loads(pending.candidates_json)]
    annotate_existing_album(candidates, settings.library_dir, layout_template, Path(pending.source_path))
    # Only rows still awaiting review are rendered with existing_tags by the frontend; skip the
    # blocking file read for accepted/rejected/missing/error rows, whose source_path may not
    # even exist on disk any more.
    existing_tags = (
        read_existing_tags(Path(pending.source_path)).as_dict() if pending.status == "needs_review" else {}
    )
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
    tells the entries apart; rows with no recorded handled_at never show up here."""
    cutoff = datetime.now(UTC) - RETENTION
    query = (
        select(PendingImport)
        .where(
            PendingImport.status.in_(HANDLED_STATUSES),
            PendingImport.handled_at.is_not(None),
            PendingImport.handled_at >= cutoff,
        )
        .order_by(PendingImport.handled_at.desc())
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
    source = Path(pending.source_path)
    if source.is_file():
        destination = rejected_location(settings.import_dir, pending.id, source)
        atomic_move(source, destination)
        mark_rejected_now(destination)
        pending.rejected_path = str(destination)
    pending.status = "rejected"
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
    if pending.status != "rejected":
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
    pending.status = "error" if pending.error else "needs_review"
    pending.rejected_path = None
    pending.handled_at = None
    await session.commit()
    return _to_out(pending, await _layout_template(session))


async def retry_pending(session: AsyncSession, pending_id: str, job_queue: JobQueue) -> PendingImportOut | None:
    """Re-run matching for an errored Incoming track: clears the error, puts it back to
    still-matching, and re-enqueues the match job. Refused for any other state."""
    pending = await session.get(PendingImport, pending_id)
    if pending is None:
        return None
    if pending.status != "error":
        raise RetryNotAllowedError(f"only errored Incoming tracks can be retried (status is '{pending.status}')")
    pending.status = "scanning"
    pending.error = None
    await session.commit()
    await job_queue.enqueue(
        "importer.match", {"pending_import_id": pending.id, "source_path": pending.source_path}
    )
    return _to_out(pending, await _layout_template(session))


async def search_candidates(session: AsyncSession, pending_id: str, query: str) -> PendingImportOut | None:
    pending = await session.get(PendingImport, pending_id)
    if pending is None:
        return None

    existing = [TrackCandidate(**c) for c in json.loads(pending.candidates_json)]
    itunes_results, deezer_results, mb_results = await asyncio.gather(
        search_itunes_candidates(query),
        search_deezer_candidates(query),
        search_musicbrainz_candidates(query),
    )
    new_candidates = itunes_results + deezer_results + mb_results

    merged = dedupe_merge(existing, new_candidates)
    pending.candidates_json = json.dumps([c.model_dump() for c in merged])
    await session.commit()
    return _to_out(pending, await _layout_template(session))


async def accept_pending(
    session: AsyncSession, pending_id: str, body: AcceptRequest
) -> PendingImportOut | None:
    pending = await session.get(PendingImport, pending_id)
    if pending is None:
        return None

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

    layout_template = await _layout_template(session)
    target_path = render_library_path(
        settings.library_dir, layout_template, layout_tags(final_tags.as_dict(), source_path)
    )

    if target_path.exists() and not body.force:
        # A file already sits at the rendered target path, i.e. this looks like a re-import of
        # a track Navidrome may already have a Persistent ID for. A brand-new import has
        # nothing to protect, so this is the only branch where the PID check is meaningful.
        try:
            impact = pid_impact(target_path, final_tags)
        except UnsupportedTagFormatError as exc:
            raise PidCollisionError(
                f"can't read the existing library file's tags to check its Navidrome PID: {exc}"
            ) from exc
        if impact.changes:
            raise PidCollisionError(impact.reason)

    write_tags(source_path, final_tags)
    atomic_move(source_path, target_path)

    pending.status = "accepted"
    pending.chosen_index = body.candidate_index
    await session.commit()

    try:
        await NavidromeClient().start_scan()
    except Exception as exc:  # noqa: BLE001 - Navidrome being unreachable must not fail the accept
        logger.warning("Navidrome rescan trigger failed (non-fatal): %s", exc)

    return _to_out(pending, await _layout_template(session))
