"""A Library track's file, for a preview player (the Library's, Discovery's): read from the core
Library tables, so it works whether or not the library module is enabled."""

from pathlib import Path

from sqlalchemy.ext.asyncio import AsyncSession

from bears.config import settings
from bears.core.library.models import LibraryTrack


async def track_file(session: AsyncSession, track_id: int) -> Path | None:
    """The Library track's file. None when the track is unknown, its file is gone, or the file
    lies outside the music folder (the path comes only from the row, so it is never trusted)."""
    track = await session.get(LibraryTrack, track_id)
    if track is None:
        return None
    path = Path(track.path).resolve()
    if not path.is_relative_to(settings.library_dir.resolve()) or not path.is_file():
        return None
    return path
