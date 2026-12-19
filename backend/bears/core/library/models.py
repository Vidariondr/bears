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

    # Every TrackTags field; the two artist lists as JSON arrays (NULL: the file has none).
    title: Mapped[str | None] = mapped_column(String, nullable=True)
    artist: Mapped[str | None] = mapped_column(String, nullable=True)
    album: Mapped[str | None] = mapped_column(String, nullable=True)
    album_artist: Mapped[str | None] = mapped_column(String, nullable=True)
    track: Mapped[int | None] = mapped_column(Integer, nullable=True)
    disc: Mapped[int | None] = mapped_column(Integer, nullable=True)
    year: Mapped[int | None] = mapped_column(Integer, nullable=True)
    musicbrainz_trackid: Mapped[str | None] = mapped_column(String, nullable=True)
    musicbrainz_releasetrackid: Mapped[str | None] = mapped_column(String, nullable=True)
    musicbrainz_albumid: Mapped[str | None] = mapped_column(String, nullable=True)
    artists: Mapped[str | None] = mapped_column(Text, nullable=True)
    album_artists: Mapped[str | None] = mapped_column(Text, nullable=True)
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


class LibraryReleaseTracklist(Base):
    """A linked Release's tracklist, fetched the first time the album is opened and kept until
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
