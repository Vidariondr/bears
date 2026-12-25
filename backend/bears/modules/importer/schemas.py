from datetime import datetime
from typing import Any, Literal
from uuid import uuid4

from pydantic import BaseModel, Field

# Re-exported for the importer's callers; cover search itself is bears.core.cover_search.
from bears.core.cover_search import CoverSearchOut as CoverSearchOut
from bears.core.cover_search import CoverSearchResult as CoverSearchResult


class ExistingAlbumTrack(BaseModel):
    """A track already in an Existing album folder (tags, falling back to the filename)."""

    disc: int | None = None
    track: int | None = None
    title: str
    filename: str


class LibraryFit(BaseModel):
    """What a Library Candidate does to its album: fills one of its Missing tracks, is a
    duplicate of a track the album already has (which never blocks Accept), or ("joins") just
    joins an album by the same album artist whose name matches the track's album but not its
    album key (another edition or Release). `probable` when only the title and length matched.
    `disc` / `track` are the Release's position, `discs` its disc count (a one-disc Release names
    no disc); None for "joins", which has no tracklist to place it by."""

    kind: Literal["fills", "duplicate", "joins"]
    probable: bool
    album: str | None
    disc: int | None = None
    track: int | None = None
    discs: int | None = None
    # "joins" only: the album name the track itself came with ("Doolittle (Remastered)").
    track_album: str | None = None
    # A pinned Library Candidate: the file was downloaded to fill this Missing track (a Download
    # request), so it is offered even when ordinary fit wouldn't find it.
    requested: bool = False
    # Requested only: the file's length is over 3 s off the tracklist's (likely another version).
    length_differs: bool = False
    # A duplicate: the Library track it duplicates, which Accept replaces (after the prompt).
    present_track_id: int | None = None


class AudioFacts(BaseModel):
    """What a file is, for comparing a Replacement Candidate's old and new audio."""

    format: str  # the extension, e.g. "flac"
    bitrate: int | None  # bits per second
    length: float | None  # seconds


class Replacement(BaseModel):
    """What a Replacement Candidate replaces: the Library track a Redownload was requested for
    (its album and position, for "Replaces *Discovery* track 1"), its audio against the new
    file's, and whether Accept must wait (`waiting`: the track has a Pending move)."""

    track_id: int
    album: str | None
    disc: int | None
    track: int | None
    old: AudioFacts
    new: AudioFacts
    # The lengths are over 3 s apart: likely a different version.
    length_differs: bool
    waiting: str | None = None


class TrackCandidate(BaseModel):
    # Opaque and stable for the Incoming track's life: assigned when the Candidate is created and
    # stored with it. Requests name a Candidate by it, so the list can grow and re-sort. A Library
    # Candidate's is derived from its album and release track, so it is the same on every serve.
    id: str = Field(default_factory=lambda: uuid4().hex)
    # "acoustid+musicbrainz" | "itunes" | "deezer" | "musicbrainz" | "tags-only" | "filename" |
    # "library" (a Library Candidate: computed when the row is served, never stored) |
    # "replacement" (a Replacement Candidate for a Redownload, computed likewise)
    source: str
    confidence: float

    title: str | None = None
    artist: str | None = None
    album: str | None = None
    album_artist: str | None = None
    track: int | None = None
    disc: int | None = None
    year: int | None = None
    musicbrainz_trackid: str | None = None
    # The track's id on its Release (TrackTags.musicbrainz_releasetrackid).
    musicbrainz_releasetrackid: str | None = None
    musicbrainz_albumid: str | None = None
    # Separate artists (GLOSSARY.md) for `artist` / `album_artist`: only from a source that names
    # them one by one (MusicBrainz), else empty, and then Accept writes no list.
    artists: list[str] = []
    album_artists: list[str] = []
    cover_url: str | None = None
    # For display only, never a tag: the Release's type when it isn't a plain Album ("Single",
    # "Compilation", "EP · Live", ...); None for an Album or a Candidate without a Release.
    release_type: str | None = None
    # The recording's ISRC, for finding Library Candidates only (never written): from a source
    # that gives one (MusicBrainz), or the file's own tags (tags-only).
    isrc: str | None = None
    # Set on a Library Candidate only.
    library_fit: LibraryFit | None = None
    # Set on a Replacement Candidate only (source "replacement").
    replacement: Replacement | None = None

    fits_existing_album: bool = False
    existing_album_track_count: int | None = None
    # Both computed at serve time; None/False when the Candidate doesn't add to an Existing album.
    existing_album_tracks: list[ExistingAlbumTrack] | None = None
    track_number_taken: bool = False
    # The file name of the Existing album's Folder cover (GET .../folder-cover serves it), which
    # Navidrome shows before any Embedded cover; None for a new album or one without a cover file.
    folder_cover: str | None = None


