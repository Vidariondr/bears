"""yt-dlp keeps its cache (YouTube's solved JS challenges) in Bears' state folder: in the image
`HOME=/`, so its default `~/.cache` can't be written and every call solved them again (#36)."""

import threading

import pytest

from bears.config import settings
from bears.modules.downloader import ytdlp


class _FakeYoutubeDL:
    seen: list[dict] = []

    def __init__(self, options: dict) -> None:
        self.seen.append(options)

    def __enter__(self):
        return self

    def __exit__(self, *_exc) -> None:
        return None

    def extract_info(self, _url: str, download: bool = False) -> dict:
        return {"id": "abc", "title": "A Song", "entries": []}


@pytest.fixture
def fake_youtube_dl(monkeypatch):
    _FakeYoutubeDL.seen = []
    monkeypatch.setattr(ytdlp, "YoutubeDL", _FakeYoutubeDL)
    return _FakeYoutubeDL.seen


async def test_every_call_caches_in_the_state_folder(fake_youtube_dl, tmp_path):
    port = ytdlp.YtDlp()
    await port.search("a song", 3, music=False, cookies=None)
    await port.search("a song", 3, music=True, cookies=None)
    await port.video("https://youtu.be/abc", cookies=None)
    await port.playlist("https://youtube.com/playlist?list=x", cookies=None)
    with pytest.raises(ytdlp.YouTubeFailed):  # the fake downloads nothing
        await port.fetch("https://youtu.be/abc", tmp_path / "dl", cookies=None,
                         stop=threading.Event())  # fmt: skip

    expected = str(settings.state_dir / "cache" / "yt-dlp")
    assert [options.get("cachedir") for options in fake_youtube_dl] == [expected] * 5


async def test_the_cache_follows_the_state_folder_when_it_moves(
    fake_youtube_dl, monkeypatch, tmp_path
):
    monkeypatch.setattr(settings, "db_path", tmp_path / "elsewhere" / "bears.db")
    await ytdlp.YtDlp().video("https://youtu.be/abc", cookies=None)
    assert fake_youtube_dl[-1]["cachedir"] == str(tmp_path / "elsewhere" / "cache" / "yt-dlp")
