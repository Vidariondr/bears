"""The real YouTube port: yt-dlp as a Python library, each call run off the event loop.

yt-dlp makes its own requests (not through `bears.core.http`), so tests swap this port out
(`youtube_port.set_youtube`) and it runs only under `pytest -m live`. Full YouTube support needs
yt-dlp-ejs and a JavaScript runtime (deno), which the image and the dev shell provide.

- Search: plain YouTube is yt-dlp's `ytsearchN:` key, read flat (one request). YouTube Music has
  no key, so it's the music.youtube.com search page's songs section; its flat entries carry only
  an id and title, so each video is read in full (about 3 seconds a video).
- A pasted video is read in full without downloading; a pasted playlist is read flat (one
  request: each entry's id, title and channel).
- Fetch: the best audio-only stream as it comes; Opus arrives in WebM and is remuxed into
  `.opus` (a copy, never a re-encode), AAC stays `.m4a`. No tags or covers are written: the
  importer does that.
- Cache: yt-dlp keeps YouTube's solved JS challenges in `<state folder>/cache/yt-dlp`. Its default
  (`~/.cache`) isn't writable in the image, where `HOME=/`, so it would solve them every call."""

import asyncio
import contextlib
import logging
import shutil
import tempfile
import threading
from collections.abc import Iterator
from pathlib import Path
from urllib.parse import quote_plus

from yt_dlp import YoutubeDL
from yt_dlp.utils import DownloadCancelled, DownloadError

from bears.config import settings
from bears.modules.downloader.youtube_port import (
    Fetched,
    Playlist,
    VideoDetails,
    YouTubeFailed,
    YouTubeOption,
)

log = logging.getLogger(__name__)

_QUIET = {"quiet": True, "no_warnings": True, "noprogress": True}

# Known yt-dlp errors, in words the user reads (the first that matches).
_FAILURES = (
    ("playlist does not exist", "This playlist is private or was removed."),
    ("confirm your age", "YouTube wants a sign-in for this video (it's age-restricted)."),
    ("Sign in to confirm you", "YouTube asked to confirm this isn't a bot. Try again later."),
    ("Private video", "This video is private."),
    ("unavailable", "This video isn't available."),
    ("not available in your country", "This video isn't available here."),
    ("Requested format is not available", "This video has no audio to download."),
)


_FETCH_FAILED = "The download from YouTube didn't work out."
_READ_FAILED = "YouTube didn't say what this video is. Try again later."
_PLAYLIST_FAILED = "YouTube didn't list this playlist's videos. Try again later."


def _failure(error: Exception, otherwise: str = _FETCH_FAILED) -> str:
    text = str(error)  # exc-text-ok: only matched against, never shown
    for needle, message in _FAILURES:
        if needle.lower() in text.lower():
            return message
    return otherwise


def _thumbnail(entry: dict, video_id: str) -> str:
    if entry.get("thumbnail"):
        return entry["thumbnail"]
    thumbnails = [t for t in entry.get("thumbnails") or [] if t.get("url")]
    if thumbnails:
        best = max(thumbnails, key=lambda t: (t.get("width") or 0) * (t.get("height") or 0))
        return best["url"]
    return f"https://i.ytimg.com/vi/{video_id}/hqdefault.jpg"


def _option(entry: dict, music: bool) -> YouTubeOption | None:
    video_id = entry.get("id")
    if not video_id or entry.get("ie_key") not in (None, "Youtube"):
        return None  # a channel, playlist or album, not a video
    # A YouTube Music song names its artists; its channel may be a label's or a fan's.
    artists = entry.get("artists") if music else None
    channel = ", ".join(artists) if artists else entry.get("channel") or entry.get("uploader")
    duration = entry.get("duration")
    return YouTubeOption(
        id=video_id,
        title=entry.get("title") or video_id,
        channel=channel,
        duration=float(duration) if duration is not None else None,
        thumbnail=_thumbnail(entry, video_id),
        url=f"https://www.youtube.com/watch?v={video_id}",
        music=music,
    )


@contextlib.contextmanager
def _youtube_dl(options: dict, cookies: Path | None) -> Iterator[YoutubeDL]:
    """yt-dlp with `options`, signed in with a copy of the cookies file when there is one: yt-dlp
    writes its cookie jar back to the file it was given, in place, which could leave the user's
    file half-written for a call running beside it. Every call caches in the state folder (read
    when called, not at import: tests move it)."""
    options = {**options, "cachedir": str(settings.state_dir / "cache" / "yt-dlp")}
    with tempfile.TemporaryDirectory(prefix="bears-cookies-") as folder:
        if cookies is not None:
            copy = Path(folder) / "cookies.txt"
            shutil.copyfile(cookies, copy)
            options = {**options, "cookiefile": str(copy)}
        with YoutubeDL(options) as ydl:  # type: ignore[arg-type]
            yield ydl