class ChosenCoverOut(BaseModel):
    """The Chosen cover (GET .../chosen-cover serves it). `source` is where it came from: a
    Candidate source ("itunes", "deezer", "musicbrainz", ...), "embedded", "folder", "upload",
    or what a url pick named. `url` is the link it was downloaded from (None for an embedded,
    folder or uploaded one), so the Change cover modal can mark the tile it came from."""

    source: str
    url: str | None = None


class PendingImportOut(BaseModel):
    id: str
    source_path: str
    status: str
    candidates: list[TrackCandidate]
    chosen_candidate_id: str | None
    error: str | None
    # "fingerprinting" | "acoustid_lookup" | "musicbrainz_lookup" | "itunes_search" |
    # "deezer_search" while matching runs; None otherwise.
    matching_step: str | None = None
    existing_tags: dict[str, Any] = {}  # core.tags.TrackTags field names (= Candidate field names)
    # Whether the file has an Embedded cover (GET .../cover serves it); only checked while the
    # Incoming track awaits review, False otherwise.
    has_embedded_cover: bool = False
    # Whether that Embedded cover really is a JPEG or PNG, i.e. whether file mode can move it into
    # the album folder (otherwise Accept keeps it embedded).
    embedded_cover_is_jpeg_or_png: bool = False
    # Whether the file holds any picture at all, a back cover or booklet scan included: what file
    # mode's clearing would remove. Only checked while awaiting review.
    has_embedded_pictures: bool = False
    # The cover the user picked for Accept to use instead of the default one; None without one.
    chosen_cover: ChosenCoverOut | None = None
    # Where Reject moved the file (inside the import folder's rejected area); None otherwise.
    rejected_path: str | None = None
    # The Incoming album it is a member of (`GET /albums`); None for a single Incoming track.
    incoming_album_id: str | None = None
    # The final tags Accept wrote (TrackTags field names) and the library path it moved the file
    # to; None unless accepted, and for rows accepted before these were recorded.
    final_tags: dict[str, Any] | None = None
    library_path: str | None = None
    # When it was accepted/rejected; None while in flight or if not recorded.
    handled_at: datetime | None = None
    # Only on Accept's own response: what didn't work out while accepting the track, which still
    # went in: no ReplayGain (e.g. ffmpeg failed to measure it), and/or not the cover it should
    # have had (e.g. the Candidate's cover couldn't be downloaded). Never stored.
    warning: str | None = None
    created_at: datetime
    updated_at: datetime


class IncomingAlbumOut(BaseModel):
    """An Incoming album (GET /albums): `folder` relative to the import folder (None when
    grouped by hand), `member_ids` its in-flight Incoming tracks in path order."""

    id: str
    folder: str | None
    member_ids: list[str]


class LibraryTargetRequest(BaseModel):
    """The selected Candidate, by `id` (None = the first), plus any manual-edit overrides."""

    candidate_id: str | None = None
    tags_override: dict[str, Any] | None = None


class AcceptRequest(LibraryTargetRequest):
    force: bool = False


# Where a `url` pick may say it came from: the image link box, or a cover search source.
UrlCoverSource = Literal["url", "itunes", "deezer", "coverartarchive", "discogs"]


class ChooseCoverRequest(LibraryTargetRequest):
    """Which cover to make the Chosen cover: the file's Embedded cover, the Folder cover of the
    album folder Accept would use (the Candidate named by `candidate_id` plus any `tags_override`),
    the Candidate's cover, or any image `url` (e.g. a cover search result), with `source` naming
    where it came from."""

    kind: Literal["embedded", "folder", "candidate", "url"]
    url: str | None = None
    source: UrlCoverSource | None = None


class LibraryTargetOut(BaseModel):
    """Where Accept would put an Incoming track, and whether that replaces a library track."""

    target_path: str
    exists: bool
    # Navidrome PID verdicts for replacing the existing file, the track's and its album's; None
    # when nothing exists there, or when a file exists but its tags can't be read (verdict
    # unknown; pid_reason says so). Only the album's reaches the user (`LibraryCollision`).
    pid_changes: bool | None = None
    album_pid_changes: bool | None = None
    pid_reason: str | None = None
    # What replacing the existing file does, in plain words (the 409's text after the path);
    # None when nothing exists there.
    replace_verdict: str | None = None
    # The Folder cover file name in that album folder (GET .../folder-cover serves it); None when
    # the folder doesn't exist yet or has none.
    folder_cover: str | None = None


class SearchRequest(BaseModel):
    query: str = Field(min_length=1)
