import asyncio
import json
import logging
from pathlib import Path
from typing import Any

import mutagen
from mutagen.easyid3 import EasyID3
from mutagen.easymp4 import EasyMP4Tags
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from bears.config import settings
from bears.core.files import atomic_move
from bears.core.library_layout import render_library_path
from bears.core.navidrome_client import NavidromeClient
from bears.core.pid import check_pid_impact, parse_pid_expression
from bears.core.settings_store import get_setting
from bears.modules.importer.existing_album import annotate_existing_album, layout_tags
from bears.modules.importer.matcher import (
    dedupe_merge,
    read_existing_tags,
    search_deezer_candidates,
    search_itunes_candidates,
    search_musicbrainz_candidates,
)
from bears.modules.importer.models import PendingImport
from bears.modules.importer.schemas import AcceptRequest, PendingImportOut, TrackCandidate

logger = logging.getLogger(__name__)

# Vorbis comments (FLAC/OGG/Opus) accept arbitrary string keys natively, so
# "musicbrainz_trackid"/"musicbrainz_albumid" already round-trip there with no extra setup. ID3
# (MP3) and MP4 restrict the easy interface to a known key set, so register the same freeform
# mappings Picard uses — TXXX:"MusicBrainz Track/Album Id" for ID3, and the matching
# "----:com.apple.iTunes:..." freeform atom for MP4 — so other taggers/players recognize them.
# Registration is idempotent, safe to call at import time.
EasyID3.RegisterTXXXKey("musicbrainz_trackid", "MusicBrainz Track Id")
EasyID3.RegisterTXXXKey("musicbrainz_albumid", "MusicBrainz Album Id")
EasyMP4Tags.RegisterFreeformKey("musicbrainz_trackid", "MusicBrainz Track Id")
EasyMP4Tags.RegisterFreeformKey("musicbrainz_albumid", "MusicBrainz Album Id")

# EasyID3/EasyMP4/... "easy" tag keys we know how to write. WAVE/AIFF aren't included here:
# mutagen never gives them an easy wrapper (see mutagen._file.File), so `easy=True` is a no-op
# for those two containers — a pre-existing limitation, not specific to these fields.
_WRITABLE_EASY_KEYS = {
    "title": "title",
    "artist": "artist",
    "album": "album",
    "album_artist": "albumartist",
    "track": "tracknumber",
    "disc": "discnumber",
    "year": "date",
    "musicbrainz_trackid": "musicbrainz_trackid",
    "musicbrainz_albumid": "musicbrainz_albumid",
}


class PidCollisionError(Exception):
    def __init__(self, reason: str) -> None:
        self.reason = reason
        super().__init__(reason)


def write_tags(path: Path, tags: dict[str, Any]) -> None:
    audio = mutagen.File(path, easy=True)
    if audio is None:
        raise ValueError(f"unsupported or unreadable audio file: {path}")
    for field, easy_key in _WRITABLE_EASY_KEYS.items():
        value = tags.get(field)
        if value is not None:
            audio[easy_key] = str(value)
    audio.save()


async def _layout_template(session: AsyncSession) -> str:
    return await get_setting(session, "library.layout_template")


def _to_out(pending: PendingImport, layout_template: str) -> PendingImportOut:
    candidates = [TrackCandidate(**c) for c in json.loads(pending.candidates_json)]
    annotate_existing_album(candidates, settings.library_dir, layout_template, Path(pending.source_path))
    # Only rows still awaiting review are rendered with existing_tags by the frontend; skip the
    # blocking file read for accepted/rejected/missing/error rows, whose source_path may not
    # even exist on disk any more.
    existing_tags = read_existing_tags(Path(pending.source_path)) if pending.status == "needs_review" else {}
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

    final_tags: dict[str, Any] = {**base, **(body.tags_override or {})}

    source_path = Path(pending.source_path)

    layout_template = await _layout_template(session)
    target_path = render_library_path(settings.library_dir, layout_template, layout_tags(final_tags, source_path))

    if target_path.exists():
        # A file already sits at the rendered target path, i.e. this looks like a re-import of
        # a track Navidrome may already have a Persistent ID for. A brand-new import has
        # nothing to protect, so this is the only branch where the PID check is meaningful.
        current_tags = read_existing_tags(target_path)
        proposed = {
            "title": final_tags.get("title"),
            "artist": final_tags.get("artist"),
            "album": final_tags.get("album"),
            "tracknumber": str(final_tags["track"]) if final_tags.get("track") is not None else None,
            "discnumber": str(final_tags["disc"]) if final_tags.get("disc") is not None else None,
        }
        edited_fields = {
            field
            for field, value in proposed.items()
            if value is not None and current_tags.get(field) != value
        }
        expr = parse_pid_expression(settings.pid_track_expr)
        impact = check_pid_impact(expr, current_tags, edited_fields)
        if impact.changes and not body.force:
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
