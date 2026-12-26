"""The Library edit engine (`engine.py`): the one runner every Library edit goes through. PID
verdicts, all-or-nothing writes, Pending moves (`moves.py`), the set-aside area
(`set_aside.py`) and Undo."""

import asyncio
import logging

from bears.core.library_edits import moves, set_aside
from bears.core.library_edits.audio import TrackForEditing, replace_track_audio, track_for_editing
from bears.core.library_edits.engine import (
    ConfirmationNeeded,
    Edit,
    EditFailed,
    EditPreview,
    EditRefused,
    EditResult,
    EmbeddedCover,
    FileChange,
    FileMove,
    FileOutcome,
    FilePreview,
    FolderCoverChange,
    HistoryEntry,
    HistoryFile,
    MovePreview,
    apply,
    list_history,
    preview,
    preview_undo,
    recent_edits,
    undo,
)
from bears.core.library_edits.moves import resume_pending_moves
from bears.core.library_edits.responses import EditPreviewOut, refused

logger = logging.getLogger(__name__)


async def purge_on_schedule(interval: float = 3600) -> None:
    """Clear set-aside files past their keep time, now and every `interval` seconds."""
    while True:
        try:
            await asyncio.to_thread(set_aside.purge)
        except Exception:
            logger.exception("could not purge the set-aside area")
        await asyncio.sleep(interval)


__all__ = [
    "ConfirmationNeeded",
    "Edit",
    "EditFailed",
    "EditPreview",
    "EditPreviewOut",
    "EditRefused",
    "EditResult",
    "EmbeddedCover",
    "FileChange",
    "FileMove",
    "FileOutcome",
    "FilePreview",
    "FolderCoverChange",
    "HistoryEntry",
    "HistoryFile",
    "MovePreview",
    "TrackForEditing",
    "apply",
    "list_history",
    "moves",
    "preview",
    "preview_undo",
    "recent_edits",
    "purge_on_schedule",
    "refused",
    "replace_track_audio",
    "resume_pending_moves",
    "set_aside",
    "track_for_editing",
    "undo",
]
