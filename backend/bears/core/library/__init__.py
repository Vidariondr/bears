"""The Library in `bears.core`: Bears' own record of the music folder (tracks, albums grouped
like Navidrome's album PID, Scattered albums, the last scan), kept here rather than in the library
module so the importer can read it too (`docs/architecture.md`)."""

from bears.core.library.grouping import album_key, artist_names
from bears.core.library.lookup import AlbumInLibrary, albums_by_key
from bears.core.library.models import LibraryAlbum, LibraryScanState, LibraryTrack
from bears.core.library.scan import (
    SCAN_JOB,
    ScanStatus,
    ScanSummary,
    files_in_use,
    forget_file,
    mark_in_use,
    register_file,
    register_scan_job,
    request_scan,
    scan_library,
    scan_on_schedule,
    scan_status,
    unmark_in_use,
)

__all__ = [
    "SCAN_JOB",
    "AlbumInLibrary",
    "LibraryAlbum",
    "LibraryScanState",
    "LibraryTrack",
    "ScanStatus",
    "ScanSummary",
    "album_key",
    "albums_by_key",
    "artist_names",
    "files_in_use",
    "forget_file",
    "mark_in_use",
    "register_file",
    "register_scan_job",
    "request_scan",
    "scan_library",
    "scan_on_schedule",
    "scan_status",
    "unmark_in_use",
]
