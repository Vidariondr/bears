"""Preview on the Playlist page: an In Library track plays its Library file (read from the core
Library tables, never through the library module, which may be off); any other track plays
Deezer's 30-second clip, looked up when the user presses play. Deezer signs its preview URLs and
they expire, so one is never stored."""

import logging
from pathlib import Path

from sqlalchemy.ext.asyncio import AsyncSession

from bears.config import settings
from bears.core import http
from bears.core.library import LibraryTrack
from bears.core.metadata_apis import deezer
from bears.modules.discovery.in_library import library_index, name_key
from bears.modules.discovery.models import DiscoveryPlaylistTrack

logger = logging.getLogger(__name__)

# A Deezer result whose length differs by more than this is another recording (a live take,
# an extended mix), whatever its title says.
DURATION_TOLERANCE_S = 10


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
        track.recording_mbid, track.artist, track.title
    )
    if library_id is None:
        return None
    library_track = await session.get(LibraryTrack, library_id)
    if library_track is None:
        return None
    path = Path(library_track.path).resolve()
    if not path.is_relative_to(settings.library_dir.resolve()) or not path.is_file():
        return None
    return path


def best_preview(results: list[dict], artist: str, title: str, duration: int | None) -> str | None:
    """The `preview` URL of the Deezer result that is this track: the same artist and title
    once normalised (`name_key`; Deezer's `title_short` counts, it drops "(Remastered)"-style
    versions), and within `DURATION_TOLERANCE_S` of `duration` when both have one. Among
    several, the closest in length. None: nothing fits."""
    wanted = name_key(artist, title)
    fits: list[tuple[int, str]] = []
    for result in results:
        preview = result.get("preview")
        if not preview:
            continue
        result_artist = (result.get("artist") or {}).get("name")
        titles = {result.get("title"), result.get("title_short")}
        if not any(name_key(result_artist, t) == wanted for t in titles if t):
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
