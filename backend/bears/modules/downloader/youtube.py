"""The YouTube step: a request that reaches YouTube waits for the user to Pick.

On reaching YouTube the request searches YouTube Music, tops the options up from plain YouTube
(without the same video twice), stores them and becomes Waiting for a pick, holding no slot. The
user's Pick (one of the options or a pasted link, `pick`) stores the video as the request's
current attempt and queues the request again; with a slot, this step fetches the video's audio
and hands it on, unchecked. A fetch that fails puts the request back to waiting, the error shown.
YouTube never runs out on its own.

A pasted link's request (`pasted.py`) arrives with its video already picked and is never
searched; its fetched file is renamed `Artist - Title.<ext>` (`video_names.file_name`). The links
the Downloader page's box takes are told apart by `pasted_link`."""

import asyncio
import logging
import re
import threading
from contextlib import suppress
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from bears.core.library import download_requests
from bears.modules.downloader import clock, delivery, store, user_settings
from bears.modules.downloader.models import DOWNLOADING, SEARCHING, WAITING_FOR_PICK
from bears.modules.downloader.search_text import search_text
from bears.modules.downloader.steps import Cancelled, Downloaded, Waiting, check_cancelled
from bears.modules.downloader.store import Target
from bears.modules.downloader.video_names import file_name
from bears.modules.downloader.youtube_port import Fetched, YouTubeFailed, YouTubeOption, youtube

log = logging.getLogger(__name__)

SOURCE = "youtube"

# How often a running fetch checks whether its request was cancelled.
_POLL_S = 1.0
_SEARCH_FAILED = "Couldn't search YouTube just now. Paste a link to a video instead."
_VIDEO_ID = re.compile(r"[A-Za-z0-9_-]{11}")
_HOSTS = {"youtube.com", "www.youtube.com", "m.youtube.com", "music.youtube.com"}


def video_url(text: str) -> str | None:
    """The watch URL of a pasted YouTube link (`youtube.com`, `youtu.be`, `music.youtube.com`:
    a watch page, a short or an embed), or None when it isn't a link to a YouTube video."""
    parts = urlsplit(text.strip())
    if parts.scheme not in ("http", "https"):
        return None
    host = (parts.hostname or "").lower()
    video_id = None
    if host == "youtu.be":
        video_id = parts.path.strip("/").split("/")[0]
    elif host in _HOSTS:
        if parts.path == "/watch":
            video_id = (parse_qs(parts.query).get("v") or [""])[0]
        elif match := re.fullmatch(r"/(?:shorts|embed|live)/([^/]+)/?", parts.path):
            video_id = match.group(1)
    if not video_id or not _VIDEO_ID.fullmatch(video_id):
        return None
    return watch_url(video_id)


def watch_url(video_id: str) -> str:
    return f"https://www.youtube.com/watch?v={video_id}"


@dataclass(frozen=True)
class PastedVideo:
    url: str  # its watch URL


@dataclass(frozen=True)
class PastedPlaylist:
    url: str  # its playlist page on youtube.com


_MIX = "That's a YouTube Mix, not a playlist. Paste a link to one video or a playlist."
_NOT_YOUTUBE = "That isn't a link to a YouTube video or playlist."
_LIST_ID = re.compile(r"[A-Za-z0-9_-]+")


def pasted_link(text: str) -> PastedVideo | PastedPlaylist:
    """What a link pasted on the Downloader page is: a video (whatever `video_url` accepts, also
    with a `list=` beside it: just that video), or a playlist (`/playlist?list=…`, a YouTube Music
    album too). Raises `BadLink` for a Mix (a `list=RD…` with no video) and anything else."""
    if (url := video_url(text)) is not None:
        return PastedVideo(url)
    parts = urlsplit(text.strip())
    host = (parts.hostname or "").lower()
    list_id = (parse_qs(parts.query).get("list") or [""])[0]
    if parts.scheme in ("http", "https") and host in _HOSTS and _LIST_ID.fullmatch(list_id):
        if list_id.startswith("RD"):
            raise BadLink(_MIX)
        if parts.path in ("/playlist", "/watch"):
            return PastedPlaylist(f"https://www.youtube.com/playlist?list={list_id}")
    raise BadLink(_NOT_YOUTUBE)


async def _search(target: Target) -> tuple[list[dict], str | None]:
    """The options for `target` (YouTube Music first, then plain YouTube), and the error to show
    when searching didn't work."""
    query = search_text(target)  # cleaned as for Soulseek
    port = youtube()
    count = await user_settings.youtube_option_count()
    cookies = user_settings.cookies_file()
    found: list[YouTubeOption] = []
    try:
        found = await port.search(query, count, music=True, cookies=cookies)
        if len(found) < count:
            seen = {o.id for o in found}
            for option in await port.search(query, count, music=False, cookies=cookies):
                if option.id not in seen and len(found) < count:
                    found.append(option)
                    seen.add(option.id)
    except Exception:
        log.exception("YouTube search for %r failed", query)
        if not found:
            return [], _SEARCH_FAILED
    return [o.to_json() for o in found[:count]], None


