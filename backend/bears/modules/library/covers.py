"""Change cover on a Library album: the picked image (a link, e.g. a cover search result, or an
upload) is checked, then written following the Cover art mode as one undoable Library edit.

- Embedded mode: it becomes every track's Embedded cover (front cover; other pictures stay).
- File mode: it becomes the only Folder cover of each folder holding the album's tracks (one
  folder, or several for a Scattered album), and the tracks' embedded pictures are cleared.

Pictures aren't in any Navidrome PID expression, so there is no PID check and no confirmation
(Library ticket 04). The edit engine keeps the previous images for Undo."""

import asyncio
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from bears.core.covers import (
    COVER_TOO_LARGE,
    MAX_COVER_BYTES,
    CoverDownloadError,
    CoverImage,
    UnsupportedImageError,
    download_cover,
    has_pictures,
    holds_pictures,
)
from bears.core.library import LibraryAlbum, LibraryTrack
from bears.core.library_edits import Edit, EmbeddedCover, FileChange, FolderCoverChange, apply
from bears.core.settings_store import get_setting

LABEL = "Change cover"


class CoverPickError(Exception):
    """The picked image can't be used: not a JPEG or PNG, too large, or the link is dead. The
    message is for the user."""


def _sentence(message: str) -> str:
    return message[:1].upper() + message[1:] + "."


async def image_from_link(url: str) -> CoverImage:
    if not url.startswith(("http://", "https://")):
        raise CoverPickError("The cover link must start with http:// or https://.")
    try:
        return await download_cover(url)
    except CoverDownloadError as exc:
        raise CoverPickError(_sentence(str(exc))) from exc


def image_from_upload(data: bytes) -> CoverImage:
    if len(data) > MAX_COVER_BYTES:
        raise CoverPickError(_sentence(COVER_TOO_LARGE))
    try:
        return CoverImage.from_bytes(data)
    except UnsupportedImageError as exc:
        raise CoverPickError("That cover isn't a JPEG or PNG image.") from exc


async def cover_edit(session: AsyncSession, album_id: int, image: CoverImage) -> Edit | None:
    """The edit that makes `image` the album's cover; None when the album is gone."""
    album = await session.get(LibraryAlbum, album_id)
    if album is None:
        return None
    tracks = list(
        (
            await session.execute(
                select(LibraryTrack.id, LibraryTrack.path)
                .where(LibraryTrack.album_key == album.key)
                .order_by(LibraryTrack.path)
            )
        ).all()
    )
    if await get_setting(session, "library.cover_art_mode") == "file":
        folders = sorted({Path(path).parent for _, path in tracks})
        # Only files with pictures need clearing (and WAV/AIFF can't hold any).
        with_pictures = [
            track_id
            for track_id, path in tracks
            if await asyncio.to_thread(has_pictures, Path(path))
        ]
        return Edit(
            LABEL,
            files=tuple(FileChange(i, cover=EmbeddedCover(None)) for i in with_pictures),
            folder_covers=tuple(FolderCoverChange(folder, image) for folder in folders),
        )
    capable = [
        track_id for track_id, path in tracks if await asyncio.to_thread(holds_pictures, Path(path))
    ]
    return Edit(LABEL, files=tuple(FileChange(i, cover=EmbeddedCover(image)) for i in capable))


async def change_album_cover(session: AsyncSession, album_id: int, image: CoverImage) -> int | None:
    """Make `image` the album's cover; returns the edit history entry's id (for Undo), or None
    when the album is gone. Raises the edit engine's EditRefused / EditFailed."""
    edit = await cover_edit(session, album_id, image)
    if edit is None:
        return None
    await session.commit()  # end the read, so the engine's own session can write
    return (await apply(edit)).entry_id
