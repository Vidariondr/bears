"""The artist and title a pasted YouTube video is downloaded as, and the file name it arrives
under in the import folder (`Artist - Title.<ext>`), so the importer has them to search on: yt-dlp
writes no tags."""

import re

from bears.core.library_layout import sanitize_component
from bears.modules.downloader.youtube_port import VideoDetails

# A YouTube channel made for an artist's songs ("a-ha - Topic").
_TOPIC = re.compile(r"\s+-\s+Topic$")
_MAX_NAME = 200  # characters, leaving room for " (2)" and the extension


def artist_and_title(video: VideoDetails) -> tuple[str, str]:
    """The artist and title for a video: its own track and artist fields (a YouTube Music song),
    else its title split at the first " - ", else its channel and the whole title."""
    if video.track and video.artist:
        return video.artist.strip(), video.track.strip()
    artist, dash, title = video.title.partition(" - ")
    if dash and artist.strip() and title.strip():
        return artist.strip(), title.strip()
    channel = _TOPIC.sub("", video.channel or "").strip()
    return channel, video.title.strip()


def file_name(video: VideoDetails, extension: str) -> str:
    """`Artist - Title.<ext>` for a fetched video, with what a file name can't hold replaced (as
    the Library's Windows-compatible names do: the import folder may be shared with Windows)."""
    artist, title = artist_and_title(video)
    stem = " - ".join(part for part in (artist, title) if part) or video.id
    return f"{sanitize_component(stem[:_MAX_NAME], windows_compatible=True)}{extension}"
