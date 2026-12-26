"""A Library track's audio, replaced in place: the audio editor's handoff (Library ticket 32).
The editor asks `track_for_editing` what to open, writes its result to a file of its own, and
hands that to `replace_track_audio`, which runs it through the engine as an undoable edit."""

from dataclasses import dataclass
from pathlib import Path

from sqlalchemy import func, select

from bears.core.db import async_session
from bears.core.library.models import LibraryEditFile, LibraryTrack
from bears.core.library_edits import moves
from bears.core.library_edits.engine import Edit, EditResult, FileChange, apply

WAITING = "Waiting for Navidrome to rescan"


@dataclass(frozen=True)
class TrackForEditing:
    path: Path
    name: str  # the track's title, or its file name without extension
    editable: bool  # False: open it read-only, `reason` says why
    reason: str | None = None


async def track_for_editing(track_id: int) -> TrackForEditing | None:
    """The track's file and whether its audio can be replaced now (not while it has a Pending
    move). None for a track that isn't in the Library."""
    async with async_session() as session:
        row = await session.get(LibraryTrack, track_id)
        if row is None:
            return None
        pending = await session.scalar(
            select(func.count()).where(
                LibraryEditFile.track_id == track_id, LibraryEditFile.outcome == moves.PENDING
            )
        )
    path = Path(row.path)
    name = row.title or path.stem
    if pending:
        return TrackForEditing(path, name, False, WAITING)
    return TrackForEditing(path, name, True)


async def replace_track_audio(track_id: int, new_file: Path, label: str = "Trim") -> EditResult:
    """Swap `new_file` in for the track's audio: same path (when it's the same format), the
    track's tags written onto it, the old audio set aside for Undo. No tag changes, so no PID
    check. `new_file` is moved, not copied. Raises EditRefused (e.g. during a Pending move) or
    EditFailed (nothing changed), like any edit."""
    return await apply(Edit(label, (FileChange(track_id, audio=new_file),)))
