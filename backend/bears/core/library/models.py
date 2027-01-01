"""The Library tables: Bears' own record of the music folder, kept current by the Library scan
and by `register_file` / `forget_file` whenever Bears writes a file itself."""

from datetime import datetime

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from bears.core.models import Base


class LibraryTrack(Base):
    """One audio file in the music folder. Its id survives a move (by Bears, or outside Bears
    when one scan sees it go and come back elsewhere), so later history can hang off it."""

    __tablename__ = "library_tracks"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    path: Mapped[str] = mapped_column(String, unique=True)
    size: Mapped[int] = mapped_column(Integer)
    mtime_ns: Mapped[int] = mapped_column(Integer)

    # Every TrackTags field; the artist lists and genres as JSON arrays (NULL: the file has none).
    title: Mapped[str | None] = mapped_column(String, nullable=True)
    artist: Mapped[str | None] = mapped_column(String, nullable=True)
    album: Mapped[str | None] = mapped_column(String, nullable=True)
    album_artist: Mapped[str | None] = mapped_column(String, nullable=True)
    track: Mapped[int | None] = mapped_column(Integer, nullable=True)
    disc: Mapped[int | None] = mapped_column(Integer, nullable=True)
    disc_total: Mapped[int | None] = mapped_column(Integer, nullable=True)
    year: Mapped[int | None] = mapped_column(Integer, nullable=True)
    album_comment: Mapped[str | None] = mapped_column(String, nullable=True)
    musicbrainz_trackid: Mapped[str | None] = mapped_column(String, nullable=True)
    musicbrainz_releasetrackid: Mapped[str | None] = mapped_column(String, nullable=True)
    musicbrainz_albumid: Mapped[str | None] = mapped_column(String, nullable=True)
    artists: Mapped[str | None] = mapped_column(Text, nullable=True)
    album_artists: Mapped[str | None] = mapped_column(Text, nullable=True)
    genre: Mapped[str | None] = mapped_column(Text, nullable=True)  # JSON array, like the lists
    isrc: Mapped[str | None] = mapped_column(String, nullable=True)

    format: Mapped[str] = mapped_column(String)  # the extension, e.g. "flac"
    bitrate: Mapped[int | None] = mapped_column(Integer, nullable=True)  # bits per second
    length: Mapped[float | None] = mapped_column(Float, nullable=True)  # seconds

    album_key: Mapped[str] = mapped_column(String, index=True)
    scanned_at: Mapped[datetime] = mapped_column(DateTime)


class LibraryAlbum(Base):
    """The tracks sharing an album key (`bears.core.library.album_key`): grouped like Navidrome's
    album PID, never by folder."""

    __tablename__ = "library_albums"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    key: Mapped[str] = mapped_column(String, unique=True)
    album: Mapped[str | None] = mapped_column(String, nullable=True)
    album_artist: Mapped[str | None] = mapped_column(String, nullable=True)
    year: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # The release comment shown after its name (the most common of its tracks'); NULL: none.
    album_comment: Mapped[str | None] = mapped_column(String, nullable=True)
    track_count: Mapped[int] = mapped_column(Integer)
    scattered: Mapped[bool] = mapped_column(Boolean, default=False)
    # JSON array of the folders its tracks sit in, when Scattered; NULL otherwise.
    scattered_folders: Mapped[str | None] = mapped_column(Text, nullable=True)
    # Against the linked Release's cached tracklist: its track count and how many of those no
    # track of the album matches. Both NULL while nothing is cached.
    release_track_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    missing_count: Mapped[int | None] = mapped_column(Integer, nullable=True)


