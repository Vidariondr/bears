"""The Soulseek step: try the files the search found (`soulseek_search`), one transfer at a time,
until one finishes and Verification confirms it (`verification`).

An attempt that doesn't work out is recorded with its outcome ("What was tried") and the next
file is tried. Only a Soulseek try uses up one of the request's `TRY_LIMIT`: no bytes for the
stuck timeout (queued at the peer or mid-transfer), a finished file Verification didn't confirm
(it waits as an Unverified download), or one that isn't where slskd finished it. A peer that
isn't online, didn't answer in time or can't be reached, a transfer the peer turns down or that
breaks off: those are quick, and use no try. Every attempt counts toward `ASK_LIMIT` files asked.
Soulseek runs out at either limit, or when no file is left. A peer that didn't answer in time is
held back, not dropped: once every other file was asked, it's asked once more (`_held_back`).
Both counts are read off the request's attempt rows (`outcome_kind`), so a restart keeps them.
Each attempt gets the full stuck timeout. Files tried by an earlier request for the same target
(Try again, which starts both counts afresh) are skipped. Soulseek also runs out at once when
slskd isn't set up (no `BEARS_SLSKD_URL`): the request moves on to the next source.

slskd trouble (slskd can't be reached, doesn't answer in time, or isn't logged in to Soulseek),
while searching, asking for a file or following a transfer, is waited out
(`slskd.TroubleWait`: its server state checked every 5 s, for up to a minute), and the step then
carries on where it was, nothing counted against the peer. When slskd doesn't come back,
Soulseek is out of reach (`OUT_OF_REACH`): a transfer being followed is cancelled, its attempt
dropped (it isn't a try), and the request moves on to the next source.

Each attempt asks slskd to finish the file into a folder of its own inside the downloads folder
(`delivery.attempt_folder`), since slskd's transfer replies don't say where a finished file
went; the file is whatever lands in that folder. After a restart, the attempt that was running
is picked up where slskd has it (or asked for again when slskd forgot it). One stopped before
its transfer id was stored is picked up from what slskd already has (`resume_attempt`)."""

import logging
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path

import httpx

from bears.config import settings
from bears.core import http
from bears.modules.downloader import (
    clock,
    delivery,
    slskd,
    soulseek_search,
    store,
    user_settings,
    verification,
)
from bears.modules.downloader.models import (
    ASKED,
    DOWNLOADING,
    NO_ANSWER,
    QUEUED_REMOTE,
    SEARCHING,
    SOULSEEK_TRY,
    VERIFYING,
    DownloaderAttempt,
)
from bears.modules.downloader.soulseek_search import Candidate
from bears.modules.downloader.steps import Cancelled, Downloaded, RanOut, check_cancelled
from bears.modules.downloader.store import Target

log = logging.getLogger(__name__)

SOURCE = "soulseek"
# Soulseek tries per request, and files asked for per request (tries or not).
TRY_LIMIT = 5
ASK_LIMIT = 20
_POLL_S = 1.0

# Why Soulseek ran out before trying anything, in words the user reads; the Settings page's
# Downloader section says what's wrong with slskd.
NOT_SET_UP = "Soulseek isn't set up (see Settings)."
OUT_OF_REACH = "Couldn't reach Soulseek (see Settings)."

# What a finished transfer's state ends with, in words for "what was tried".
_FAILURES = {
    "Rejected": "turned down by the peer",
    "Cancelled": "cancelled outside Bears",
    "TimedOut": "timed out",
    "Errored": "the transfer broke off",
    "Aborted": "the transfer broke off",
}


class _Failed(Exception):
    """This attempt didn't work out; the message is its outcome, for "what was tried", and
    `kind` what it counts as (`SOULSEEK_TRY`, `NO_ANSWER` or `ASKED`)."""

    def __init__(self, outcome: str, kind: str = ASKED) -> None:
        super().__init__(outcome)
        self.kind = kind


class _Abandoned(_Failed):
    """The transfer got stuck and may still be running in slskd: it's cancelled there. A
    Soulseek try."""

    def __init__(self, outcome: str) -> None:
        super().__init__(outcome, SOULSEEK_TRY)


def _folder(attempt) -> Path:
    return settings.downloads_dir / attempt.folder


def _requested_at(transfer: dict) -> datetime:
    """When the transfer was asked for (slskd's timestamps vary in their fraction digits and
    zone, so they're read, not compared as text); the earliest time when it doesn't say."""
    try:
        when = datetime.fromisoformat(transfer.get("requestedAt") or "")
    except ValueError:
        return datetime.min.replace(tzinfo=UTC)
    return when if when.tzinfo else when.replace(tzinfo=UTC)


