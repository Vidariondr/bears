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
    # The Release's disambiguation comment ("Streaming release": TrackTags.album_comment) and
    # its number of media (TrackTags.disc_total). From MusicBrainz only: the comment with the
    # Release, the medium count looked up when Accept places the track (a recording lookup
    # lists only the medium the recording is on).
    album_comment: str | None = None
    disc_total: int | None = None
    # The Deezer album a Deezer Candidate is on, never a tag: an Incoming album offers it as a
    # Release. None for every other source (and Deezer Candidates stored before it was kept).
    deezer_album_id: str | None = None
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
    # The Existing album's release comment, shown after its name (#24); None: it has none.
    existing_album_comment: str | None = None
    track_number_taken: bool = False
    # Computed when served (issue 39), for a Candidate joining a Library album whose disc no
    # Release track gave: `disc` is then the one it takes there (`bears.core.library.
    # disc_joining`); `disc_cleared` when that is none, so Accept removes the file's own;
    # `disc_warning` when it will stand apart as "Disc 0".
    disc_cleared: bool = False
    disc_warning: str | None = None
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
    # How long the file plays, in seconds; only read while awaiting review, None otherwise.
    length: float | None = None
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
    # "This cover isn't square (1280 × 720)." when the cover Accept will put on the track (the
    # Chosen cover, else the Embedded cover) isn't square; None otherwise, or when its size can't be
    # read. Only checked while awaiting review; served, never stored.
    cover_warning: str | None = None
    # Where Reject moved the file (inside the import folder's rejected area); None otherwise.
    rejected_path: str | None = None
    # The Incoming album it is a member of (`GET /albums`); None for a single Incoming track.
    incoming_album_id: str | None = None
    # Whether its Download request already says where it goes (a Replacement or pinned Library
    # Candidate): such a file can't be grouped by hand.
    requested: bool = False
    # What the review page points out about the Incoming track while it awaits review (e.g. "This
    # doesn't sound like the recording you picked in Discovery."); served, never stored.
    review_warnings: list[str] = []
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


class AlbumCandidate(BaseModel):
    """One Release an Incoming album could be (GLOSSARY.md "album Candidate"). `id` is
    `<source>:<release_id>`; a Library one's (`source` "library") release is the Library
    album's key. `held`: how many members are on it (named by their own Candidates, placed on
    its tracklist, or fitting the Library album); None while that isn't known (a search
    result whose tracklist hasn't been fetched). `origin` is where it came from: "candidates",
    "search", "library", or "manual" (the user's own search)."""

    id: str
    source: str  # "musicbrainz" | "deezer" | "library"
    release_id: str
    origin: Literal["candidates", "search", "library", "manual"]
    album: str | None = None
    album_artist: str | None = None
    album_artists: list[str] = []
    date: str | None = None  # "1989-04-17", or only the year
    type: str | None = None  # "Album", "Compilation", "Single", ...
    country: str | None = None
    format: str | None = None
    track_count: int | None = None
    cover_url: str | None = None
    url: str | None = None  # the Release's page at its source
    held: int | None = None


class AlbumTrackOut(BaseModel):
    """One track of the chosen Release, with the members placed on it (two or more: a clash)."""

    disc: int
    position: int
    title: str | None
    artist: str | None
    artists: list[str]  # the credit's Separate artists, when the source names them
    length: float | None
    member_ids: list[str]


class AlbumMemberOut(BaseModel):
    """A member as the album panel shows it inline: its file, and its title / artist / album /
    track in the file and as Accept album will write them (`will_be`, None while it's on no
    track)."""

    id: str
    file_name: str
    path: str  # relative to the import folder
    format: str  # "FLAC", "MP3", ...
    length: float | None
    status: str
    error: str | None = None  # its matching error, when it has one
    file_tags: dict[str, Any] = {}
    will_be: dict[str, Any] | None = None


class AlbumAcceptOut(BaseModel):
    """Accept album's progress (state `accept`): "running" while its job runs, "failed" with
    `error` when a file couldn't go in (the rest wait for Try again), "done" once every file
    is in. `done` of `total` files are in the library; `warnings` are for the user (a missing
    cover, no ReplayGain), each once."""

    status: Literal["running", "failed", "done"]
    done: int
    total: int
    error: str | None = None
    warnings: list[str] = []


class AlbumFieldEdits(BaseModel):
    """Edit tags' album-wide fields; None: not edited. An edited `album_artist` without
    `album_artists` drops the Release's Separate album artists (Navidrome's split applies)."""

    album: str | None = None
    album_artist: str | None = None
    year: int | None = None
    genre: list[str] | None = None
    album_artists: list[str] | None = None  # empty: Navidrome splits the album artist


class TrackFieldEdits(BaseModel):
    """Edit tags' fields of one Release track; None: not edited. An edited `artist` without
    `artists` drops the Release's Separate artists for it."""

    title: str | None = None
    artist: str | None = None
    artists: list[str] | None = None  # empty: Navidrome splits the artist


class AlbumTagEdits(BaseModel):
    """Edit tags (state `tag_edits`): what the user changed of the chosen Release's tags, laid
    over them at Accept album. `tracks` is keyed by "<disc>-<position>"."""

    album: AlbumFieldEdits = AlbumFieldEdits()
    tracks: dict[str, TrackFieldEdits] = {}


