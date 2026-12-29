"""The Library edit engine: every Library edit (retag, move to album, cover, swapped-in audio,
Gather, Rename artist, Undo) goes through `preview` and `apply` here, so no edit writes files
itself.

`preview` computes each file's Navidrome PID verdict and where it goes, without writing.
`apply` refuses an edit the preview blocked, wants the preview's `confirm` back whenever the
verdict isn't "unchanged", then writes every file or none (a failed write puts the files already
written back), leaves moves that follow a retag pending until Navidrome has rescanned
(`moves.py`), and records one edit-history entry. `undo` builds a new edit from an entry's
"before" and runs it through the same two steps."""

import asyncio
import hashlib
import json
import logging
import os
from collections.abc import Callable
from dataclasses import asdict, dataclass, field, fields, replace
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from bears.config import settings
from bears.core.covers import (
    CoverImage,
    UnsupportedImageError,
    clear_pictures,
    folder_cover_files,
    pictures_snapshot,
    restore_pictures,
    write_front_cover,
)
from bears.core.db import async_session
from bears.core.files import atomic_move
from bears.core.library import album_key_of, files_in_use, mark_in_use, register_files
from bears.core.library.models import (
    LibraryEdit,
    LibraryEditFile,
    LibraryScanState,
    LibraryTrack,
)
from bears.core.library_edits import moves, set_aside
from bears.core.library_layout import UnusableLayoutError, layout_tags, render_library_path
from bears.core.navidrome_client import NavidromeClient, navidrome_configured
from bears.core.settings_store import library_layout
from bears.core.tags import (
    TrackTags,
    UnsupportedTagFormatError,
    has_tag_interface,
    read_tags,
    retag_pid_impact,
    write_tags,
)

logger = logging.getLogger(__name__)

Verdict = Literal["unchanged", "changes", "unknown"]

# The fields an edit can write: every TrackTags field but the read-only ISRC.
_WRITABLE = frozenset(f.name for f in fields(TrackTags)) - {"isrc"}


# --- What an edit is ------------------------------------------------------------------------


@dataclass(frozen=True)
class EmbeddedCover:
    """A new Embedded cover for the file (its front cover; other pictures stay), or None to clear
    its embedded pictures. `pictures` (Undo only): put back exactly these pictures instead (a
    `covers.pictures_snapshot`)."""

    image: CoverImage | None
    pictures: bytes | None = None


@dataclass(frozen=True)
class FolderCoverChange:
    """Make `image` the folder's Folder cover (None: no Folder cover). The previous ones are set
    aside for Undo. `restore` (Undo only) puts set-aside files back instead: (file, name)."""

    folder: Path
    image: CoverImage | None
    restore: tuple[tuple[Path, str], ...] = ()


@dataclass(frozen=True)
class FileChange:
    """One Library track's part of an edit. `tags` sets fields (None: untouched), `clear`
    removes fields; with `exact`, `tags` is the file's whole new tag set. `path` moves the file;
    `relayout` puts it where the layout template says its new tags belong. `audio` swaps that
    file in for the track's audio (the old file is set aside), keeping the track's tags."""

    track_id: int
    tags: TrackTags = TrackTags()
    clear: frozenset[str] = frozenset()
    exact: bool = False
    path: Path | None = None
    relayout: bool = False
    audio: Path | None = None
    cover: EmbeddedCover | None = None

    @property
    def retags(self) -> bool:
        return self.exact or bool(self.clear) or self.tags != TrackTags()


@dataclass(frozen=True)
class FileMove:
    """A file that isn't a Library track (a sidecar like `Title.lrc`, a Folder cover) moving
    with the edit. Never overwrites: a `dst` that exists is a clash."""

    src: Path
    dst: Path


@dataclass(frozen=True)
class Edit:
    label: str  # "Edit track", "Edit album", "Gather", ...: the edit history's label
    files: tuple[FileChange, ...] = ()
    folder_covers: tuple[FolderCoverChange, ...] = ()
    undo_of: int | None = None
    moves: tuple[FileMove, ...] = ()
    # Delete the folders the edit's moves leave completely empty (and parents that become empty,
    # up to the music folder). Undo moves the files back, which recreates them.
    prune_folders: bool = False
    # Each track that moves takes its sidecars (`Title.lrc`) along. When the last audio of a
    # folder leaves it, its Folder cover goes along to the tracks' one new folder when that has
    # no Folder cover; when it has one (or the tracks go to several), and with `prune_folders`,
    # the covers and empty sub-folders that would be all that's left are set aside with the edit
    # instead, so no Leftover folder stays behind. Undo puts both back. With a Pending move they
    # wait for it. Never a clash: one whose target is taken stays behind. A file among `moves`
    # isn't carried again.
    carry_companions: bool = False