async def _take_open_transfer(attempt) -> str | None:
    """Watch the open transfer slskd holds from the attempt's peer of the attempt's file that no
    other attempt watches (the newest asked for, if several): its id, stored on the attempt;
    None when there's none. slskd's transfers don't say where they finish, so the peer and the
    file are all there is to go by."""
    found = [
        t
        for t in await slskd.peer_downloads(attempt.peer)
        if t.get("filename") == attempt.file
        and not t.get("removed")
        and not (t.get("state") or "").startswith("Completed")
    ]
    for transfer in sorted(found, key=_requested_at, reverse=True):
        if await store.watch_transfer(attempt.id, transfer["id"]):
            return transfer["id"]
    return None


async def _enqueue(attempt, trouble: slskd.TroubleWait) -> str:
    """Ask the peer for the file; the transfer id, stored on the attempt. slskd turning it down
    as already on its way (a transfer from before, still open) picks that transfer up instead,
    unless another attempt watches it. slskd trouble is waited out and the file asked for again
    (raises `slskd.OutOfReach` when slskd doesn't come back); turned down that way a second time
    right after slskd came back, it's the peer's failure, so the same file can't loop."""
    came_back = False
    while True:
        try:
            transfer = await slskd.enqueue_download(
                attempt.peer, attempt.file, attempt.size or 0, attempt.folder
            )
        except slskd.AlreadyInProgress as exc:
            taken = await _take_open_transfer(attempt)
            if taken is None:
                raise _Failed(f"the file is already downloading from {attempt.peer}") from exc
            return taken
        except slskd.SlskdTrouble as exc:
            if came_back:
                raise _Failed(f"{attempt.peer} isn't online") from exc
            await trouble.wait()
            came_back = True
            continue
        except slskd.PeerDidntAnswer as exc:
            raise _Failed(f"{attempt.peer} didn't answer in time", NO_ANSWER) from exc
        except slskd.PeerUnreachable as exc:
            raise _Failed(f"{attempt.peer} couldn't be reached") from exc
        except slskd.EnqueueFailed as exc:
            raise _Failed(f"{attempt.peer} isn't online") from exc
        trouble.over()
        await store.update_attempt(attempt.id, transfer_id=transfer["id"])
        return transfer["id"]


async def _take_or_enqueue(attempt, trouble: slskd.TroubleWait) -> str:
    """For an attempt picked up after a restart with no transfer id (a stop came between slskd
    taking the download and Bears storing its id): an open transfer of its file from the peer,
    else the peer asked again (which slskd, or the peer for a file it already sent, may turn
    down)."""
    return await _take_open_transfer(attempt) or await _enqueue(attempt, trouble)


async def _abandon(attempt, transfer_id: str | None) -> None:
    """Stop the transfer in slskd and remove whatever of it arrived."""
    if transfer_id:
        try:
            await slskd.cancel_transfer(attempt.peer, transfer_id)
        except Exception:  # it's abandoned either way
            log.warning("Couldn't cancel the slskd transfer %s", transfer_id, exc_info=True)
    delivery.remove_attempt_folder(_folder(attempt))


def _minutes(minutes: int) -> str:
    return "a minute" if minutes == 1 else f"{minutes} minutes"


async def run_attempt(target: Target, attempt) -> Path:
    """Download the attempt's file into its folder and return its path there."""
    return await _download(target, attempt, start=_enqueue)


async def resume_attempt(target: Target, attempt) -> Path:
    """`run_attempt` for the attempt that was running when Bears stopped. With no transfer id
    stored (a stop came between slskd taking the download and Bears storing its id), what slskd
    already has comes first: the file already in the attempt's folder, else an open transfer of
    it (`_take_or_enqueue`)."""
    if attempt.transfer_id is None:
        path = delivery.finished_file(_folder(attempt))
        if path is not None:
            return path
    return await _download(target, attempt, start=_take_or_enqueue)


