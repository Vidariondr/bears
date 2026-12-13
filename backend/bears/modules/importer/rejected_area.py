"""The rejected area: a dot-directory inside the import folder where Reject moves an Incoming
track's file. The watcher never scans it, and purges files there after `RETENTION`, so a
mistaken Reject can be undone for a week without the file ever coming back for review."""

import os
import time
from datetime import timedelta
from pathlib import Path

REJECTED_DIR_NAME = ".rejected"
RETENTION = timedelta(days=7)


def rejected_dir(import_dir: Path) -> Path:
    return import_dir / REJECTED_DIR_NAME


def rejected_location(import_dir: Path, pending_id: str, source_path: Path) -> Path:
    """One subfolder per Incoming track, so two rejected files with the same name never clash."""
    return rejected_dir(import_dir) / pending_id / source_path.name


def is_ignored(import_dir: Path, path: Path) -> bool:
    """Anything under a dot-directory of the import folder (the rejected area, temp dirs) is
    not an Incoming track."""
    try:
        relative = path.relative_to(import_dir)
    except ValueError:
        return False
    return any(part.startswith(".") for part in relative.parts[:-1])


def mark_rejected_now(path: Path) -> None:
    """A move keeps the file's old mtime; reset it so retention counts from the Reject."""
    now = time.time()
    os.utime(path, (now, now))


def purge_expired(import_dir: Path) -> None:
    root = rejected_dir(import_dir)
    if not root.is_dir():
        return
    cutoff = time.time() - RETENTION.total_seconds()
    for path in root.rglob("*"):
        try:
            if path.is_file() and path.stat().st_mtime < cutoff:
                path.unlink()
        except OSError:
            continue
    # Remove now-empty per-track folders, deepest first.
    for path in sorted(root.rglob("*"), key=lambda p: len(p.parts), reverse=True):
        if path.is_dir():
            try:
                path.rmdir()
            except OSError:
                pass