class LibraryReleaseLink(Base):
    """The Release an album is linked to (one per album, by album key). `origin` "tags": the
    files' `musicbrainz_albumid`, set by the scan and never overridden; "hand": picked in Bears,
    kept only in this table."""

    __tablename__ = "library_release_links"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    album_key: Mapped[str] = mapped_column(String, unique=True)
    source: Mapped[str] = mapped_column(String)  # "musicbrainz" | "deezer"
    release_id: Mapped[str] = mapped_column(String)
    origin: Mapped[str] = mapped_column(String)  # "tags" | "hand"
    # When the source answered that it doesn't know the Release: the background tracklist fetch
    # after a scan (`bears.core.library.tracklists`) doesn't ask again for this link.
    not_found_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class LibraryReleaseTracklist(Base):
    """A linked Release's tracklist, fetched the first time the album is opened (a tags link's:
    after the scan that linked it) and kept until
    "Refresh Release" or the link changes, so Missing tracks show offline."""

    __tablename__ = "library_release_tracklists"

    link_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("library_release_links.id", ondelete="CASCADE"), primary_key=True
    )
    title: Mapped[str | None] = mapped_column(String, nullable=True)
    date: Mapped[str | None] = mapped_column(String, nullable=True)
    status: Mapped[str | None] = mapped_column(String, nullable=True)
    type: Mapped[str | None] = mapped_column(String, nullable=True)
    # JSON array of the release tracks: disc, position, title, artist, length (s), recording_id,
    # isrc, release_track_id.
    tracks: Mapped[str] = mapped_column(Text)
    fetched_at: Mapped[datetime] = mapped_column(DateTime)


class LibraryEdit(Base):
    """One applied Library edit (`bears.core.library_edits`): its Undo entry in the edit history.
    Its per-file rows are `LibraryEditFile`."""

    __tablename__ = "library_edits"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    label: Mapped[str] = mapped_column(String)  # "Edit track", "Edit album", "Undo: Gather", ...
    created_at: Mapped[datetime] = mapped_column(DateTime)
    undone: Mapped[bool] = mapped_column(Boolean, default=False)
    # The entry this edit undid, when it is an Undo.
    undo_of: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # JSON array of Folder cover changes: {"folder", "before": [[set-aside path, file name], ...],
    # "after": file name or null}.
    folder_covers: Mapped[str] = mapped_column(Text, default="[]")
    # JSON array of the non-track files the edit moved (`FileMove`): [[src, dst], ...].
    file_moves: Mapped[str] = mapped_column(Text, default="[]", server_default="[]")
    # Whether the edit deleted folders its moves left empty (its Undo does the same).
    prune_folders: Mapped[bool] = mapped_column(Boolean, default=False, server_default="0")
    # Whether each moving track took its sidecars (and a whole folder its Folder cover) along;
    # its Undo does the same.
    carry_companions: Mapped[bool] = mapped_column(Boolean, default=False, server_default="0")


class LibraryEditFile(Base):
    """One file of a Library edit: its "before" and "after" and what became of it. Deleted with
    its track when a scan finds the file gone."""

    __tablename__ = "library_edit_files"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    edit_id: Mapped[int] = mapped_column(ForeignKey("library_edits.id"), index=True)
    track_id: Mapped[int] = mapped_column(Integer, index=True)
    # Full TrackTags as JSON objects (lists as arrays, absent fields null).
    before_tags: Mapped[str] = mapped_column(Text)
    after_tags: Mapped[str] = mapped_column(Text)
    before_path: Mapped[str] = mapped_column(String)
    # Where the file is after the edit; while a move is pending (or after it was dropped), the
    # place it was meant to go is `move_to`.
    after_path: Mapped[str] = mapped_column(String)
    move_to: Mapped[str | None] = mapped_column(String, nullable=True)
    before_size: Mapped[int] = mapped_column(Integer)
    before_mtime_ns: Mapped[int] = mapped_column(Integer)
    # The file as Bears left it (after its Pending move, once done): Undo refuses when the file
    # no longer is. NULL for edits recorded before these were kept.
    after_size: Mapped[int | None] = mapped_column(Integer, nullable=True)
    after_mtime_ns: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # A Pending move's companions, moved with it: JSON [[src, dst, "sidecar" | "cover"], ...].
    companions: Mapped[str | None] = mapped_column(Text, nullable=True)
    # The old audio, set aside when the edit swapped in other audio.
    set_aside_audio: Mapped[str | None] = mapped_column(String, nullable=True)
    # Whether the edit changed the Embedded cover, and the old one set aside (NULL: it had none).
    cover_changed: Mapped[bool] = mapped_column(Boolean, default=False)
    set_aside_cover: Mapped[str | None] = mapped_column(String, nullable=True)
    # "done", "pending_move" (retagged, waiting for Navidrome to rescan before the move) or
    # "not_moved" (the Pending move was dropped).
    outcome: Mapped[str] = mapped_column(String)
    note: Mapped[str | None] = mapped_column(String, nullable=True)


