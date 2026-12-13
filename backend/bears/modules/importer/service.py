import asyncio
import json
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
from bears.core.pid import PidImpact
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
from bears.modules.importer.schemas import (
    AcceptRequest,
    LibraryTargetOut,
    LibraryTargetRequest,
    PendingImportOut,
    TrackCandidate,
)

logger = logging.getLogger(__name__)


class RetryNotAllowedError(Exception):
    """Retry was asked for an Incoming track whose matching didn't error."""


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


async def get_pending(session: AsyncSession, pending_id: str) -> PendingImportOut | None:
    pending = await session.get(PendingImport, pending_id)
    return _to_out(pending, await _layout_template(session)) if pending is not None else None


async def reject_pending(session: AsyncSession, pending_id: str) -> PendingImportOut | None:
    pending = await session.get(PendingImport, pending_id)
    if pending is None:
        return None
    pending.status = "rejected"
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


async def _resolve_library_target(
    session: AsyncSession, pending: PendingImport, body: LibraryTargetRequest
) -> tuple[TrackTags, Path, PidImpact | None]:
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
        settings.library_dir, await _layout_template(session), layout_tags(final_tags.as_dict(), source_path)
    )
    if not target_path.exists():
        # A brand-new import has no Navidrome PID to protect.
        return final_tags, target_path, None
    # A file already sits at the target, i.e. a re-import of a track Navidrome may already
    # have a Persistent ID for (Navidrome PID rule, CLAUDE.md).
    try:
        impact = pid_impact(target_path, final_tags)
    except UnsupportedTagFormatError as exc:
        impact = PidImpact(
            changes=True,
            reason=f"can't read the existing library file's tags to check its Navidrome PID: {exc}",
        )
    return final_tags, target_path, impact


async def check_library_target(
    session: AsyncSession, pending_id: str, body: LibraryTargetRequest
) -> LibraryTargetOut | None:
    """What Accept would do with these tags, without doing it: target path, whether a library
    track already exists there, and the PID verdict for replacing it."""
    pending = await session.get(PendingImport, pending_id)
    if pending is None:
        return None
    _, target_path, impact = await _resolve_library_target(session, pending, body)
    return LibraryTargetOut(
        target_path=str(target_path),
        exists=impact is not None,
        pid_changes=impact.changes if impact is not None else None,
        pid_reason=impact.reason if impact is not None else None,
    )


async def accept_pending(
    session: AsyncSession, pending_id: str, body: AcceptRequest
) -> PendingImportOut | None:
    pending = await session.get(PendingImport, pending_id)
    if pending is None:
        return None

    source_path = Path(pending.source_path)
    final_tags, target_path, impact = await _resolve_library_target(session, pending, body)
    if impact is not None and impact.changes and not body.force:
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