# --- What preview and apply say -------------------------------------------------------------


@dataclass(frozen=True)
class FilePreview:
    track_id: int
    path: Path
    new_path: Path  # == path when the file stays put
    move_waits: bool  # the move is a Pending move: it waits for Navidrome to rescan
    tags_change: bool
    verdict: Verdict
    pid_reason: str  # technical, for a tooltip or the log
    clash: bool


@dataclass(frozen=True)
class MovePreview:
    src: Path
    dst: Path
    clash: bool


@dataclass(frozen=True)
class EditPreview:
    label: str
    files: list[FilePreview]
    verdict: Verdict
    messages: list[str]  # plain words: what the edit does to Navidrome's favorites and stars
    blocked: list[str]  # plain words: why `apply` would refuse it
    confirm: str | None  # hand back to `apply` when the verdict isn't "unchanged"
    moves: list[MovePreview] = field(default_factory=list)  # the edit's `FileMove`s


@dataclass(frozen=True)
class FileOutcome:
    track_id: int
    path: Path
    outcome: str  # "done" | "pending_move"


@dataclass(frozen=True)
class EditResult:
    entry_id: int
    files: list[FileOutcome]
    removed_folders: list[Path] = field(default_factory=list)  # left empty, so deleted


class EditRefused(Exception):
    """`apply` or `undo` won't run the edit. The message is for the user."""


class ConfirmationNeeded(EditRefused):
    """The edit changes (or may change) a Navidrome id and the caller didn't pass the preview's
    `confirm`. The message is for the user; `preview` has the details."""

    def __init__(self, preview: EditPreview) -> None:
        super().__init__(" ".join(preview.messages))
        self.preview = preview


class EditFailed(Exception):
    """A write failed; every file the edit had written was put back. The message is for the
    user."""


@dataclass(frozen=True)
class HistoryFile:
    track_id: int
    before_path: Path
    after_path: Path
    move_to: Path | None
    outcome: str  # "done" | "pending_move" | "not_moved"
    note: str | None


@dataclass(frozen=True)
class HistoryEntry:
    id: int
    label: str
    created_at: datetime
    undone: bool
    undo_of: int | None
    waiting_for_navidrome: bool
    files: list[HistoryFile]
    # Recent edits only: the Undo of this edit, folded into it (`recent_edits`).
    undo: "HistoryEntry | None" = None


# --- Messages ---------------------------------------------------------------------------------

FIRST_SCAN = "Bears is still reading your library for the first time. Edits open up once it's done."
PENDING_MOVE = (
    "Waiting for Navidrome to rescan before an earlier edit moves these files. Try again once "
    "they've moved."
)
LAYOUT_UNUSABLE = "The folder layout setting can't place these tracks. Check it in Settings."
TRACK_GONE = "A track in this edit is no longer in your library. Reload and try again."


def _clash_message(count: int) -> str:
    if count == 1:
        return "Another file is already where this track would go."
    return f"Other files are already where {count} of these tracks would go."


def _quoted(name: str | None) -> str:
    return f"“{name or 'Unknown Album'}”"


# --- Planning (shared by preview and apply) ---------------------------------------------------


@dataclass
class _FilePlan:
    change: FileChange
    row: LibraryTrack
    path: Path
    current: TrackTags | None  # None: the file's tags can't be read
    result: TrackTags
    here: Path  # where the file is once written (another extension when audio is swapped in)
    new_path: Path
    preview: FilePreview
    album_changes: bool = False
    companions: list[tuple[Path, Path, str]] = field(default_factory=list)  # (src, dst, kind)


@dataclass
class _Plan:
    edit: Edit
    files: list[_FilePlan]
    preview: EditPreview


def _tags_json(tags: TrackTags) -> str:
    return json.dumps({k: list(v) if isinstance(v, tuple) else v for k, v in asdict(tags).items()})


def _result_tags(change: FileChange, current: TrackTags | None) -> TrackTags:
    base = TrackTags() if change.exact else (current or TrackTags())
    result = base.merged_with(change.tags)
    result = replace(result, **{name: None for name in change.clear & _WRITABLE})
    return replace(result, isrc=current.isrc if current else None)


def _read(path: Path) -> TrackTags | None:
    """The file's tags; empty for WAV/AIFF, which Bears reads as untagged (like the scan)."""
    try:
        return read_tags(path)
    except UnsupportedTagFormatError:
        return None if has_tag_interface(path) else TrackTags()
    except OSError:
        return None