class LibraryScanState(Base):
    """The last Library scan's summary: a single row (id 1)."""

    __tablename__ = "library_scan_state"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    started_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    added: Mapped[int] = mapped_column(Integer, default=0)
    removed: Mapped[int] = mapped_column(Integer, default=0)
    changed: Mapped[int] = mapped_column(Integer, default=0)
    unreadable: Mapped[int] = mapped_column(Integer, default=0)
    unreadable_paths: Mapped[str] = mapped_column(Text, default="[]")  # JSON array
    first_scan_done: Mapped[bool] = mapped_column(Boolean, default=False)
    # Set by a migration that changes how albums are grouped: the next start regroups the
    # Library from the stored tags, then clears it (`bears.core.library.regroup`).
    regroup_pending: Mapped[bool] = mapped_column(Boolean, default=False, server_default="0")


class LibraryProposedRelease(Base):
    """What "Link all albums" found for an unlinked album (Proposed Release): a confident
    Release for the user to confirm, an ambiguous choice (with the search results, for hand
    linking), or nothing ("none": tried, skipped by the next run unless retried). Dropped when
    the album's tracks change (`fingerprint`), when the album goes, or when it is linked."""

    __tablename__ = "library_proposed_releases"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    album_key: Mapped[str] = mapped_column(String, unique=True)
    kind: Mapped[str] = mapped_column(String)  # "confident" | "ambiguous" | "none"
    # The album's tracks when proposed (`proposals.fingerprint`): it is stale once they differ.
    fingerprint: Mapped[str] = mapped_column(String)
    tried_at: Mapped[datetime] = mapped_column(DateTime)
    # A confident proposal's Release, its tracklist (JSON, as `LibraryReleaseTracklist`) and
    # how many identical editions it stands for; NULL otherwise.
    source: Mapped[str | None] = mapped_column(String, nullable=True)
    release_id: Mapped[str | None] = mapped_column(String, nullable=True)
    tracklist: Mapped[str | None] = mapped_column(Text, nullable=True)
    editions: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # The Missing tracks linking it would add.
    missing_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # JSON array of the search results an ambiguous album is chosen from; NULL otherwise.
    results: Mapped[str | None] = mapped_column(Text, nullable=True)


class DownloadRequest(Base):
    """A Download request (`bears.core.library.download_requests`): asking for one track to be
    downloaded, a Redownload of a Library track (`track_id`), a Missing track of a linked album
    (`album_key` + `release_track_id`) or a Playlist track from Discovery (`recording_id` +
    `match_key`, no target in the Library) or a YouTube video pasted on the Downloader page
    (`video_url`, no target either). The downloader records the arrived file's
    import-folder path; the importer finds the request by that path."""

    __tablename__ = "download_requests"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    track_id: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
    album_key: Mapped[str | None] = mapped_column(String, nullable=True, index=True)
    release_track_id: Mapped[str | None] = mapped_column(String, nullable=True)
    # A Discovery request (neither target set): the track's recording MBID, if it has one, and
    # its normalised artist + title (`same_track.match_key`). Every Playlist row of the
    # same track (`same_track.same_track`) shows the request.
    recording_id: Mapped[str | None] = mapped_column(String, nullable=True, index=True)
    match_key: Mapped[str | None] = mapped_column(String, nullable=True, index=True)
    # A YouTube video the user pasted on the Downloader page (its watch URL; no other target).
    video_url: Mapped[str | None] = mapped_column(String, nullable=True, index=True)
    # "requested", "waiting" (for a pick), "arrived", "failed", "closed" (Accept or Reject) or
    # "cancelled".
    status: Mapped[str] = mapped_column(String)
    job_id: Mapped[str | None] = mapped_column(String, nullable=True)
    import_path: Mapped[str | None] = mapped_column(String, nullable=True, index=True)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime)
    updated_at: Mapped[datetime] = mapped_column(DateTime)
