"""Preview on the Playlist page: an In Library track plays its Library file (read from the core
Library tables, never through the library module, which may be off); any other track plays
Deezer's 30-second clip, looked up when the user presses play. Deezer signs its preview URLs and
they expire, so one is never stored."""

import logging
import re
from pathlib import Path

from sqlalchemy.ext.asyncio import AsyncSession

from bears.core import http
from bears.core.library.audio import track_file
from bears.core.library.grouping import normalised
from bears.core.library.same_song import title_key
from bears.core.metadata_apis import deezer
from bears.modules.discovery.in_library import library_index
from bears.modules.discovery.models import DiscoveryPlaylistTrack

logger = logging.getLogger(__name__)

# A Deezer result whose length differs by more than this is another recording (a live take,
# an extended mix), whatever its title says.
DURATION_TOLERANCE_S = 10

# How a credit joins its artists, as ListenBrainz writes it: "A feat. B", "A & B", "A, B",
# "A x B", "A vs. B". Not "and"/"with", which are as often part of one name.
_CREDIT_JOINS = re.compile(r"\s+(?:feat\.?|ft\.?|featuring|vs\.?|x|&|\+|•)\s+|\s*[,;]\s+", re.I)


class TrackNotFound(Exception):
    """No Playlist track has that id (its Playlist was deleted)."""


class PreviewFailed(Exception):
    """Deezer couldn't be asked; unlike "no preview found", trying again may work."""


async def _track(session: AsyncSession, track_id: int) -> DiscoveryPlaylistTrack:
    track = await session.get(DiscoveryPlaylistTrack, track_id)
    if track is None:
        raise TrackNotFound(track_id)
    return track


async def library_audio(session: AsyncSession, track_id: int) -> Path | None:
    """The Library file an In Library Playlist track is. None when it isn't in the Library, its
    file is gone, or the file lies outside the music folder (the path comes only from the row).
    Raises `TrackNotFound`."""
    track = await _track(session, track_id)
    library_id = (await library_index(session)).match(
        track.recording_mbid, track.artist, track.title, track.duration
    )
    return None if library_id is None else await track_file(session, library_id)


def _credited(credit: str) -> set[str]:
    """The artists a ListenBrainz credit names, normalised: the whole credit and each artist it
    joins ("A feat. B" → "a feat. b", "a", "b"). Deezer names only one of them."""
    parts = _CREDIT_JOINS.split(credit)
    return {normalised(credit)} | {normalised(p) for p in parts if p.strip()}


def _titles(result: dict) -> set[str]:
    """A Deezer result's titles as `title_key` has them (featured-artist credits set aside): its
    full title, and its short title too when the version it drops is a remaster (the same
    recording); a live take or a remix isn't."""
    titles = {title_key(result.get("title"))}
    if "remaster" in (result.get("title_version") or "").casefold():
        titles.add(title_key(result.get("title_short")))
    return titles


def best_preview(results: list[dict], artist: str, title: str, duration: int | None) -> str | None:
    """The `preview` URL of the Deezer result that is this track: by one of the credited artists
    (`_credited`), with the same title once featured-artist credits are set aside on both sides
    ("Yeah!" is "Yeah! (feat. Lil Jon & Ludacris)": `title_key`, `_titles`), and within
    `DURATION_TOLERANCE_S` of `duration` when both have one. Among several, the closest in
    length. None: nothing fits."""
    artists = _credited(artist)
    wanted = title_key(title)
    fits: list[tuple[int, str]] = []
    for result in results:
        preview = result.get("preview")
        if not preview:
            continue
        result_artist = normalised((result.get("artist") or {}).get("name"))
        if result_artist not in artists or wanted not in _titles(result):
            continue
        result_duration = result.get("duration")
        gap = 0
        if duration and result_duration:
            gap = abs(int(result_duration) - duration)
            if gap > DURATION_TOLERANCE_S:
                continue
        fits.append((gap, preview))
    return min(fits, key=lambda fit: fit[0])[1] if fits else None


async def deezer_preview(session: AsyncSession, track_id: int) -> str | None:
    """Deezer's 30-second clip of a Playlist track (`best_preview`), None when Deezer has none
    that fits. Raises `TrackNotFound`, or `PreviewFailed` when Deezer can't be asked."""
    track = await _track(session, track_id)
    try:
        with http.user_waiting():
            body = await deezer.search_track(f"{track.artist} {track.title}")
    except Exception as exc:
        logger.warning("Deezer preview search failed: %s", http.describe_error(exc))
        raise PreviewFailed from exc
    return best_preview(body.get("data") or [], track.artist, track.title, track.duration)
