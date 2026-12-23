"""The YouTube port: searching for videos and fetching one's audio. The real one is yt-dlp
(`ytdlp.py`); tests swap it for a fake (`set_youtube`)."""

import threading
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Protocol


@dataclass(frozen=True)
class YouTubeOption:
    """A video offered for a request (GLOSSARY "YouTube option")."""

    id: str
    title: str
    channel: str | None
    duration: float | None  # seconds
    thumbnail: str | None  # URL
    url: str  # where to watch it
    music: bool  # found on YouTube Music

    def to_json(self) -> dict:
        return asdict(self)


class YouTubeFailed(Exception):
    """A search or fetch didn't work out; the message is for the user."""


class YouTube(Protocol):
    """Both operations take the user's YouTube cookies file (Netscape format), or None without
    one: signed in, YouTube lets age-restricted videos through and asks fewer bot checks."""

    async def search(
        self, query: str, count: int, *, music: bool, cookies: Path | None
    ) -> list[YouTubeOption]:
        """Up to `count` videos for `query`, best first: from YouTube Music when `music`, else
        from plain YouTube."""
        ...

    async def fetch(
        self, url: str, folder: Path, *, cookies: Path | None, stop: threading.Event
    ) -> Path:
        """Download the video's best audio-only stream into `folder`, as it comes (no
        transcoding); returns the file. Raises `YouTubeFailed`, also once `stop` is set (the
        request was cancelled): the download stops as soon as it can, leaving what arrived in
        `folder` for the caller to remove."""
        ...


_youtube: YouTube | None = None


def set_youtube(youtube: YouTube | None) -> None:
    """Use `youtube` from now on; None goes back to yt-dlp."""
    global _youtube
    _youtube = youtube


def youtube() -> YouTube:
    if _youtube is not None:
        return _youtube
    from bears.modules.downloader.ytdlp import YtDlp

    return YtDlp()
