"""The downloader's own tables: one row per Download request it admitted, one per attempt at a
file ("what was tried"), one per Unverified download. Times are naive UTC."""

from datetime import datetime

from sqlalchemy import JSON, BigInteger, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from bears.core.models import Base

# States (spec "Downloader data"): admitted and waiting for a slot; running on a source; and done.
QUEUED = "queued"
SEARCHING = "searching"
QUEUED_REMOTE = "queued-remote"  # in the peer's upload queue
DOWNLOADING = "downloading"
VERIFYING = "verifying"
WAITING_FOR_PICK = "waiting-for-pick"  # reached YouTube; holds no slot
# Every source ran out with Unverified downloads left: waits (holding no slot) until the user Lets
# one through or Discards them all (then it fails with `error`, the sources' reasons).
RAN_OUT = "ran-out"
SENT = "sent"  # moved into the import folder (record_arrival)
FAILED = "failed"
CANCELLED = "cancelled"

RUNNING = (SEARCHING, QUEUED_REMOTE, DOWNLOADING, VERIFYING)
# Waiting for the user: never started by the supervisor.
WAITING = (WAITING_FOR_PICK, RAN_OUT)
FINISHED = (SENT, FAILED, CANCELLED)

# Where a request came from, read off its core Download request.
REDOWNLOAD, MISSING_TRACK, DISCOVERY = "redownload", "missing", "discovery"
# A YouTube link pasted on the Downloader page: admitted with its video already picked, it only
# ever runs the YouTube step, whatever the source order.
PASTED = "pasted"

# What an ended Soulseek attempt counts as (GLOSSARY.md "Soulseek try"): a try (a slow failure,
# or a file that didn't pan out once it was there), a peer that didn't answer in time (asked once
# more at the end), or another ask that used no try.
SOULSEEK_TRY = "try"
NO_ANSWER = "no-answer"
ASKED = "asked"


class DownloaderRequest(Base):
    """A Download request (`bears.core.library.download_requests`) as the downloader runs it."""

    __tablename__ = "downloader_requests"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    # The core Download request this fulfils.
    download_request_id: Mapped[int] = mapped_column(Integer, unique=True)
    # The search text, from the `download.request` job's payload.
    artist: Mapped[str] = mapped_column(String)
    title: Mapped[str] = mapped_column(String)
    album: Mapped[str | None] = mapped_column(String, nullable=True)
    duration: Mapped[float | None] = mapped_column(Float, nullable=True)  # seconds
    recording_id: Mapped[str | None] = mapped_column(String, nullable=True)
    # REDOWNLOAD, MISSING_TRACK, DISCOVERY or PASTED; a Missing track keeps its album's key, for
    # preferring the peer an earlier track of the same album came from.
    origin: Mapped[str] = mapped_column(String)
    album_key: Mapped[str | None] = mapped_column(String, nullable=True, index=True)
    state: Mapped[str] = mapped_column(String, index=True)
    # Which Download source (index into the source order) the request is on.
    source_index: Mapped[int] = mapped_column(Integer, default=0)
    # The attempt running now (a `downloader_attempts` row), and how far it got.
    current_attempt_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    bytes_done: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    progress: Mapped[float | None] = mapped_column(Float, nullable=True)  # 0..1
    speed: Mapped[float | None] = mapped_column(Float, nullable=True)  # bytes/second
    # When the current attempt last moved (bytes arrived, or it started): for the stuck timeout.
    progressed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    # The YouTube options offered while Waiting for a pick (a list of objects).
    youtube_options: Mapped[list | None] = mapped_column(JSON, nullable=True)
    # Why it failed, in words the user reads.
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime)
    updated_at: Mapped[datetime] = mapped_column(DateTime)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True, index=True)


class DownloaderAttempt(Base):
    """One file tried for a request: a Soulseek file from a peer, or a YouTube video."""

    __tablename__ = "downloader_attempts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    request_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("downloader_requests.id", ondelete="CASCADE"), index=True
    )
    source: Mapped[str] = mapped_column(String)  # "soulseek" | "youtube"
    peer: Mapped[str | None] = mapped_column(String, nullable=True)
    # The peer's full path of the file (Soulseek), or the video's URL (YouTube).
    file: Mapped[str] = mapped_column(String)
    size: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    quality: Mapped[str | None] = mapped_column(String, nullable=True)  # e.g. "FLAC 16-bit"
    # slskd's transfer id, and the folder (inside the downloads folder) the file finishes in.
    transfer_id: Mapped[str | None] = mapped_column(String, nullable=True)
    folder: Mapped[str | None] = mapped_column(String, nullable=True)
    # How it ended, in words the user reads; None while it runs.
    outcome: Mapped[str | None] = mapped_column(Text, nullable=True)
    # What the ended Soulseek attempt counts as (`SOULSEEK_TRY`, `NO_ANSWER` or `ASKED`), for the
    # request's limits; None while it runs, and for YouTube.
    outcome_kind: Mapped[str | None] = mapped_column(String, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime)


class UnverifiedDownload(Base):
    """A downloaded file Verification didn't confirm, waiting for Let through or Discard."""

    __tablename__ = "downloader_unverified"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    request_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("downloader_requests.id", ondelete="CASCADE"), index=True
    )
    attempt_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    path: Mapped[str] = mapped_column(String)  # in the downloads folder
    file_name: Mapped[str] = mapped_column(String)
    quality: Mapped[str | None] = mapped_column(String, nullable=True)
    peer: Mapped[str | None] = mapped_column(String, nullable=True)
    reason: Mapped[str] = mapped_column(String)  # "another-recording" | "unknown"
    # What AcoustID heard ("Artist – Title"), for another recording.
    heard_as: Mapped[str | None] = mapped_column(String, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime)