class HandAlbumFields(BaseModel):
    """Tag by hand's album-wide fields."""

    album: str | None = None
    album_artist: str | None = None
    year: int | None = None
    genre: list[str] = []


class HandRow(BaseModel):
    """Tag by hand's row of one member."""

    member_id: str
    disc: int | None = None
    track: int | None = None
    title: str | None = None
    artist: str | None = None
    artists: list[str] = []  # Separate artists; empty: Navidrome splits the artist


class HandTags(BaseModel):
    """Tag by hand (state `tag_by_hand`): no Release, a hand-filled form. `rows` in the
    members' order, one per member."""

    album: HandAlbumFields = HandAlbumFields()
    rows: list[HandRow] = []


class AlbumCoverOut(BaseModel):
    """The cover Accept album gives every member (`album_cover`): `url` the panel loads (None:
    no cover), `source` where it comes from (a Chosen cover's source, "dropped", "embedded",
    "folder" for a library album's Folder cover kept, an album Candidate's source, or "none"),
    `actions` what Accept album does with it ("will embed", "kept", ...). The `*_url`s are the
    Change cover tiles: the dropped folder's image, the first member's Embedded cover, the
    library album folder's Folder cover (None when there's none)."""

    url: str | None
    source: str
    actions: list[str]
    chosen: ChosenCoverOut | None = None
    dropped_url: str | None = None
    embedded_url: str | None = None
    folder_url: str | None = None


class AlbumCoverPick(BaseModel):
    """Which cover to make the Incoming album's Chosen cover: the dropped folder's image, the
    first member's Embedded cover, the library album folder's Folder cover, an album
    Candidate's cover (`candidate_id`), or any image `url` (`source` naming where from)."""

    kind: Literal["dropped", "embedded", "folder", "candidate", "url"]
    candidate_id: str | None = None
    url: str | None = None
    source: str | None = None


class IncomingAlbumDetail(BaseModel):
    """The album panel (GET /albums/{id}): the band, album Candidates (best first, the chosen
    one among them), and the chosen Release's tracklist with each member on its track."""

    id: str
    folder: str | None  # relative to the import folder; None when grouped by hand
    members: list[AlbumMemberOut]  # in flight, path order
    total: int  # len(members)
    matching: int  # how many are still matching
    # The album as Accept album writes it: Tag by hand's, else the chosen Release's with the
    # Edit tags over it (the Release's own stay on its Candidate).
    album: str | None
    album_artist: str | None
    album_artists: list[str]
    candidates: list[AlbumCandidate]
    chosen_id: str | None
    # None when nothing is chosen, or its tracklist couldn't be fetched (`tracklist_error`).
    tracks: list[AlbumTrackOut] | None
    not_on_release: list[str]  # member ids on no track of the chosen Release
    tracklist_error: str | None
    search_failed: list[str]  # one sentence per Release search source that failed
    blockers: list[str] = []  # what holds Accept album back, for the user; empty: it can go
    accept: AlbumAcceptOut | None = None  # None until Accept album is asked for
    # The user's Edit tags over the chosen Release (`tracks` stay the Release's).
    tag_edits: AlbumTagEdits = AlbumTagEdits()
    # Tag by hand's form; None while a Release is used.
    tag_by_hand: HandTags | None = None
    cover: AlbumCoverOut | None = None


class GroupByHandRequest(BaseModel):
    """Review as an album: the single Incoming tracks (`GET /pending` ids) to put together."""

    member_ids: list[str]


class AlbumPlacementRequest(BaseModel):
    """Put a member on a Release track by hand: `track` is "<disc>-<position>", or None for
    Not on this Release."""

    track: str | None = None


class AlbumAcceptRequest(BaseModel):
    """Accept album; `force` is Replace anyway (files whose library path holds a track)."""

    force: bool = False


class AlbumLibraryRow(BaseModel):
    """Where Accept album puts one member, and whether a library track is there already (with
    the Navidrome PID verdicts for replacing it, as `LibraryTargetOut`)."""

    member_id: str
    file_name: str
    target_path: str  # relative to the library folder
    exists: bool
    pid_changes: bool | None = None
    album_pid_changes: bool | None = None
    pid_reason: str | None = None
    replace_verdict: str | None = None
    # Joining an Existing album: another track of it has this disc + track number already.
    track_number_taken: bool = False


class AlbumLibraryCheckOut(BaseModel):
    rows: list[AlbumLibraryRow]  # one per member on a track, in tracklist order


class HandledAlbumOut(BaseModel):
    """An Incoming album in Recently handled: "Accepted *Doolittle*, 8 of 14 tracks", or
    rejected with Undo. `member_ids` are its Incoming tracks this entry stands for (the page
    leaves them out of the single entries)."""

    id: str
    action: Literal["accepted", "rejected"]
    album: str | None
    tracks: int
    total: int
    member_ids: list[str]
    handled_at: datetime


class AlbumReleaseSearchRequest(BaseModel):
    """The album panel's search box: "Artist - Album", an album name, or a release link."""

    query: str = Field(min_length=1)


class AlbumReleaseSearchOut(BaseModel):
    results: list[AlbumCandidate]
    failed: list[str]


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
