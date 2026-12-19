from datetime import UTC, datetime

from sqlalchemy import DateTime, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from bears.core.models import Base
from bears.modules.importer.status import IncomingStatus


class PendingImport(Base):
    """A file sitting in the import folder, somewhere between "the watcher noticed it" and
    "the user accepted or rejected it". Owned by the importer module; no other module touches
    this table."""

    __tablename__ = "pending_imports"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    source_path: Mapped[str] = mapped_column(String, index=True)
    status: Mapped[str] = mapped_column(String, default=IncomingStatus.SCANNING)
    candidates_json: Mapped[str] = mapped_column(Text, default="[]")
    # The `id` of the Candidate Accept used (None without one).
    chosen_candidate_id: Mapped[str | None] = mapped_column(String, nullable=True)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    # The matching step running right now ("fingerprinting", "acoustid_lookup", ...), so the
    # review page can show progress as text. None once matching finishes or errors.
    matching_step: Mapped[str | None] = mapped_column(String, nullable=True)
    # Where Reject moved the file (inside the import folder's rejected area); None otherwise.
    rejected_path: Mapped[str | None] = mapped_column(String, nullable=True)
    # What Accept wrote and where: the final tags (core.tags.TrackTags field names, as JSON) and
    # the library path the file was moved to. None for unaccepted rows and for rows accepted
    # before this was recorded ("details not recorded").
    final_tags_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    library_path: Mapped[str | None] = mapped_column(String, nullable=True)
    # When the Incoming track was last accepted or rejected; drives the Recently handled list.
    # None for rows still in flight and for rows handled before this was recorded.
    handled_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    # Where the Chosen cover came from ("itunes", "embedded", "folder", ...); the image itself is
    # in Bears' data folder (importer.chosen_cover). None when there is no Chosen cover.
    chosen_cover_source: Mapped[str | None] = mapped_column(String, nullable=True)
    # The link the Chosen cover was downloaded from; None for an embedded, folder or uploaded one.
    chosen_cover_url: Mapped[str | None] = mapped_column(String, nullable=True)
    # The Download request (`bears.core.library.download_requests`) this file answers, linked by
    # the watcher when it noticed the file; None for an ordinary Incoming track.
    download_request_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=lambda: datetime.now(UTC))
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=lambda: datetime.now(UTC), onupdate=lambda: datetime.now(UTC)
    )