def _same_file(a: Path, b: Path) -> bool:
    try:
        return os.path.samefile(a, b)
    except OSError:
        return False


async def _plan(session: AsyncSession, edit: Edit) -> _Plan:
    blocked: list[str] = []
    state = await session.get(LibraryScanState, 1)
    if state is None or not state.first_scan_done:
        blocked.append(FIRST_SCAN)

    layout = await library_layout(session)
    plans: list[_FilePlan] = []
    layout_failed = False
    for change in edit.files:
        row = await session.get(LibraryTrack, change.track_id)
        if row is None:
            raise EditRefused(TRACK_GONE)
        path = Path(row.path)
        current = await asyncio.to_thread(_read, path)
        result = _result_tags(change, current)
        here = path.with_suffix(change.audio.suffix) if change.audio else path
        new_path = here
        if change.relayout:
            try:
                new_path = render_library_path(
                    settings.library_dir, layout, layout_tags(result.as_dict(), here)
                )
            except UnusableLayoutError:
                logger.warning("layout template can't place track %s", row.id, exc_info=True)
                layout_failed = True
        elif change.path is not None:
            new_path = change.path

        tags_change = change.retags and current != result
        album_changes = False
        if not tags_change:
            verdict: Verdict = "unchanged"
            reason = "no tag changes"
        elif current is None:
            verdict, reason = "unknown", "the file's tags can't be read"
        else:
            impact = retag_pid_impact(current, result)
            album_changes = impact.album.changes
            verdict = "changes" if impact.track.changes or album_changes else "unchanged"
            reason = f"track: {impact.track.reason}; album: {impact.album.reason}"
        moves_file = new_path != path and not _same_file(new_path, path)
        preview = FilePreview(
            track_id=row.id,
            path=path,
            new_path=new_path,
            move_waits=moves_file and tags_change and navidrome_configured(),
            tags_change=tags_change,
            verdict=verdict,
            pid_reason=reason,
            clash=moves_file and new_path.exists() and not _same_file(new_path, here),
        )
        plans.append(
            _FilePlan(change, row, path, current, result, here, new_path, preview, album_changes)
        )

    if edit.carry_companions:
        await asyncio.to_thread(_plan_companions, plans, edit)

    # Two files of the edit headed for the same place clash too.
    targets: dict[Path, int] = {}
    for dst in [plan.new_path for plan in plans] + [m.dst for m in edit.moves]:
        targets[dst] = targets.get(dst, 0) + 1
    for plan in plans:
        if targets[plan.new_path] > 1:
            plan.preview = replace(plan.preview, clash=True)
    move_previews = [
        MovePreview(m.src, m.dst, m.dst.exists() or targets[m.dst] > 1) for m in edit.moves
    ]

    if layout_failed:
        blocked.append(LAYOUT_UNUSABLE)
    clashes = sum(p.preview.clash for p in plans) + sum(m.clash for m in move_previews)
    if clashes:
        blocked.append(_clash_message(clashes))
    track_ids = [plan.row.id for plan in plans]
    if track_ids and await session.scalar(
        select(func.count()).where(
            LibraryEditFile.track_id.in_(track_ids), LibraryEditFile.outcome == moves.PENDING
        )
    ):
        blocked.append(PENDING_MOVE)

    verdicts = {plan.preview.verdict for plan in plans}
    verdict: Verdict = (
        "unknown" if "unknown" in verdicts else "changes" if "changes" in verdicts else "unchanged"
    )
    messages = await _messages(session, plans)
    files = [plan.preview for plan in plans]
    confirm = None
    if verdict != "unchanged":
        confirm = hashlib.sha256(
            json.dumps(
                [
                    verdict,
                    messages,
                    [
                        [f.track_id, str(f.path), str(f.new_path), _tags_json(p.result)]
                        for f, p in zip(files, plans, strict=True)
                    ],
                ]
            ).encode()
        ).hexdigest()[:16]
    return _Plan(
        edit,
        plans,
        EditPreview(edit.label, files, verdict, messages, blocked, confirm, move_previews),
    )


