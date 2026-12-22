from datetime import datetime

from sqlalchemy import BigInteger, Boolean, DateTime, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from bears.core.models import Base


class DiscoveryPlaylist(Base):
    """A Playlist (GLOSSARY.md) ListenBrainz made for the user, stored once when a check first
    sees it and kept until the user deletes it: ListenBrainz itself keeps only a few editions."""

    __tablename__ = "discovery_playlists"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    # The ListenBrainz playlist MBID (the end of its `identifier`).
    mbid: Mapped[str] = mapped_column(String, unique=True)
    # The Playlist series: "weekly-exploration", "weekly-jams" or "daily-jams"
    # (ListenBrainz's `source_patch`).
    series: Mapped[str] = mapped_column(String, index=True)
    # When ListenBrainz made it (its `date`), in UTC.
    date: Mapped[datetime] = mapped_column(DateTime)
    # Whether the user has opened it; an unopened one shows "New".
    opened: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime)


class DiscoveryPlaylistTrack(Base):
    """One track of a stored Playlist, as ListenBrainz listed it."""

    __tablename__ = "discovery_playlist_tracks"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    playlist_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("discovery_playlists.id", ondelete="CASCADE"), index=True
    )
    # 0-based place in the Playlist.
    position: Mapped[int] = mapped_column(Integer)
    title: Mapped[str] = mapped_column(String)
    # The artist credit as one string (ListenBrainz's `creator`, e.g. "Ben Böhmer feat. Lykke Li").
    artist: Mapped[str] = mapped_column(String)
    album: Mapped[str | None] = mapped_column(String, nullable=True)
    # Seconds.
    duration: Mapped[int | None] = mapped_column(Integer, nullable=True)
    recording_mbid: Mapped[str | None] = mapped_column(String, nullable=True, index=True)
    # The cover: a Cover Art Archive image of this release.
    caa_release_mbid: Mapped[str | None] = mapped_column(String, nullable=True)
    caa_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)


class DeletedDiscoveryPlaylist(Base):
    """A Playlist the user deleted, remembered by its MBID so a later check doesn't store it
    again while ListenBrainz still lists it."""

    __tablename__ = "discovery_deleted_playlists"

    mbid: Mapped[str] = mapped_column(String, primary_key=True)
    deleted_at: Mapped[datetime] = mapped_column(DateTime)
