"""Proposed Releases: what "Link all albums" found for each unlinked album, kept until the user
confirms it (which links it by hand) or the album changes.

A proposal is "confident" (one Release, maybe standing for several identical editions),
"ambiguous" (several fitting Releases that differ; its search results kept for hand linking) or
"none" (tried, nothing fits). Every kind remembers that the album was tried, so the next run
skips it unless retried.

Each proposal carries the fingerprint of the album's tracks when it was made. Whenever albums
are rebuilt (`scan._refresh_albums`: a scan, a Bears edit, an Accept) the proposals of those
albums whose tracks no longer have that fingerprint, or which no longer exist, are dropped;
linking an album drops its proposal too (`releases.set_hand_link`)."""

import hashlib
import json
from collections.abc import Iterable, Sequence
from dataclasses import asdict, dataclass, fields
from datetime import UTC, datetime

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from bears.core.library.matching import ReleaseTrack
from bears.core.library.models import (
    LibraryAlbum,
    LibraryProposedRelease,
    LibraryReleaseLink,
    LibraryTrack,
)
from bears.core.library.releases import Tracklist
from bears.core.tags import TrackTags

KINDS = ("confident", "ambiguous", "none")
# Genre plays no part in matching a Release.
_TAG_FIELDS = [f.name for f in fields(TrackTags) if f.name != "genre"]


@dataclass(frozen=True)
class ProposedRelease:
    album_key: str
    kind: str  # one of KINDS
    tried_at: datetime
    source: str | None  # a confident proposal's Release; None otherwise
    release_id: str | None
    tracklist: Tracklist | None
    editions: int | None  # how many identical editions the Release stands for
    missing_count: int | None  # the Missing tracks linking it would add
    results: list[dict]  # an ambiguous album's search results (as given); [] otherwise


def fingerprint(tracks: Sequence[LibraryTrack]) -> str:
    """The album's tracks as far as a proposal depends on them: which tracks, their tags and
    lengths. Moving a file elsewhere doesn't change it."""
    rows = sorted([t.id, *(getattr(t, name) for name in _TAG_FIELDS), t.length] for t in tracks)
    return hashlib.sha256(json.dumps(rows, default=str).encode()).hexdigest()


async def _album_tracks(session: AsyncSession, key: str) -> list[LibraryTrack]:
    return list(await session.scalars(select(LibraryTrack).where(LibraryTrack.album_key == key)))


def _as_proposal(row: LibraryProposedRelease) -> ProposedRelease:
    tracklist = None
    if row.tracklist is not None:
        data = json.loads(row.tracklist)
        tracklist = Tracklist(
            title=data["title"],
            date=data["date"],
            status=data["status"],
            type=data["type"],
            tracks=[ReleaseTrack.from_dict(t) for t in data["tracks"]],
        )
    return ProposedRelease(
        album_key=row.album_key,
        kind=row.kind,
        tried_at=row.tried_at,
        source=row.source,
        release_id=row.release_id,
        tracklist=tracklist,
        editions=row.editions,
        missing_count=row.missing_count,
        results=json.loads(row.results) if row.results else [],
    )


async def save_proposal(
    session: AsyncSession,
    key: str,
    proposed_from: str,
    kind: str,
    *,
    source: str | None = None,
    release_id: str | None = None,
    tracklist: Tracklist | None = None,
    editions: int | None = None,
    missing_count: int | None = None,
    results: list[dict] | None = None,
) -> bool:
    """Store what was found for the album (replacing what an earlier run found), given the
    fingerprint of the tracks it was found for. Nothing is stored, and False returned, when the
    album has since gone, changed or been linked. Commits."""
    if kind not in KINDS:
        raise ValueError(f"unknown proposal kind: {kind}")
    album = await session.scalar(select(LibraryAlbum.id).where(LibraryAlbum.key == key))
    linked = await session.scalar(
        select(LibraryReleaseLink.id).where(LibraryReleaseLink.album_key == key)
    )
    if album is None or linked is not None:
        return False
    if fingerprint(await _album_tracks(session, key)) != proposed_from:
        return False
    await session.execute(
        delete(LibraryProposedRelease).where(LibraryProposedRelease.album_key == key)
    )
    session.add(
        LibraryProposedRelease(
            album_key=key,
            kind=kind,
            fingerprint=proposed_from,
            tried_at=datetime.now(UTC),
            source=source,
            release_id=release_id,
            tracklist=json.dumps(asdict(tracklist)) if tracklist is not None else None,
            editions=editions,
            missing_count=missing_count,
            results=json.dumps(results) if results else None,
        )
    )
    await session.commit()
    return True


async def proposal(session: AsyncSession, key: str) -> ProposedRelease | None:
    row = await session.scalar(
        select(LibraryProposedRelease).where(LibraryProposedRelease.album_key == key)
    )
    return _as_proposal(row) if row else None


async def proposals(session: AsyncSession, keys: Iterable[str]) -> dict[str, ProposedRelease]:
    keys = list(keys)
    found: dict[str, ProposedRelease] = {}
    for start in range(0, len(keys), 500):
        rows = await session.scalars(
            select(LibraryProposedRelease).where(
                LibraryProposedRelease.album_key.in_(keys[start : start + 500])
            )
        )
        found.update({row.album_key: _as_proposal(row) for row in rows})
    return found


async def drop_stale_proposals(session: AsyncSession, keys: Iterable[str]) -> None:
    """After these albums were rebuilt: drop the proposals of those that are gone or whose
    tracks changed since. Doesn't commit."""
    keys = list(set(keys))
    for start in range(0, len(keys), 500):
        rows = list(
            await session.scalars(
                select(LibraryProposedRelease).where(
                    LibraryProposedRelease.album_key.in_(keys[start : start + 500])
                )
            )
        )
        for row in rows:
            tracks = await _album_tracks(session, row.album_key)
            if not tracks or fingerprint(tracks) != row.fingerprint:
                await session.delete(row)
    await session.flush()
