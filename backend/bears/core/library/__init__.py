"""The Library in `bears.core`: Bears' own record of the music folder (tracks, albums grouped
like Navidrome's album PID, Scattered albums, the last scan), kept here rather than in the library
module so the importer can read it too (`docs/architecture.md`)."""

from bears.core.library.fit import Fit, Recording, fits
from bears.core.library.grouping import album_key, artist_names
from bears.core.library.lookup import AlbumInLibrary, albums_by_key
from bears.core.library.matching import ReleaseTrack, TrackMatch, match_tracks
from bears.core.library.models import (
    LibraryAlbum,
    LibraryProposedRelease,
    LibraryReleaseLink,
    LibraryScanState,
    LibraryTrack,
)
from bears.core.library.proposals import (
    ProposedRelease,
    fingerprint,
    proposal,
    proposals,
    save_proposal,
)
from bears.core.library.releases import (
    NoReleaseLinked,
    ReleaseLink,
    TagsLinked,
    Tracklist,
    TracklistUnavailable,
    cached_tracklist,
    fetch_tracklist,
    load_tracklist,
    release_link,
    release_links,
    set_hand_link,
    unlink,
)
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
    "Fit",
    "LibraryAlbum",
    "LibraryProposedRelease",
    "LibraryReleaseLink",
    "LibraryScanState",
    "LibraryTrack",
    "NoReleaseLinked",
    "ProposedRelease",
    "Recording",
    "ReleaseLink",
    "ReleaseTrack",
    "ScanStatus",
    "ScanSummary",
    "TagsLinked",
    "TrackMatch",
    "Tracklist",
    "TracklistUnavailable",
    "album_key",
    "albums_by_key",
    "artist_names",
    "cached_tracklist",
    "fetch_tracklist",
    "fingerprint",
    "files_in_use",
    "fits",
    "forget_file",
    "load_tracklist",
    "mark_in_use",
    "match_tracks",
    "proposal",
    "proposals",
    "register_file",
    "release_link",
    "release_links",
    "save_proposal",
    "set_hand_link",
    "register_scan_job",
    "request_scan",
    "scan_library",
    "scan_on_schedule",
    "scan_status",
    "unlink",
    "unmark_in_use",
]
