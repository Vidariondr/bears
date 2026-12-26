"""Opt-in: `uv run pytest -m live`. The real YouTube port (yt-dlp) searches YouTube Music and
plain YouTube, reads a pasted video and playlist, and fetches one short public video's audio
without transcoding. Needs network,
and deno for yt-dlp-ejs (the dev shell has it)."""

import threading

import pytest

from bears.modules.downloader.youtube_port import YouTubeFailed
from bears.modules.downloader.ytdlp import YtDlp

pytestmark = pytest.mark.live

# "Me at the zoo": the first YouTube video, 19 seconds, public since 2005.
SHORT_VIDEO = "https://www.youtube.com/watch?v=jNQXAC9IVRw"


@pytest.mark.parametrize("music", [True, False])
async def test_searching_finds_videos_with_what_the_page_shows(music):
    options = await YtDlp().search("a-ha Take On Me", 5, music=music, cookies=None)

    assert 1 <= len(options) <= 5
    for option in options:
        assert option.music is music
        assert option.url == f"https://www.youtube.com/watch?v={option.id}"
        assert option.title
        assert option.thumbnail and option.thumbnail.startswith("https://")
    assert any(option.duration for option in options)
    assert any(option.channel for option in options)
    assert any("take on me" in option.title.casefold() for option in options)


# a-ha's "Hunting High and Low" on YouTube Music (10 tracks; seen 2026-12-26).
ALBUM = "https://www.youtube.com/playlist?list=OLAK5uy_m3CXT7JnsCsOyqS0KmRyNVbvtUlonQpeo"


async def test_reading_a_video_gives_its_title_channel_and_length():
    video = await YtDlp().video(SHORT_VIDEO, cookies=None)

    assert video.id == "jNQXAC9IVRw"
    assert video.title == "Me at the zoo"
    assert video.channel == "jawed"
    assert video.duration == 19


async def test_reading_a_playlist_lists_its_videos_in_one_go():
    playlist = await YtDlp().playlist(ALBUM, cookies=None)

    assert "Hunting High and Low" in playlist.title
    assert len(playlist.videos) >= 5
    for video in playlist.videos:
        assert len(video.id) == 11
        assert video.title
    assert any(v.title.casefold() == "take on me" and v.channel == "a-ha" for v in playlist.videos)


async def test_a_private_or_removed_video_is_refused_in_plain_words():
    with pytest.raises(YouTubeFailed) as refused:
        await YtDlp().video("https://www.youtube.com/watch?v=aaaaaaaaaaa", cookies=None)

    assert "video" in str(refused.value)


async def test_fetching_keeps_the_audio_as_it_comes(tmp_path):
    fetched = await YtDlp().fetch(
        SHORT_VIDEO, tmp_path / "fetch", cookies=None, stop=threading.Event()
    )
    path = fetched.path
    assert fetched.video.title == "Me at the zoo"

    try:
        assert path.parent == tmp_path / "fetch"
        assert path.suffix in (".opus", ".m4a")
        assert path.stat().st_size > 10_000
    finally:
        path.unlink(missing_ok=True)


async def test_a_fetch_told_to_stop_stops(tmp_path):
    stop = threading.Event()
    stop.set()  # it stops at its first progress report

    with pytest.raises(YouTubeFailed):
        await YtDlp().fetch(SHORT_VIDEO, tmp_path / "fetch", cookies=None, stop=stop)
