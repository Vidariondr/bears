"""The rules behind a pasted link: which links are a video, a playlist or a refused Mix, and the
artist and title a pasted video is downloaded as."""

import pytest

from bears.modules.downloader.video_names import artist_and_title, file_name
from bears.modules.downloader.youtube import BadLink, PastedPlaylist, PastedVideo, pasted_link
from bears.modules.downloader.youtube_port import VideoDetails

MIX = "That's a YouTube Mix, not a playlist. Paste a link to one video or a playlist."
NOT_YOUTUBE = "That isn't a link to a YouTube video or playlist."


@pytest.mark.parametrize(
    "link",
    [
        "https://www.youtube.com/watch?v=dQw4w9WgXcQ&list=PLx0sYbCqOb8TBPRdmBHs5Iftvv9TPboYG",
        "https://www.youtube.com/watch?v=dQw4w9WgXcQ&list=RDdQw4w9WgXcQ&start_radio=1",
        "https://music.youtube.com/watch?v=dQw4w9WgXcQ&list=OLAK5uy_abc",
        "https://youtu.be/dQw4w9WgXcQ",
    ],
)
def test_a_link_to_a_video_is_that_video_whatever_list_it_names(link):
    assert pasted_link(link) == PastedVideo("https://www.youtube.com/watch?v=dQw4w9WgXcQ")


@pytest.mark.parametrize("host", ["www.youtube.com", "music.youtube.com", "youtube.com"])
def test_a_playlist_link_is_a_playlist_an_album_too(host):
    link = f"https://{host}/playlist?list=OLAK5uy_kHe9Yy2W1mBC0TT3N8W6fZb9kEObrWJbM"

    assert pasted_link(link) == PastedPlaylist(
        "https://www.youtube.com/playlist?list=OLAK5uy_kHe9Yy2W1mBC0TT3N8W6fZb9kEObrWJbM"
    )


@pytest.mark.parametrize(
    "link",
    [
        "https://www.youtube.com/playlist?list=RDdQw4w9WgXcQ",
        "https://www.youtube.com/watch?list=RDCLAK5uy_mfut9V_o1n9nVG_m5yZ3ztCif29AHUffI",
    ],
)
def test_a_mix_without_a_video_is_refused(link):
    with pytest.raises(BadLink) as refused:
        pasted_link(link)

    assert str(refused.value) == MIX


@pytest.mark.parametrize(
    "link",
    [
        "https://vimeo.com/123456",
        "https://www.youtube.com/@aha",
        "https://www.youtube.com.evil.example/playlist?list=PLabc",
        "https://soundcloud.com/x/sets/y?list=PLabc",
        "not a link",
        "",
    ],
)
def test_anything_else_is_refused(link):
    with pytest.raises(BadLink) as refused:
        pasted_link(link)

    assert str(refused.value) == NOT_YOUTUBE


def details(title: str, channel: str | None = "Some Channel", **fields) -> VideoDetails:
    return VideoDetails(id="abcdefghijk", title=title, channel=channel, duration=200, **fields)


def test_the_videos_own_track_and_artist_win():
    video = details("One More Time (Official Video)", track="One More Time", artist="Daft Punk")

    assert artist_and_title(video) == ("Daft Punk", "One More Time")


def test_a_title_with_a_dash_splits_at_it():
    video = details("Daft Punk - One More Time (Official Video)", channel="Daft Punk")

    assert artist_and_title(video) == ("Daft Punk", "One More Time (Official Video)")


def test_a_title_without_a_dash_takes_the_channel_as_the_artist():
    assert artist_and_title(details("One More Time", channel="Daft Punk")) == (
        "Daft Punk",
        "One More Time",
    )
    # An artist's auto-generated channel.
    assert artist_and_title(details("Take On Me", channel="a-ha - Topic")) == ("a-ha", "Take On Me")


def test_a_title_with_two_dashes_splits_at_the_first_only():
    video = details("a-ha - Take On Me - 2015 Remaster")

    assert artist_and_title(video) == ("a-ha", "Take On Me - 2015 Remaster")


def test_the_file_name_replaces_what_a_name_cant_hold():
    video = details('AC/DC - What: "Do" You <Do>?')

    assert file_name(video, ".opus") == "AC_DC - What_ _Do_ You _Do__.opus"