def _plan_companions(plans: list[_FilePlan], edit: Edit) -> None:
    """Each moving file's companions (`Edit.carry_companions`); a folder's Folder cover goes
    with the last of its tracks, or is set aside with it."""
    explicit = {m.src for m in edit.moves}
    moving = [p for p in plans if p.new_path != p.here]
    for plan in moving:
        plan.companions = [
            (side, plan.new_path.with_name(plan.new_path.stem + side.suffix), moves.SIDECAR)
            for side in moves.sidecars(plan.path)
            if side not in explicit
        ]
    # Folders that will have a Folder cover once the edit is done.
    covered = {m.dst.parent for m in edit.moves if m.src in folder_cover_files(m.src.parent)}
    aside: Path | None = None
    by_folder: dict[Path, list[_FilePlan]] = {}
    for plan in moving:
        by_folder.setdefault(plan.path.parent, []).append(plan)
    for folder, group in by_folder.items():
        targets = {p.new_path.parent for p in group}
        leaving = {p.path for p in group}
        if folder in targets or any(f not in leaving for f in moves.audio_files(folder)):
            continue
        last = group[-1]
        gone = leaving | explicit | {c[0] for p in group for c in p.companions}
        covers = [c for c in folder_cover_files(folder) if c not in explicit]
        target = next(iter(targets)) if len(targets) == 1 else None
        if (
            covers
            and target is not None
            and target not in covered
            and not folder_cover_files(target)
        ):
            last.companions += [(c, target / c.name, moves.COVER) for c in covers]
            covered.add(target)
            gone |= set(covers)
        if not edit.prune_folders:
            continue
        rest = moves.left_after(folder, gone)
        if not rest:
            continue
        aside = aside or set_aside.planned_folder()
        root = settings.library_dir.resolve()
        last.companions += [
            (p, aside / (p.relative_to(root) if p.is_relative_to(root) else p.name), moves.ASIDE)
            for p in rest
        ]


async def _messages(session: AsyncSession, plans: list[_FilePlan]) -> list[str]:
    """What the edit does to Navidrome's ids, in plain words (Library ticket 04, point 4)."""
    messages: list[str] = []

    # Album PID changes, by the album the tracks leave.
    leaving: dict[str, list[_FilePlan]] = {}
    for plan in plans:
        if plan.album_changes:
            leaving.setdefault(plan.row.album_key, []).append(plan)
    for old_key, group in leaving.items():
        total = await session.scalar(select(func.count()).where(LibraryTrack.album_key == old_key))
        old_name = group[0].row.album
        new_keys = {album_key_of(p.result) for p in group}
        if len(group) >= (total or 0):
            new_name = group[0].result.album
            messages.append(
                f"The album's star and rating move to the new album {_quoted(new_name)}."
                if new_name != old_name
                else "The album's star and rating move with it to its new identity in Navidrome."
            )
            continue
        existing = None
        if len(new_keys) == 1:
            existing = await session.scalar(
                select(LibraryTrack.album).where(
                    LibraryTrack.album_key == next(iter(new_keys)),
                    LibraryTrack.album_key != old_key,
                )
            )
        who = "This track leaves" if len(group) == 1 else f"{len(group)} tracks leave"
        if existing is not None:
            messages.append(f"{who} {_quoted(old_name)} and joins {_quoted(existing)}.")
        elif len(group) == 1:
            messages.append(f"{who} {_quoted(old_name)} and becomes its own album.")
        else:
            messages.append(f"{who} {_quoted(old_name)} and become an album of their own.")

    track_only = [p for p in plans if p.preview.verdict == "changes" and not p.album_changes]
    if track_only:
        n = len(track_only)
        messages.append(
            "Navidrome will see this track as changed; its favorites, ratings and playlist "
            "entries stay with it."
            if n == 1
            else f"Navidrome will see {n} tracks as changed; their favorites, ratings and "
            "playlist entries stay with them."
        )
    unknown = [p for p in plans if p.preview.verdict == "unknown"]
    if unknown:
        what = f"“{unknown[0].path.name}”" if len(unknown) == 1 else f"{len(unknown)} files"
        messages.append(
            f"Bears couldn't read the tags of {what}, so it can't tell whether favorites, "
            "ratings and playlists carry over."
        )
    return messages


# --- Preview and apply ------------------------------------------------------------------------

_lock = asyncio.Lock()


async def preview(edit: Edit) -> EditPreview:
    async with async_session() as session:
        return (await _plan(session, edit)).preview


@dataclass
class _Written:
    """One file as `apply` found it and what it did to it, enough to put it back."""

    plan: _FilePlan
    size: int
    mtime_ns: int
    after_size: int | None = None
    after_mtime_ns: int | None = None
    set_aside_audio: Path | None = None
    set_aside_cover: Path | None = None
    after: TrackTags | None = None
    undo: list[Callable[[], None]] = field(default_factory=list)


