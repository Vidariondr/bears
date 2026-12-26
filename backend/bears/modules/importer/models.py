import json
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import DateTime, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from bears.core.models import Base
from bears.modules.importer.folder_albums import MIN_MEMBERS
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
    # The Incoming album (`IncomingAlbum`) this Incoming track is a member of; None for a single
    # Incoming track. Kept after Accept or Reject, so a handled member still names its album.
    incoming_album_id: Mapped[str | None] = mapped_column(String, nullable=True, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=lambda: datetime.now(UTC))
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=lambda: datetime.now(UTC), onupdate=lambda: datetime.now(UTC)
    )


class IncomingAlbum(Base):
    """Several Incoming tracks reviewed and accepted together (GLOSSARY.md "Incoming album").
    Its members are the `PendingImport` rows whose `incoming_album_id` names it; it is shown
    as an album only while at least two of them are still in flight.

    `folder` is the album folder in the import folder the watcher grouped it by
    (`folder_albums.group_by_folder`), absolute; None for one grouped by hand.

    `state_json` holds the user's choices on it as one JSON object, so a ticket that adds a
    choice adds a key instead of a migration. Read it with `state`, change it with
    `set_state`; every key is optional and a missing one means "not chosen". The keys in use
    are listed in the importer's README ("Incoming albums").

    `updated_at` is also the row's version (SQLAlchemy's version column): a write made from a
    stale read raises `StaleDataError` instead of overwriting another writer's state
    (`album_state`)."""

    __tablename__ = "incoming_albums"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    folder: Mapped[str | None] = mapped_column(String, nullable=True, index=True)
    state_json: Mapped[str] = mapped_column(Text, default="{}")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=lambda: datetime.now(UTC))
    updated_at: Mapped[datetime] = mapped_column(DateTime)

    __mapper_args__ = {
        "version_id_col": updated_at,
        "version_id_generator": lambda _: datetime.now(UTC),
    }

    def shown_with(self, in_flight: int) -> bool:
        """Whether it is an Incoming album on the page with this many members in flight: at
        least `MIN_MEMBERS`, or any while an Accept album of it hasn't finished (its files go in
        one by one, and the rest of a failed one wait for Try again)."""
        accept = self.state.get("accept")
        if accept is not None and accept.get("status") != "done":
            return in_flight >= 1
        return in_flight >= MIN_MEMBERS

    @property
    def state(self) -> dict[str, Any]:
        return json.loads(self.state_json or "{}")

    def set_state(self, **changes: Any) -> None:
        """Merge `changes` into the state; a value of None removes its key."""
        state = self.state
        for key, value in changes.items():
            if value is None:
                state.pop(key, None)
            else:
                state[key] = value
        self.state_json = json.dumps(state)