async def _download(target: Target, attempt, start) -> Path:
    """Follow the attempt's transfer (`start(attempt)` gets one when none is stored) until its
    file is in the attempt's folder; its path there. Raises `_Failed` (the attempt's outcome) or
    `Cancelled` or `slskd.OutOfReach` (the transfer is then stopped). No bytes for the stuck
    timeout (counted from the attempt's start, or its pick-up after a restart) fails it. slskd
    trouble is waited out, and the transfer followed on once slskd is back; the stuck timeout
    doesn't run meanwhile."""
    transfer_id = attempt.transfer_id
    asked_again = False
    timeout = await user_settings.stuck_timeout_minutes()
    moved_at = clock.now()
    trouble = slskd.TroubleWait(lambda: check_cancelled(target))
    try:
        bytes_done = -1
        while True:
            await check_cancelled(target)
            try:
                if transfer_id is None:
                    transfer_id = await start(attempt, trouble)
                    moved_at = clock.now()
                transfer = await slskd.get_transfer(attempt.peer, transfer_id)
            except httpx.HTTPError as exc:
                log.warning(
                    "Download %s: slskd failed about %s: %s",
                    target.id, attempt.file, http.describe_error(exc),
                )  # fmt: skip
                paused = clock.now()
                await trouble.wait()
                moved_at += clock.now() - paused
                continue
            trouble.over()
            if transfer is None:
                # slskd forgot it (restarted): ask for the file again, once.
                if asked_again:
                    raise _Failed("the download went missing")
                asked_again = True
                transfer_id = await _enqueue(attempt, trouble)
                continue
            state = transfer.get("state") or ""
            if state.startswith("Completed"):
                if "Succeeded" in state:
                    folder = _folder(attempt)
                    path = delivery.finished_file(folder)
                    if path is None:
                        # The usual cause: slskd's downloads folder is another host folder.
                        raise _Failed(
                            f"slskd finished the file, but it isn't in {folder}: slskd's "
                            "downloads folder must be the same folder on the host as "
                            f"Bears' {settings.downloads_dir}",
                            SOULSEEK_TRY,
                        )
                    return path
                log.info("slskd transfer %s ended %s: %s", transfer_id, state,
                         transfer.get("exception"))  # fmt: skip
                why = next((t for k, t in _FAILURES.items() if k in state), "the transfer failed")
                raise _Failed(why)
            queued = "Queued" in state or state == "Requested"
            if queued:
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
                    if done > 0:
                        moved_at = clock.now()
                    bytes_done = done
                await store.update_request(target.id, **values)
            if clock.now() - moved_at >= timedelta(minutes=timeout):
                where = "waiting in the peer's queue" if queued else "no data arrived"
                raise _Abandoned(f"{where} for {_minutes(timeout)}")
            await clock.sleep(_POLL_S)
    except (Cancelled, _Abandoned, slskd.OutOfReach):
        await _abandon(attempt, transfer_id)
        raise
    except _Failed:
        delivery.remove_attempt_folder(_folder(attempt))
        raise


async def _try(target: Target, attempt, download=run_attempt) -> Path | None:
    """The attempt's file (`download`ed), once Verification confirms it; None when it didn't
    work out (its outcome is then stored). A file Verification doesn't confirm stays where it
    is, as an Unverified download (deleted instead when the request ended meanwhile). slskd out
    of reach (`slskd.OutOfReach`) says nothing about the file: the attempt is dropped, as if it
    was never made, and the error goes on."""
    try:
        path = await download(target, attempt)
    except _Failed as failed:
        await store.update_attempt(attempt.id, outcome=str(failed), outcome_kind=failed.kind)
        return None
    except slskd.OutOfReach:
        await store.drop_attempt(target.id, attempt.id)
        raise
    await store.update_request(target.id, state=VERIFYING)
    verdict = await verification.verify(target, path)
    if verdict.confirmed:
        return path
    kept = await store.add_unverified(
        target.id,
        attempt.id,
        verdict.outcome,
        outcome_kind=SOULSEEK_TRY,
        path=str(path),
        file_name=path.name,
        quality=attempt.quality,
        peer=attempt.peer,
        reason=verdict.reason,
        heard_as=verdict.heard_as,
    )
    if not kept:  # Let through or cancelled while it was being checked
        delivery.delete_download(path)
    return None


async def _mine(target: Target) -> list[DownloaderAttempt]:
    """The request's Soulseek attempts, in the order they were made."""
    return [a for a in await store.attempts(target.id) if a.source == SOURCE]


def _used_up(mine: list[DownloaderAttempt]) -> bool:
    """Whether the request has used up its Soulseek tries or its files asked."""
    tries = sum(a.outcome_kind == SOULSEEK_TRY for a in mine)
    return tries >= TRY_LIMIT or len(mine) >= ASK_LIMIT


def _held_back(mine: list[DownloaderAttempt]) -> list[DownloaderAttempt]:
    """The attempts whose peer didn't answer in time and whose file hasn't been asked for again
    yet, in the order they were made (the ranking's)."""
    asked: dict[tuple[str | None, str], int] = {}
    for a in mine:
        asked[(a.peer, a.file)] = asked.get((a.peer, a.file), 0) + 1
    return [a for a in mine if a.outcome_kind == NO_ANSWER and asked[(a.peer, a.file)] == 1]


def _other_files(count: int) -> str:
    return "1 other file" if count == 1 else f"{count} other files"


def _what_happened(attempt: DownloaderAttempt) -> str:
    """The attempt's outcome after its peer's name ("didn't answer in time"), for a message that
    names the peer already; an outcome that doesn't start with the peer as it is."""
    prefix = f"{attempt.peer} "
    return attempt.outcome.removeprefix(prefix) if attempt.outcome else ""


