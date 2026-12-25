"""Incoming albums as the Importer page sees them: which in-flight Incoming tracks make each
one. The watcher groups them by folder (`watcher.ImportWatcher._group_by_folder`)."""

from collections import defaultdict
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from bears.config import settings
from bears.modules.importer.models import IncomingAlbum, PendingImport
from bears.modules.importer.schemas import IncomingAlbumOut
from bears.modules.importer.status import TERMINAL_STATUSES


async def list_albums(session: AsyncSession) -> list[IncomingAlbumOut]:
    """Every Incoming album shown on the page (`IncomingAlbum.shown_with`: at least two members
    still in flight), members in path order; one left with fewer is shown as single Incoming
    tracks."""
    members = (
        await session.execute(
            select(PendingImport)
            .where(
                PendingImport.incoming_album_id.is_not(None),
                PendingImport.status.notin_(TERMINAL_STATUSES),
            )
            .order_by(PendingImport.source_path)
        )
    ).scalars()
    member_ids: dict[str, list[str]] = defaultdict(list)
    for member in members:
        member_ids[member.incoming_album_id].append(member.id)
    if not member_ids:
        return []
    albums = (
        await session.execute(
            select(IncomingAlbum)
            .where(IncomingAlbum.id.in_(member_ids))
            .order_by(IncomingAlbum.folder)
        )
    ).scalars()
    return [
        IncomingAlbumOut(
            id=album.id, folder=_relative(album.folder), member_ids=member_ids[album.id]
        )
        for album in albums
        if album.shown_with(len(member_ids[album.id]))
    ]


def _relative(folder: str | None) -> str | None:
    """The folder as the page shows it: relative to the import folder."""
    if folder is None:
        return None
    path = Path(folder)
    if path.is_relative_to(settings.import_dir):
        return path.relative_to(settings.import_dir).as_posix()
    return path.as_posix()
