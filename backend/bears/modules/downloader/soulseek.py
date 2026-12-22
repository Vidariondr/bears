"""The Soulseek step: try the files the search found (`soulseek_search`), one transfer at a time,
until one finishes.

Each attempt asks slskd to finish the file into a folder of its own inside the downloads folder
(`bears-<request>-<attempt>`), since slskd's transfer replies don't say where a finished file
went; the file is whatever lands in that folder. After a restart, the attempt that was running
is picked up where slskd has it (or asked for again when slskd forgot it).

Ticket 02 makes one attempt per request (`ATTEMPT_LIMIT`); moving on to the next file, the stuck
timeout and the attempt limit of 5 come with ticket 04."""

import logging
import shutil
from pathlib import Path

from bears.config import settings
from bears.modules.downloader import clock, slskd, soulseek_search, store
from bears.modules.downloader.models import DOWNLOADING, QUEUED_REMOTE, SEARCHING
from bears.modules.downloader.soulseek_search import Candidate
from bears.modules.downloader.steps import Cancelled, Downloaded, RanOut, check_cancelled
from bears.modules.downloader.store import Target

log = logging.getLogger(__name__)

SOURCE = "soulseek"
ATTEMPT_LIMIT = 1
_POLL_S = 1.0

# What a finished transfer's state ends with, in words for "what was tried".
_FAILURES = {
    "Rejected": "turned down by the peer",
    "Cancelled": "cancelled in slskd",
    "TimedOut": "timed out",
    "Errored": "the transfer broke off",
    "Aborted": "the transfer broke off",
}


class _Failed(Exception):
    """This attempt didn't work out; the message is its outcome, for "what was tried"."""


def _folder(attempt_id: int, row_id: int) -> Path:
    return settings.downloads_dir / f"bears-{row_id}-{attempt_id}"


def _remove_folder(folder: Path) -> None:
    if folder.parent == settings.downloads_dir and folder.is_dir():
        shutil.rmtree(folder, ignore_errors=True)


def _finished_file(folder: Path) -> Path | None:
    """The file slskd finished into `folder` (the only one; the biggest if there are more)."""
    if not folder.is_dir():
        return None
    files = [p for p in folder.iterdir() if p.is_file() and not p.name.startswith(".")]
    return max(files, key=lambda p: p.stat().st_size, default=None)


async def _enqueue(target: Target, attempt) -> str:
    try:
        transfer = await slskd.enqueue_download(
            attempt.peer, attempt.file, attempt.size or 0, attempt.folder
        )
    except slskd.EnqueueFailed as exc:
        raise _Failed(f"{attempt.peer} isn't online") from exc
    await store.update_attempt(attempt.id, transfer_id=transfer["id"])
    return transfer["id"]


async def _cancel(attempt, transfer_id: str | None) -> None:
    if transfer_id:
        try:
            await slskd.cancel_transfer(attempt.peer, transfer_id)
        except Exception:  # the request is cancelled either way
            log.warning("Couldn't cancel the slskd transfer %s", transfer_id, exc_info=True)
    _remove_folder(settings.downloads_dir / attempt.folder)


async def run_attempt(target: Target, attempt) -> Path:
    """Download the attempt's file into its folder and return its path there. Raises `_Failed`
    (the attempt's outcome) or `Cancelled` (the transfer is then stopped)."""
    transfer_id = attempt.transfer_id
    asked_again = False
    try:
        if transfer_id is None:
            transfer_id = await _enqueue(target, attempt)
        bytes_done = -1
        while True:
            await check_cancelled(target)
            transfer = await slskd.get_transfer(attempt.peer, transfer_id)
            if transfer is None:
                # slskd forgot it (restarted): ask for the file again, once.
                if asked_again:
                    raise _Failed("slskd lost the download")
                asked_again = True
                transfer_id = await _enqueue(target, attempt)
                continue
            state = transfer.get("state") or ""
            if state.startswith("Completed"):
                if "Succeeded" in state:
                    path = _finished_file(settings.downloads_dir / attempt.folder)
                    if path is None:
                        raise _Failed("the finished file wasn't in the downloads folder")
                    return path
                log.info("slskd transfer %s ended %s: %s", transfer_id, state,
                         transfer.get("exception"))  # fmt: skip
                why = next((t for k, t in _FAILURES.items() if k in state), "the transfer failed")
                raise _Failed(why)
            if "Queued" in state or state == "Requested":
                await store.update_request(target.id, state=QUEUED_REMOTE)
            else:
                done = int(transfer.get("bytesTransferred") or 0)
                size = int(transfer.get("size") or attempt.size or 0)
                values: dict = {
                    "state": DOWNLOADING,
                    "bytes_done": done,
                    "progress": done / size if size else None,
                    "speed": transfer.get("averageSpeed") or None,
                }
                if done != bytes_done:
                    values["progressed_at"] = store.now()
                    bytes_done = done
                await store.update_request(target.id, **values)
            await clock.sleep(_POLL_S)
    except Cancelled:
        await _cancel(attempt, transfer_id)
        raise
    except _Failed:
        _remove_folder(settings.downloads_dir / attempt.folder)
        raise


async def _try(target: Target, attempt) -> Path | str:
    """The attempt's file, or why it didn't work out (also stored as its outcome)."""
    try:
        return await run_attempt(target, attempt)
    except _Failed as failed:
        outcome = str(failed)
        await store.update_attempt(attempt.id, outcome=outcome)
        return outcome


async def try_candidates(
    target: Target, candidates: list[Candidate], limit: int
) -> Downloaded | RanOut:
    """Download the first of `candidates` that works, making at most `limit` attempts."""
    last_failure: tuple[str, str] | None = None
    for candidate in candidates[:limit]:
        await check_cancelled(target)
        attempt = await store.add_attempt(
            target.id,
            source=SOURCE,
            peer=candidate.peer,
            file=candidate.filename,
            size=candidate.size,
            quality=candidate.quality,
        )
        folder = _folder(attempt.id, target.id).name
        await store.update_attempt(attempt.id, folder=folder)
        attempt.folder = folder
        result = await _try(target, attempt)
        if isinstance(result, Path):
            return Downloaded(result)
        last_failure = (candidate.peer, result)
    if last_failure is None:
        return RanOut("Nothing found on Soulseek.")
    peer, why = last_failure
    return RanOut(f"The Soulseek download from {peer} didn't work out: {why}.")


async def run(target: Target) -> Downloaded | RanOut:
    """The Soulseek step for a request, from wherever it was (a running attempt is picked up)."""
    tried = [a for a in await store.attempts(target.id) if a.source == SOURCE]
    running = await store.current_attempt(target.id)
    if running is not None and running.source == SOURCE:
        result = await _try(target, running)
        if isinstance(result, Path):
            return Downloaded(result)
        if len(tried) >= ATTEMPT_LIMIT:
            return RanOut(f"The Soulseek download from {running.peer} didn't work out: {result}.")
    if len(tried) >= ATTEMPT_LIMIT:
        return RanOut("Nothing more to try on Soulseek.")
    await store.update_request(target.id, state=SEARCHING)
    candidates = await soulseek_search.find_candidates(
        target, {(a.peer or "", a.file) for a in tried}
    )
    return await try_candidates(target, candidates, ATTEMPT_LIMIT - len(tried))