async def _ran_out(target: Target, nothing: str) -> RanOut:
    """Why Soulseek has run out for the request, from its attempts (`nothing` when it made
    none): the tries, and how many other files were asked for (none of them a try).
    A file asked for twice (held back, then asked again) is one."""
    made = [a for a in await _mine(target) if a.outcome]
    if not made:
        return RanOut(nothing)
    last = made[-1]
    if len({(a.peer, a.file) for a in made}) == 1:
        return RanOut(f"The Soulseek download from {last.peer} didn't work out: {last.outcome}.")
    tries = [a for a in made if a.outcome_kind == SOULSEEK_TRY]
    others = len({(a.peer, a.file) for a in made if a.outcome_kind != SOULSEEK_TRY})
    if not tries:
        return RanOut(
            f"None of the {others} files asked for on Soulseek came through; "
            f"the last, {last.peer}: {_what_happened(last)}."
        )
    last = tries[-1]
    if len(tries) == 1:
        said = f"The Soulseek download from {last.peer} didn't work out: {last.outcome}"
    else:
        said = (
            f"None of {len(tries)} Soulseek downloads worked out; "
            f"the last, from {last.peer}: {last.outcome}"
        )
    if others:
        said += f" (and {_other_files(others)} asked for)"
    return RanOut(f"{said}.")


@dataclass(frozen=True)
class _Wanted:
    """A file to ask a peer for: one the search found, or a held-back attempt's, asked again."""

    peer: str
    file: str
    size: int | None
    quality: str | None

    @classmethod
    def found(cls, candidate: Candidate) -> "_Wanted":
        return cls(candidate.peer, candidate.filename, candidate.size, candidate.quality)

    @classmethod
    def again(cls, attempt: DownloaderAttempt) -> "_Wanted":
        return cls(attempt.peer or "", attempt.file, attempt.size, attempt.quality)


async def _ask(target: Target, wanted: _Wanted) -> Downloaded | None:
    """One attempt at the peer's file; Downloaded when it worked out."""
    await check_cancelled(target)
    attempt = await store.add_attempt(
        target.id,
        source=SOURCE,
        peer=wanted.peer,
        file=wanted.file,
        size=wanted.size,
        quality=wanted.quality,
    )
    path = await _try(target, attempt)
    return Downloaded(path) if path is not None else None


async def _ask_each(target: Target, files: list[_Wanted]) -> Downloaded | None:
    """Ask for `files` in turn until one works out (Downloaded) or the request's limits are
    reached; None when none did."""
    for wanted in files:
        if _used_up(await _mine(target)):
            return None
        downloaded = await _ask(target, wanted)
        if downloaded is not None:
            return downloaded
    return None


async def try_candidates(target: Target, candidates: list[Candidate]) -> Downloaded | None:
    """Download the first of `candidates` that works, then ask each peer held back (it didn't
    answer in time) once more, until one works or the request's limits are reached; None when
    none did."""
    downloaded = await _ask_each(target, [_Wanted.found(c) for c in candidates])
    if downloaded is not None:
        return downloaded
    held = _held_back(await _mine(target))
    return await _ask_each(target, [_Wanted.again(a) for a in held])


async def run(target: Target) -> Downloaded | RanOut:
    """The Soulseek step for a request, from wherever it was (a running attempt is picked up).
    slskd trouble that outlasts its wait, anywhere in the step, ends it as out of reach."""
    if not settings.slskd_url:
        return RanOut(NOT_SET_UP)
    try:
        return await _run(target)
    except slskd.OutOfReach:
        log.warning("Download %s: Soulseek is out of reach, moving on", target.id)
        return RanOut(OUT_OF_REACH)


async def _run(target: Target) -> Downloaded | RanOut:
    running = await store.current_attempt(target.id)
    if running is not None and running.source == SOURCE:
        path = await _try(target, running, resume_attempt)
        if path is not None:
            return Downloaded(path)
    mine = await _mine(target)
    if _used_up(mine):
        return await _ran_out(target, "Nothing found on Soulseek.")
    before = await store.tried_before(target.download_request_id, SOURCE)
    tried = {(a.peer or "", a.file) for a in [*mine, *before]}
    await store.update_request(target.id, state=SEARCHING)
    found = await soulseek_search.find_candidates(
        target, tried, on_poll=lambda: check_cancelled(target)
    )
    # Never the same file twice for a target, whatever the search hands back.
    candidates = [c for c in found if (c.peer, c.filename) not in tried]
    downloaded = await try_candidates(target, candidates)
    if downloaded is not None:
        return downloaded
    nothing = "Nothing new found on Soulseek." if before else "Nothing found on Soulseek."
    return await _ran_out(target, nothing)
