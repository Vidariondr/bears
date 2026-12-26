"""Pasted links: a YouTube video or playlist link pasted on the Downloader page becomes Download
requests with their video already picked (`download_requests.request_pasted`), so they go
straight to the fetch, whatever the source order.

A video is read once before anything is made, for its artist, title and length
(`video_names.artist_and_title`). A playlist is read list-only and its counts go back to the
user to confirm (`paste`); then `download_playlist` makes one request per video, in playlist
order. A video that's already an open pasted request isn't requested again."""

from dataclasses import dataclass

from bears.core import db
from bears.core.jobs import JobQueue
from bears.core.library import download_requests
from bears.modules.downloader import store, supervisor, user_settings
from bears.modules.downloader.video_names import artist_and_title
from bears.modules.downloader.youtube import BadLink, PastedPlaylist, pasted_link, watch_url
from bears.modules.downloader.youtube_port import VideoDetails, youtube

ON_ITS_WAY = "That video is already on its way."
# What YouTube lists in place of a video it no longer shows.
_UNAVAILABLE_TITLES = {"[private video]", "[deleted video]"}


class OnItsWay(Exception):
    """The pasted video is already an open pasted request; `row_id` is its downloader row (None
    while it isn't admitted yet)."""

    def __init__(self, row_id: int | None) -> None:
        super().__init__(ON_ITS_WAY)
        self.row_id = row_id


class NothingToDownload(Exception):
    """A pasted playlist with no video left to download; the message is for the user."""


@dataclass(frozen=True)
class Confirmation:
    """What a pasted playlist would download, for the user to confirm."""

    title: str
    count: int  # the videos to download
    unavailable: int  # listed as private or deleted: skipped
    on_its_way: int  # already open pasted requests: skipped
    text: str  # the question, in words the user reads


def _videos(n: int) -> str:
    return f"{n} video" if n == 1 else f"{n} videos"


def _question(title: str, count: int, unavailable: int, on_its_way: int) -> str:
    skipped = []
    if unavailable:
        skipped.append(f"{unavailable} private or removed")
    if on_its_way:
        skipped.append(f"{on_its_way} already on its way")
    text = f"Download {_videos(count)} from “{title}”?"
    return f"{text} ({', '.join(skipped)}, skipped)" if skipped else text


@dataclass(frozen=True)
class _Read:
    title: str
    videos: list[VideoDetails]  # to download, in playlist order
    unavailable: int
    on_its_way: int


async def _on_its_way(urls: list[str]) -> dict[str, int]:
    """The videos among `urls` already on their way as pasted requests, with their Download
    requests' ids."""
    async with db.async_session() as session:
        return await download_requests.pasted_on_its_way(session, urls)


async def _read_playlist(link: PastedPlaylist) -> _Read:
    playlist = await youtube().playlist(link.url, cookies=user_settings.cookies_file())
    listed = [v for v in playlist.videos if v.title.strip().lower() not in _UNAVAILABLE_TITLES]
    already = await _on_its_way([watch_url(v.id) for v in listed])
    videos: list[VideoDetails] = []
    seen: set[str] = set()
    on_its_way = 0
    for video in listed:
        url = watch_url(video.id)
        if url in already:
            on_its_way += 1
        elif url not in seen:  # a video listed twice is downloaded once
            seen.add(url)
            videos.append(video)
    if not videos:
        raise NothingToDownload(
            f"There's nothing to download from “{playlist.title}”: "
            "its videos are private, removed or already on their way."
        )
    return _Read(playlist.title, videos, len(playlist.videos) - len(listed), on_its_way)


async def _request(queue: JobQueue, video: VideoDetails) -> None:
    artist, title = artist_and_title(video)
    async with db.async_session() as session:
        await download_requests.request_pasted(
            session,
            queue,
            artist=artist,
            title=title,
            duration=video.duration,
            video_url=watch_url(video.id),
        )


async def _refuse_on_its_way(url: str) -> None:
    already = await _on_its_way([url])
    if url in already:
        rows = await store.rows_for([already[url]])
        raise OnItsWay(rows.get(already[url]))


async def paste(text: str, queue: JobQueue) -> Confirmation | None:
    """A link pasted on the Downloader page: a video is read and requested (None); a playlist is
    read and its counts returned for the user to confirm (`download_playlist`). Raises `BadLink`,
    `OnItsWay`, `NothingToDownload`, or `YouTubeFailed` when YouTube can't read the link."""
    link = pasted_link(text)
    if isinstance(link, PastedPlaylist):
        read = await _read_playlist(link)
        return Confirmation(
            title=read.title,
            count=len(read.videos),
            unavailable=read.unavailable,
            on_its_way=read.on_its_way,
            text=_question(read.title, len(read.videos), read.unavailable, read.on_its_way),
        )
    await _refuse_on_its_way(link.url)
    video = await youtube().video(link.url, cookies=user_settings.cookies_file())
    await _refuse_on_its_way(link.url)  # pasted again while it was being read
    await _request(queue, video)
    supervisor.wake()
    return None


async def download_playlist(text: str, queue: JobQueue) -> int:
    """The confirmed playlist: one request per video still to download, in playlist order (read
    again, so what changed since the confirmation counts). Returns how many were made."""
    link = pasted_link(text)
    if not isinstance(link, PastedPlaylist):
        raise BadLink("That isn't a link to a YouTube playlist.")
    read = await _read_playlist(link)
    for video in read.videos:
        await _request(queue, video)
    supervisor.wake()
    return len(read.videos)