def _write_file(written: _Written, folder: Callable[[], Path]) -> None:
    plan, change = written.plan, written.plan.change
    if change.audio is not None:
        aside = set_aside.move_aside(folder(), plan.path)
        written.set_aside_audio = aside
        written.undo.append(lambda: atomic_move(aside, plan.path))
        atomic_move(change.audio, plan.here)
        written.undo.append(lambda: atomic_move(plan.here, change.audio))
    # Swapped-in audio gets the track's tags, unless it already carries them (a Trim copies the
    # whole tag block; Undo brings back the set-aside file): rewriting would reorder its fields,
    # so Undo wouldn't give back the same bytes. A WAV/AIFF reads as untagged, so its tag chunk
    # is always left as it is.
    if plan.preview.tags_change or (change.audio is not None and _read(plan.here) != plan.result):
        write_tags(plan.here, plan.result, exact=True)
        if plan.current is not None and change.audio is None:
            written.undo.append(lambda: write_tags(plan.here, plan.current, exact=True))
    if change.cover is not None:
        # Every picture, back covers and booklets too, so Undo puts back exactly what was there.
        before = pictures_snapshot(plan.here)
        written.set_aside_cover = set_aside.keep_bytes(
            folder(), f"{plan.row.id}-pictures.json", before
        )
        if change.cover.pictures is not None:
            restore_pictures(plan.here, change.cover.pictures)
        elif change.cover.image is not None:
            write_front_cover(plan.here, change.cover.image)
        else:
            clear_pictures(plan.here)
        written.undo.append(lambda: restore_pictures(plan.here, before))
    written.after = _read(plan.here) or plan.result


def _write_folder_cover(
    change: FolderCoverChange, folder: Callable[[], Path], undo: list[Callable[[], None]]
) -> dict:
    """Change one folder's Folder cover. Each step done adds its reverse to `undo`, so a failure
    here or in a later folder can put every folder back."""
    before: list[tuple[Path, str]] = []
    after: str | None = None
    if change.image is not None and not change.restore:
        written, before = set_aside.replace_folder_cover(change.folder, change.image, folder)
        undo.append(lambda: set_aside.put_back_folder_covers(change.folder, written, before))
        return {
            "folder": str(change.folder),
            "before": [[str(p), name] for p, name in before],
            "after": written.name,
        }
    for old in folder_cover_files(change.folder):
        aside = set_aside.move_aside(folder(), old)
        before.append((aside, old.name))
        undo.append(lambda aside=aside, old=old: atomic_move(aside, old))
    if change.restore:
        for src, name in change.restore:
            atomic_move(src, change.folder / name)
            undo.append(lambda src=src, dest=change.folder / name: atomic_move(dest, src))
        after = change.restore[0][1]
    return {
        "folder": str(change.folder),
        "before": [[str(p), name] for p, name in before],
        "after": after,
    }


def _put_back_folder_covers(undo: list[Callable[[], None]]) -> None:
    for step in reversed(undo):
        try:
            step()
        except Exception:
            logger.exception("couldn't put a Folder cover back after a failed edit")


def _move_new(src: Path, dst: Path) -> None:
    """Move without ever overwriting: the preview checked, but the disk may have changed."""
    if dst.exists():
        raise FileExistsError(f"{dst} appeared since the preview")
    moves.relocate(src, dst)


def _put_back(written: list[_Written], undo_moves: list[Callable[[], None]]) -> None:
    for step in reversed(undo_moves):
        try:
            step()
        except Exception:
            logger.exception("couldn't put a moved file back after a failed edit")
    for w in reversed(written):
        for step in reversed(w.undo):
            try:
                step()
            except Exception:
                logger.exception("couldn't put %s back after a failed edit", w.plan.path)


async def apply(edit: Edit, confirm: str | None = None) -> EditResult:
    """Run the edit (module docstring). Raises EditRefused (blocked, or `confirm` missing:
    ConfirmationNeeded) or EditFailed (nothing changed)."""
    async with _lock:
        async with async_session() as session:
            plan = await _plan(session, edit)
        if plan.preview.blocked:
            raise EditRefused(plan.preview.blocked[0])
        if plan.preview.verdict != "unchanged" and confirm != plan.preview.confirm:
            raise ConfirmationNeeded(plan.preview)
        return await _apply(plan)


