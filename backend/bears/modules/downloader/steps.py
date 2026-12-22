"""What a Download source's step hands back to the supervisor, and the cancellation check every
step makes between its calls."""

from dataclasses import dataclass
from pathlib import Path

from bears.core.library import download_requests
from bears.modules.downloader import store
from bears.modules.downloader.models import CANCELLED, FINISHED
from bears.modules.downloader.store import Target


@dataclass(frozen=True)
class Downloaded:
    """The file to send to the importer (in the downloads folder). `picked`: the user chose it
    (a YouTube Pick), so it goes straight to the importer, unchecked."""

    path: Path
    picked: bool = False


@dataclass(frozen=True)
class RanOut:
    """The source has nothing (more) to offer; `reason` in words the user reads."""

    reason: str


@dataclass(frozen=True)
class Waiting:
    """The request waits for the user (Waiting for a pick), holding no slot; their Pick queues
    it again on the same source."""


SourceResult = Downloaded | RanOut | Waiting


class Cancelled(Exception):
    """The request was cancelled (from the Downloader page, or its Library target went), or ended
    meanwhile another way (an Unverified download was let through): its step stops."""


async def check_cancelled(target: Target) -> None:
    """Raise `Cancelled` when the request was cancelled, or ended, meanwhile."""
    if await download_requests.is_cancelled(target.download_request_id):
        raise Cancelled
    row = await store.get(target.id)
    if row is None or row.state == CANCELLED or row.state in FINISHED:
        raise Cancelled
