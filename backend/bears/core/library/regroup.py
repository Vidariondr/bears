"""Regrouping the Library once, after a migration changed how albums are grouped (#24: the release
comment joined the album key). The migration sets `LibraryScanState.regroup_pending`; the next
start, before the app serves requests and whether or not the library module is enabled, calls
`regroup_if_pending`.

Every track's album key is worked out again from its stored tags with the scan's own
`album_key_of`; no file is read and no tag written (so there is no PID check: Bears only catches
up with what Navidrome already shows). The albums are then rebuilt and their links settled the
way a scan does when tracks change album:

- an album some of whose tracks split off keeps its key and, with it, its Release link, cached
  tracklist, Download requests and proposed Release (its Missing tracks worked out again); the
  edition that split off starts unlinked, as a freshly scanned album would;
- an album whose every track moved to one new key takes everything along, as a rename does
  (`settle_links` moves its link and requests); its proposed Release follows too, since its
  tracks and tags haven't changed."""

import logging
from collections import defaultdict
from collections.abc import Mapping

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from bears.core.db import async_session
from bears.core.library.grouping import album_key_of
from bears.core.library.models import (
    LibraryAlbum,
    LibraryProposedRelease,
    LibraryScanState,
    LibraryTrack,
)
from bears.core.library.proposals import _album_tracks, fingerprint
from bears.core.library.releases import _renamed_to, settle_links
from bears.core.library.scan import _refresh_albums, _tags_of_row

logger = logging.getLogger(__name__)


async def regroup_if_pending() -> int | None:
    """Regroup the Library when a migration asked for it, then clear the mark. Returns how many
    albums split; None when nothing was pending."""
    async with async_session() as session:
        state = await session.get(LibraryScanState, 1)
        if state is None or not state.regroup_pending:
            return None
        split = await _regroup(session)
        state.regroup_pending = False
        await session.commit()
    logger.info("Regrouped the Library by release comment: %d albums split", split)
    return split


async def _regroup(session: AsyncSession) -> int:
    went: dict[str, set[str]] = defaultdict(set)  # old key -> the keys its tracks have now
    left: dict[str, set[int]] = defaultdict(set)  # old key -> the tracks that left it
    for row in await session.scalars(select(LibraryTrack)):
        key = album_key_of(_tags_of_row(row))
        went[row.album_key].add(key)
        if key != row.album_key:
            left[row.album_key].add(row.id)
            row.album_key = key
    await session.flush()
    await _carry_proposals(session, left)
    # Every album, not only the regrouped ones: each gains the comment it shows.
    keys = set(await session.scalars(select(LibraryAlbum.key)))
    await _refresh_albums(session, keys | {k for new in went.values() for k in new})
    await settle_links(session, left)
    return sum(1 for new in went.values() if len(new) > 1)


async def _carry_proposals(session: AsyncSession, left: Mapping[str, set[int]]) -> None:
    """Keep the proposed Release of each regrouped album: on the album that stays, now for the
    tracks it kept; on the new key of an album that moved whole. Before the albums are rebuilt,
    which drops a proposal whose tracks changed."""
    for old, track_ids in left.items():
        row = await session.scalar(
            select(LibraryProposedRelease).where(LibraryProposedRelease.album_key == old)
        )
        if row is None:
            continue
        kept = await _album_tracks(session, old)
        if kept:
            row.fingerprint = fingerprint(kept)
            if row.missing_count is not None and row.tracklist is not None:
                row.missing_count += len(track_ids)
            continue
        target = await _renamed_to(session, track_ids)
        if target is None:
            continue
        await session.execute(
            delete(LibraryProposedRelease).where(LibraryProposedRelease.album_key == target)
        )
        await session.flush()
        row.album_key = target
    await session.flush()