async def _wait(target: Target, **values) -> Waiting:
    if not await store.update_request(
        target.id,
        state=WAITING_FOR_PICK,
        current_attempt_id=None,
        progress=None,
        speed=None,
        **values,
    ):
        raise Cancelled
    await download_requests.record_waiting(target.download_request_id)
    return Waiting()


async def _fetching(target: Target, attempt, folder: Path) -> Fetched:
    """Fetch the picked video into `folder`, checking for cancellation meanwhile. A cancel (or
    the supervisor stopping) tells the port to stop and waits until it has; a cancel then
    raises `Cancelled`."""
    stop = threading.Event()
    fetch = asyncio.ensure_future(
        youtube().fetch(attempt.file, folder, cookies=user_settings.cookies_file(), stop=stop)
    )
    try:
        while not fetch.done():
            await check_cancelled(target)
            poll = asyncio.ensure_future(clock.sleep(_POLL_S))
            try:
                await asyncio.wait({fetch, poll}, return_when=asyncio.FIRST_COMPLETED)
            finally:
                poll.cancel()
        return fetch.result()
    finally:
        if not fetch.done():
            stop.set()
            with suppress(Exception):  # it was told to stop: whatever it raises, it's over
                await fetch


async def _fetch(target: Target, attempt) -> Downloaded | Waiting:
    await store.update_request(target.id, state=DOWNLOADING, progress=None, speed=None)
    folder = delivery.attempt_folder(target.id, attempt.id)
    try:
        fetched = await _fetching(target, attempt, folder)
    except Cancelled:
        delivery.remove_attempt_folder(folder)
        raise
    except Exception as exc:
        message = str(exc) if isinstance(exc, YouTubeFailed) else None  # exc-text-ok: for the user
        if message is None:
            log.exception("YouTube download of %s failed", attempt.file)
        else:
            log.warning("YouTube download of %s failed: %s", attempt.file, message)
        delivery.remove_attempt_folder(folder)
        error = message or "The download from YouTube didn't work out."
        await store.update_attempt(attempt.id, outcome=error)
        await check_cancelled(target)
        # A pasted link's request has no videos to pick from: only the paste box.
        again = "Paste another link." if target.pasted else "Pick another or paste a link."
        return await _wait(target, error=f"{error} {again}")
    path = fetched.path
    if target.pasted:
        # Named after its song, for the importer to search on (yt-dlp names it by the video id).
        path = path.rename(delivery.free_path(path.parent, file_name(fetched.video, path.suffix)))
    await store.update_attempt(attempt.id, outcome="downloaded")
    return Downloaded(path, picked=True)


async def run(target: Target) -> Downloaded | Waiting:
    """Fetch the picked video, or (not picked yet) offer the options and wait for a Pick."""
    attempt = await store.current_attempt(target.id)
    if attempt is not None and attempt.source == SOURCE:
        return await _fetch(target, attempt)
    row = await store.get(target.id)
    if target.pasted or (row is not None and row.youtube_options is not None):
        # Offered before (a restart): not searched again; a pasted link's is never searched.
        return await _wait(target)
    await store.update_request(target.id, state=SEARCHING, progress=None, speed=None)
    options, error = await _search(target)
    await check_cancelled(target)
    return await _wait(target, youtube_options=options, error=error)


class NotWaiting(Exception):
    pass


class BadLink(ValueError):
    """Not a link to a YouTube video (or playlist); the message is for the user."""


async def pick(row_id: int, *, option_id: str | None = None, url: str | None = None) -> None:
    """The user's Pick for a request waiting for one: one of its options, or a pasted link. The
    request is queued again, to fetch it when a slot frees."""
    row = await store.get(row_id)
    if row is None or row.state != WAITING_FOR_PICK:
        raise NotWaiting(row_id)
    option = None
    if option_id is not None:
        option = next((o for o in row.youtube_options or [] if o["id"] == option_id), None)
        if option is None:
            raise BadLink("That video isn't offered for this track any more.")
        chosen = option["url"]
    else:
        chosen = video_url(url or "")
        if chosen is None:
            raise BadLink("That isn't a link to a YouTube video.")
    # Only the first of two quick picks gets through: the other finds it no longer waiting.
    if not await store.pick_attempt(
        row_id, source=SOURCE, file=chosen, peer=option["channel"] if option else None
    ):
        raise NotWaiting(row_id)
    await download_requests.record_resumed(row.download_request_id)