async def _apply(plan: _Plan) -> EditResult:
    folder_holder: list[Path] = []

    def folder() -> Path:
        if not folder_holder:
            folder_holder.append(set_aside.new_folder())
        return folder_holder[0]

    edit = plan.edit
    touched = [p for f in plan.files for p in (f.path, f.here, f.new_path)]
    touched += [p for m in edit.moves for p in (m.src, m.dst)]
    written: list[_Written] = []
    moved: list[_Written] = []  # moved now, not a Pending move
    undo_moves: list[Callable[[], None]] = []
    carried: list[tuple[Path, Path, str]] = []  # companions moved now
    covers_undo: list[Callable[[], None]] = []
    failing = "a file"
    with files_in_use(touched):
        try:
            for file_plan in plan.files:
                failing = f"“{file_plan.path.name}”"
                stat = file_plan.path.stat()
                w = _Written(file_plan, stat.st_size, stat.st_mtime_ns)
                written.append(w)
                await asyncio.to_thread(_write_file, w, folder)
            covers = []
            for change in edit.folder_covers:
                failing = f"the cover in “{change.folder.name}”"
                covers.append(
                    await asyncio.to_thread(_write_folder_cover, change, folder, covers_undo)
                )
            # Moves that needn't wait for Navidrome happen now, all or none like the writes.
            for w in written:
                here, new_path = w.plan.here, w.plan.new_path
                if new_path == here or w.plan.preview.move_waits:
                    continue
                failing = f"“{here.name}”"
                await asyncio.to_thread(_move_new, here, new_path)
                w.undo.append(lambda here=here, new_path=new_path: atomic_move(new_path, here))
                moved.append(w)
                for src, dst, kind in await asyncio.to_thread(moves.carry, w.plan.companions):
                    undo_moves.append(lambda src=src, dst=dst: moves.relocate(dst, src))
                    carried.append((src, dst, kind))
            for move in edit.moves:
                failing = f"“{move.src.name}”"
                await asyncio.to_thread(_move_new, move.src, move.dst)
                undo_moves.append(lambda m=move: moves.relocate(m.dst, m.src))
        except Exception as exc:
            logger.exception("Library edit %r failed; putting the files back", edit.label)
            await asyncio.to_thread(_put_back, written, undo_moves)
            await asyncio.to_thread(_put_back_folder_covers, covers_undo)
            if edit.prune_folders:  # the folders the moves had made
                made = {w.plan.new_path.parent for w in moved} | {m.dst.parent for m in edit.moves}
                await asyncio.to_thread(moves.prune, made)
            await register_files([(w.plan.path, w.plan.here) for w in written])
            if written and navidrome_configured():
                # The files were written and put back: one scan, so Navidrome reads them again.
                try:
                    await NavidromeClient().start_scan()
                except Exception:
                    logger.warning("Navidrome rescan after a failed edit failed", exc_info=True)
            raise EditFailed(f"Couldn't change {failing}, so no file was changed.") from exc

        # Together, so a hand Release link follows an album renamed as a whole.
        await register_files(
            [(w.plan.new_path if w in moved else w.plan.here, w.plan.path) for w in written]
        )
        removed: list[Path] = []
        if edit.prune_folders:
            left = {w.plan.path.parent for w in moved} | {m.src.parent for m in edit.moves}
            left |= {src.parent for src, _, _ in carried}
            removed = await asyncio.to_thread(moves.prune, left)
        pending = [w for w in written if w.plan.new_path != w.plan.here and w not in moved]
        for w in written:
            try:
                stat = (w.plan.new_path if w in moved else w.plan.here).stat()
                w.after_size, w.after_mtime_ns = stat.st_size, stat.st_mtime_ns
            except OSError:
                pass  # Undo then compares tags only
        # Pending moves stay off the scan's hands after this edit lets go of its files.
        mark_in_use(p for w in pending for p in (w.plan.here, w.plan.new_path))

    recorded = [(src, dst) for src, dst, kind in carried if kind in moves.RECORDED]
    entry_id = await _record(plan, written, pending, covers, recorded)
    if pending:
        moves.kick()
    elif navidrome_configured():
        try:
            await NavidromeClient().start_scan()
        except Exception:
            logger.warning("Navidrome rescan after a Library edit failed", exc_info=True)
    return EditResult(
        entry_id,
        [
            FileOutcome(
                w.plan.row.id,
                w.plan.here if w in pending else w.plan.new_path,
                moves.PENDING if w in pending else moves.DONE,
            )
            for w in written
        ],
        removed,
    )


