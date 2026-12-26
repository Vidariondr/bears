"""Keeping an Incoming album's state safe while Accept album runs.

`IncomingAlbum.state_json` is one JSON object written whole, so two writers would lose each
other's changes. Two things stop that:

- the row is versioned (`IncomingAlbum.updated_at` is its SQLAlchemy version column): a write
  based on a stale read fails (`commit` turns that into `AlbumActionRefused`), which also makes
  starting Accept album atomic, so two quick Accepts queue one job;
- while Accept album runs, every action that changes the album is refused
  (`refuse_while_accepting`), and the job re-reads the state before each write (`update_accept`).

`AcceptState` is the `accept` key: Accept album's plan and progress."""

from typing import Any, Literal

from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm.exc import StaleDataError

from bears.modules.importer.models import IncomingAlbum

ACCEPTING = "Accept album is adding these files: wait until it has finished."
CHANGED = "This Incoming album changed meanwhile. Reload the page and try again."
_WRITE_ATTEMPTS = 3


class AlbumActionRefused(Exception):
    """The Incoming album can't do that now. The message is for the user."""


class PlanStep(BaseModel):
    """One member Accept album puts in: its library path, the tags it writes and the fields it
    clears; `replace`: the user said Replace anyway for the library track at `path`."""

    member_id: str
    path: str
    tags: dict[str, Any]
    clear: list[str]
    replace: bool = False


class AcceptState(BaseModel):
    """State `accept`. `done` of `total` members are in; `scanned`: how many were in when
    Navidrome was last asked to rescan (so a run interrupted before its rescan still asks)."""

    status: Literal["running", "failed", "done"]
    done: int
    total: int
    error: str | None = None
    warnings: list[str] = []
    album: str | None = None
    candidate: dict[str, Any] = {}
    cover: dict[str, Any] | None = None  # None: an older plan, the cover per file
    member_ids: list[str] = []
    plan: list[PlanStep] = []
    at: str
    scanned: int = 0

    @classmethod
    def of(cls, album: IncomingAlbum) -> "AcceptState | None":
        accept = album.state.get("accept")
        return cls.model_validate(accept) if accept is not None else None

    def store(self, album: IncomingAlbum) -> None:
        album.set_state(accept=self.model_dump())


def accepting(album: IncomingAlbum) -> bool:
    accept = album.state.get("accept")
    return accept is not None and accept.get("status") == "running"


def refuse_while_accepting(album: IncomingAlbum) -> None:
    """Raises `AlbumActionRefused` while Accept album runs: its plan is fixed."""
    if accepting(album):
        raise AlbumActionRefused(ACCEPTING)


async def commit(session: AsyncSession, refused: str = CHANGED) -> None:
    """Commit a change to an Incoming album; `AlbumActionRefused(refused)` when another writer
    changed it since it was read."""
    try:
        await session.commit()
    except StaleDataError:
        await session.rollback()
        raise AlbumActionRefused(refused) from None


async def update_accept(session: AsyncSession, album: IncomingAlbum, **changes: Any) -> None:
    """The job's write: re-read the album, change these fields of its `accept`, commit; read and
    write again if someone else wrote in between."""
    for attempt in range(_WRITE_ATTEMPTS):
        await session.refresh(album)
        accept = AcceptState.of(album)
        if accept is None:
            return
        accept.model_copy(update=changes).store(album)
        try:
            await session.commit()
            return
        except StaleDataError:
            await session.rollback()
            if attempt == _WRITE_ATTEMPTS - 1:
                raise