def _search(query: str, count: int, music: bool, cookies: Path | None) -> list[YouTubeOption]:
    url = (
        f"https://music.youtube.com/search?q={quote_plus(query)}#songs"
        if music
        else f"ytsearch{count}:{query}"
    )
    options = {**_QUIET, "playlistend": count, "skip_download": True, "ignoreerrors": True}
    if not music:
        options["extract_flat"] = "in_playlist"
    with _youtube_dl(options, cookies) as ydl:
        info = ydl.extract_info(url, download=False) or {}
    found = [_option(entry, music) for entry in info.get("entries") or [] if entry]
    return [o for o in found if o is not None][:count]


def _details(entry: dict) -> VideoDetails:
    """A video's details from yt-dlp's info (full, or a playlist's flat entry)."""
    video_id = entry.get("id") or ""
    artists = entry.get("artists")
    artist = ", ".join(artists) if artists else entry.get("artist")
    duration = entry.get("duration")
    return VideoDetails(
        id=video_id,
        title=entry.get("title") or video_id,
        channel=entry.get("channel") or entry.get("uploader"),
        duration=float(duration) if duration is not None else None,
        track=entry.get("track"),
        artist=artist,
    )


def _video(url: str, cookies: Path | None) -> VideoDetails:
    options = {**_QUIET, "noplaylist": True, "skip_download": True}
    try:
        with _youtube_dl(options, cookies) as ydl:
            info = ydl.extract_info(url, download=False) or {}
    except DownloadError as exc:
        log.warning("yt-dlp couldn't read %s: %s", url, exc)
        raise YouTubeFailed(_failure(exc, _READ_FAILED)) from exc
    if not info.get("id"):
        raise YouTubeFailed(_READ_FAILED)
    return _details(info)


def _playlist(url: str, cookies: Path | None) -> Playlist:
    options = {**_QUIET, "extract_flat": "in_playlist", "skip_download": True}
    try:
        with _youtube_dl(options, cookies) as ydl:
            info = ydl.extract_info(url, download=False) or {}
    except DownloadError as exc:
        log.warning("yt-dlp couldn't read the playlist %s: %s", url, exc)
        raise YouTubeFailed(_failure(exc, _PLAYLIST_FAILED)) from exc
    videos = [
        _details(entry)
        for entry in info.get("entries") or []
        if entry and entry.get("id") and entry.get("ie_key") in (None, "Youtube")
    ]
    return Playlist(title=info.get("title") or "this playlist", videos=videos)


def _fetch(url: str, folder: Path, cookies: Path | None, stop: threading.Event) -> Fetched:
    def stop_when_told(_status: dict) -> None:
        # yt-dlp calls its progress hooks as the download goes, and lets DownloadCancelled from
        # one out of extract_info.
        if stop.is_set():
            raise DownloadCancelled("stopped by Bears")

    folder.mkdir(parents=True, exist_ok=True)
    options = {
        **_QUIET,
        "format": "bestaudio",
        "noplaylist": True,
        "paths": {"home": str(folder)},
        "outtmpl": {"default": "%(id)s.%(ext)s"},
        "postprocessors": [{"key": "FFmpegVideoRemuxer", "preferedformat": "webm>opus"}],
        "progress_hooks": [stop_when_told],
    }
    try:
        with _youtube_dl(options, cookies) as ydl:
            info = ydl.extract_info(url, download=True) or {}
    except DownloadCancelled as exc:
        raise YouTubeFailed("The download was stopped.") from exc
    except DownloadError as exc:
        log.warning("yt-dlp couldn't download %s: %s", url, exc)
        raise YouTubeFailed(_failure(exc)) from exc
    downloads = info.get("requested_downloads") or []
    path = Path(downloads[0]["filepath"]) if downloads else None
    if path is None or not path.is_file():
        raise YouTubeFailed(_FETCH_FAILED)
    return Fetched(path, _details(info))


class YtDlp:
    async def search(
        self, query: str, count: int, *, music: bool, cookies: Path | None
    ) -> list[YouTubeOption]:
        return await asyncio.to_thread(_search, query, count, music, cookies)

    async def video(self, url: str, *, cookies: Path | None) -> VideoDetails:
        return await asyncio.to_thread(_video, url, cookies)

    async def playlist(self, url: str, *, cookies: Path | None) -> Playlist:
        return await asyncio.to_thread(_playlist, url, cookies)

    async def fetch(
        self, url: str, folder: Path, *, cookies: Path | None, stop: threading.Event
    ) -> Fetched:
        return await asyncio.to_thread(_fetch, url, folder, cookies, stop)