async def _record(
    plan: _Plan,
    written: list[_Written],
    pending: list[_Written],
    covers: list[dict],
    carried: list[tuple[Path, Path]],
) -> int:
    """One edit-history entry. `carried`: the Folder covers and set-aside files that went with
    the tracks, recorded with the edit's own moves so Undo moves them back too."""
    async with async_session() as session:
        entry = LibraryEdit(
            label=plan.edit.label,
            created_at=datetime.now(UTC),
            undone=False,
            undo_of=plan.edit.undo_of,
            folder_covers=json.dumps(covers),
            file_moves=json.dumps(
                [[str(m.src), str(m.dst)] for m in plan.edit.moves]
                + [[str(src), str(dst)] for src, dst in carried]
            ),
            prune_folders=plan.edit.prune_folders,
            carry_companions=plan.edit.carry_companions,
        )
        session.add(entry)
        await session.flush()
        for w in written:
            waits = w in pending
            session.add(
                LibraryEditFile(
                    edit_id=entry.id,
                    track_id=w.plan.row.id,
                    before_tags=_tags_json(w.plan.current or TrackTags()),
                    after_tags=_tags_json(w.after or w.plan.result),
                    before_path=str(w.plan.path),
                    after_path=str(w.plan.here if waits else w.plan.new_path),
                    move_to=str(w.plan.new_path) if waits else None,
                    before_size=w.size,
                    before_mtime_ns=w.mtime_ns,
                    after_size=w.after_size,
                    after_mtime_ns=w.after_mtime_ns,
                    companions=(
                        json.dumps([[str(a), str(b), kind] for a, b, kind in w.plan.companions])
                        if waits and w.plan.companions
                        else None
                    ),
                    set_aside_audio=str(w.set_aside_audio) if w.set_aside_audio else None,
                    cover_changed=w.plan.change.cover is not None,
                    set_aside_cover=str(w.set_aside_cover) if w.set_aside_cover else None,
                    outcome=moves.PENDING if waits else moves.DONE,
                )
            )
        if plan.edit.undo_of is not None:
            undone = await session.get(LibraryEdit, plan.edit.undo_of)
            if undone is not None:
                undone.undone = True
        await session.commit()
        return entry.id


# --- Undo -------------------------------------------------------------------------------------

ALREADY_UNDONE = "This edit has already been undone."
CHANGED_OUTSIDE = "“{name}” changed outside Bears since this edit, so it can't be undone."
AUDIO_PURGED = (
    "The audio this edit replaced has been cleared out (Bears keeps it for "
    f"{set_aside.KEEP_DAYS} days), so it can't be undone."
)
ENTRY_GONE = "This edit is no longer in the history."
UNDO_IS_FINAL = "An Undo can't itself be undone."


def _cover_from(path: str | None) -> EmbeddedCover:
    """The embedded pictures an edit set aside: every picture (`<id>-pictures.json`), or from
    entries recorded before that, the front cover alone (None: it had none)."""
    if path is None:
        return EmbeddedCover(None)
    try:
        data = Path(path).read_bytes()
        if path.endswith(".json"):
            return EmbeddedCover(None, pictures=data)
        return EmbeddedCover(CoverImage.from_bytes(data))
    except (OSError, UnsupportedImageError) as exc:
        raise EditRefused(AUDIO_PURGED.replace("audio", "cover")) from exc


async def _undo_edit(entry_id: int) -> Edit:
    async with async_session() as session:
        entry = await session.get(LibraryEdit, entry_id)
        if entry is None:
            raise EditRefused(ENTRY_GONE)
        if entry.undone:
            raise EditRefused(ALREADY_UNDONE)
        if entry.undo_of is not None:
            raise EditRefused(UNDO_IS_FINAL)
        rows = list(
            (
                await session.execute(
                    select(LibraryEditFile)
                    .where(LibraryEditFile.edit_id == entry_id)
                    .order_by(LibraryEditFile.id)
                )
            ).scalars()
        )
        # Bears' own last write of each file (a later edit, or this one).
        latest = {}
        for row in rows:
            latest[row.track_id] = await session.scalar(
                select(LibraryEditFile)
                .where(LibraryEditFile.track_id == row.track_id)
                .order_by(LibraryEditFile.id.desc())
                .limit(1)
            )
    changes = []
    for row in rows:
        if row.outcome == moves.PENDING:
            raise EditRefused(PENDING_MOVE)
        where = Path(row.after_path)
        now = await asyncio.to_thread(_read, where)
        if not moves.matches_record(now, row.after_tags):
            raise EditRefused(CHANGED_OUTSIDE.format(name=where.name))
        if not _as_bears_left_it(where, latest[row.track_id]):
            raise EditRefused(CHANGED_OUTSIDE.format(name=where.name))
        audio = None
        if row.set_aside_audio is not None:
            audio = Path(row.set_aside_audio)
            if not audio.is_file():
                raise EditRefused(AUDIO_PURGED)
        before = moves.tags_from_json(row.before_tags)
        # A field the record predates stays as the file has it now.
        before = replace(before, **{n: getattr(now, n) for n in moves.unrecorded(row.before_tags)})
        changes.append(
            FileChange(
                track_id=row.track_id,
                tags=replace(before, isrc=None),
                exact=True,
                path=Path(row.before_path),
                audio=audio,
                cover=_cover_from(row.set_aside_cover) if row.cover_changed else None,
            )
        )
    covers = []
    for record in json.loads(entry.folder_covers):
        restore = tuple((Path(p), name) for p, name in record["before"])
        if any(not p.is_file() for p, _ in restore):
            raise EditRefused(AUDIO_PURGED.replace("audio", "cover"))
        covers.append(FolderCoverChange(Path(record["folder"]), None, restore))
    back = []
    for src, dst in reversed(json.loads(entry.file_moves)):
        if not Path(dst).exists():
            raise EditRefused(CHANGED_OUTSIDE.format(name=Path(dst).name))
        back.append(FileMove(Path(dst), Path(src)))
    return Edit(
        f"Undo: {entry.label}",
        tuple(changes),
        tuple(covers),
        undo_of=entry.id,
        moves=tuple(back),
        prune_folders=entry.prune_folders,
        carry_companions=entry.carry_companions,
    )


def _as_bears_left_it(path: Path, last: LibraryEditFile | None) -> bool:
    """Whether the file's size and mtime are still what Bears' last edit of it left (true when
    that edit predates keeping them)."""
    if last is None or last.after_size is None or last.after_mtime_ns is None:
        return True
    try:
        stat = path.stat()
    except OSError:
        return False
    return (stat.st_size, stat.st_mtime_ns) == (last.after_size, last.after_mtime_ns)


async def preview_undo(entry_id: int) -> EditPreview:
    return await preview(await _undo_edit(entry_id))


async def undo(entry_id: int, confirm: str | None = None) -> EditResult:
    """Undo a history entry: a new edit back to its "before" (module docstring). Raises
    EditRefused when a file changed outside Bears since, or its set-aside audio is gone."""
    return await apply(await _undo_edit(entry_id), confirm)


# --- History ----------------------------------------------------------------------------------


async def list_history(limit: int = 50, track_id: int | None = None) -> list[HistoryEntry]:
    """The most recent edits first; with `track_id`, only those that touched that track."""
    async with async_session() as session:
        query = select(LibraryEdit).order_by(LibraryEdit.id.desc()).limit(limit)
        if track_id is not None:
            query = query.where(
                LibraryEdit.id.in_(
                    select(LibraryEditFile.edit_id).where(LibraryEditFile.track_id == track_id)
                )
            )
        entries = list((await session.execute(query)).scalars())
        rows = list(
            (
                await session.execute(
                    select(LibraryEditFile)
                    .where(LibraryEditFile.edit_id.in_([e.id for e in entries]))
                    .order_by(LibraryEditFile.id)
                )
            ).scalars()
        )
    by_entry: dict[int, list[HistoryFile]] = {}
    for row in rows:
        by_entry.setdefault(row.edit_id, []).append(
            HistoryFile(
                row.track_id,
                Path(row.before_path),
                Path(row.after_path),
                Path(row.move_to) if row.move_to else None,
                row.outcome,
                row.note,
            )
        )
    waiting = moves.waiting_for_navidrome()
    return [
        HistoryEntry(
            e.id,
            e.label,
            e.created_at,
            e.undone,
            e.undo_of,
            waiting and any(f.outcome == moves.PENDING for f in by_entry.get(e.id, [])),
            by_entry.get(e.id, []),
        )
        for e in entries
    ]


async def recent_edits(limit: int = 50) -> list[HistoryEntry]:
    """Recent edits as the Library shows them, newest first: an Undo is folded into the edit it
    undid (its `undo`), so the pair is one line; an Undo whose edit is older than the history
    read here stays a line of its own. The history itself keeps both entries."""
    # Each line folds in at most one Undo (an Undo can't be undone), so twice the limit in
    # entries always gives `limit` lines when the history has them.
    entries = await list_history(limit=2 * limit)
    ids = {e.id for e in entries}
    undos = {e.undo_of: e for e in entries if e.undo_of in ids}
    return [replace(e, undo=undos.get(e.id)) for e in entries if e.undo_of not in ids][:limit]
