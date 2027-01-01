"""A YouTube video or playlist link pasted on the Downloader page: Download requests with their
video already picked, fetched straight away whatever the source order, and named
`Artist - Title.<ext>` in the import folder.

YouTube is the fake port in `conftest.py` (`youtube`); its `videos` and `playlists` are what
reading a pasted link finds."""

import asyncio

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from bears.core import db
from bears.core.library import download_requests
from bears.core.library import scan as scan_module
from bears.core.library.download_requests import DOWNLOAD_JOB
from bears.core.library.models import DownloadRequest
from bears.core.models import Job
from bears.modules.downloader.admit import admit
from bears.modules.downloader.youtube_port import Playlist
from bears.tests.modules.discovery.helpers import lb_track, page, run_jobs, store_playlist
from bears.tests.modules.downloader.conftest import details
from bears.tests.modules.downloader.helpers import (
    in_section,
    library_status,
    sections,
    set_settings,
    titles,
    until,
)

ONE_MORE_TIME = "https://www.youtube.com/watch?v=FGBhQbmPwH8"
TAKE_ON_ME = "https://www.youtube.com/watch?v=djV11Xbc914"
ALBUM = "https://music.youtube.com/playlist?list=OLAK5uy_discovery"


async def paste(client, queue, url: str, path: str = "/api/downloader/paste"):
    response = await client.post(path, json={"url": url})
    await run_jobs(queue)
    return response


async def set_source_order(client, order: list[str]) -> None:
    response = await client.put("/api/downloader/settings", json={"source_order": order})
    assert response.status_code == 200, response.text


@pytest.fixture
def videos(youtube):
    youtube.videos["FGBhQbmPwH8"] = details(
        "FGBhQbmPwH8", "Daft Punk - One More Time (Official Video)", channel="Daft Punk"
    )
    youtube.videos["djV11Xbc914"] = details(
        "djV11Xbc914", "Take On Me (Official Video)", channel="a-ha", duration=244
    )
    return youtube


async def test_a_pasted_video_goes_straight_to_the_fetch_and_lands_named_after_its_song(
    client, queue, http_wire, slskd, videos, supervisor, folders
):
    response = await paste(client, queue, "https://youtu.be/FGBhQbmPwH8?si=x")

    assert response.status_code == 200, response.text
    assert response.json() == {"made": 1, "confirm": None}
    (done,) = await in_section(client, "finished", state="sent")
    assert (done["artist"], done["title"], done["duration"]) == (
        "Daft Punk",
        "One More Time (Official Video)",
        228,
    )
    assert (done["origin"], done["source"]) == ("pasted", "youtube")
    (tried,) = done["attempts"]
    assert (tried["file"], tried["outcome"]) == (ONE_MORE_TIME, "downloaded")  # the link
    assert videos.read == [ONE_MORE_TIME]
    assert videos.fetched == [ONE_MORE_TIME]
    assert videos.searches == []
    assert slskd.searches == []
    imported = folders["import"] / "Daft Punk - One More Time (Official Video).opus"
    assert imported.read_bytes() == b"OggS fake opus"
    assert list(folders["downloads"].iterdir()) == []


async def test_the_file_takes_the_track_and_artist_the_fetch_read(
    client, queue, http_wire, slskd, videos, supervisor, folders
):
    videos.videos["djV11Xbc914"] = details(
        "djV11Xbc914", "Take On Me (Official Video)", track="Take On Me", artist="a-ha"
    )

    await paste(client, queue, TAKE_ON_ME)

    (done,) = await in_section(client, "finished", state="sent")
    assert (done["artist"], done["title"]) == ("a-ha", "Take On Me")
    assert (folders["import"] / "a-ha - Take On Me.opus").is_file()


async def test_a_video_that_cant_be_read_is_refused_and_nothing_is_made(
    client, queue, http_wire, slskd, videos, supervisor
):
    videos.unreadable = "This video is private."

    response = await paste(client, queue, ONE_MORE_TIME)

    assert response.status_code == 422
    assert response.json()["detail"] == "This video is private."
    assert await sections(client) == {"needs_you": [], "active": [], "queued": [], "finished": []}
    assert videos.fetched == []


@pytest.mark.parametrize(
    ("link", "message"),
    [
        (
            "https://www.youtube.com/playlist?list=RDdQw4w9WgXcQ",
            "That's a YouTube Mix, not a playlist. Paste a link to one video or a playlist.",
        ),
        ("https://vimeo.com/123456", "That isn't a link to a YouTube video or playlist."),
    ],
)
async def test_a_mix_or_another_sites_link_is_refused(
    client, queue, http_wire, slskd, videos, supervisor, link, message
):
    response = await paste(client, queue, link)

    assert response.status_code == 422
    assert response.json()["detail"] == message
    assert videos.read == []


async def test_a_video_already_on_its_way_isnt_requested_again(
    client, queue, http_wire, slskd, videos, supervisor
):
    videos.release.clear()  # the first stays downloading
    await paste(client, queue, ONE_MORE_TIME)
    (active,) = await in_section(client, "active", state="downloading")

    again = await paste(client, queue, "https://music.youtube.com/watch?v=FGBhQbmPwH8")

    assert again.status_code == 409
    assert again.headers["X-Error-Code"] == "on_its_way"
    assert again.json() == {
        "detail": "That video is already on its way.",
        "request_id": active["id"],
    }
    page_now = await sections(client)
    assert [r["id"] for r in page_now["active"] + page_now["queued"]] == [active["id"]]
    assert videos.read == [ONE_MORE_TIME]
    videos.release.set()
    await in_section(client, "finished", state="sent")


def album(*entries) -> Playlist:
    return Playlist(title="Hunting High and Low", videos=list(entries))


async def test_a_playlist_asks_first_with_its_counts_then_downloads_each_video_in_order(
    client, queue, http_wire, slskd, videos, supervisor
):
    videos.playlists["OLAK5uy_discovery"] = album(
        details("trackAAAAA1", "a-ha - Take On Me"),
        details("privateXXXX", "[Private video]", channel=None, duration=None),
        details("djV11Xbc914", "Take On Me (Official Video)"),
        details("trackBBBBB2", "Train of Thought", channel="a-ha - Topic"),
        details("trackCCCCC3", "a-ha - The Sun Always Shines on T.V."),
    )
    await set_settings(client, downloads_at_once=1)
    videos.release.clear()
    await paste(client, queue, TAKE_ON_ME)  # on its way
    await in_section(client, "active", state="downloading")

    response = await paste(client, queue, ALBUM)

    assert response.status_code == 200, response.text
    assert response.json() == {
        "made": 0,
        "confirm": {
            "title": "Hunting High and Low",
            "count": 3,
            "unavailable": 1,
            "on_its_way": 1,
            "text": "Download 3 videos from “Hunting High and Low”? "
            "(1 private or removed, 1 already on its way, skipped)",
        },
    }
    assert len((await sections(client))["queued"]) == 0  # nothing made yet

    confirmed = await paste(client, queue, ALBUM, "/api/downloader/paste/playlist")

    assert confirmed.json() == {"made": 3, "confirm": None}
    queued = await in_section(client, "queued", count=3)
    assert titles(queued) == ["Take On Me", "Train of Thought", "The Sun Always Shines on T.V."]
    assert [(r["artist"], r["origin"]) for r in queued] == [("a-ha", "pasted")] * 3
    videos.release.set()
    await in_section(client, "finished", count=4, state="sent")
    assert slskd.searches == []


async def test_a_playlist_with_nothing_left_or_unreadable_is_refused(
    client, queue, http_wire, slskd, videos, supervisor
):
    videos.playlists["OLAK5uy_discovery"] = album(
        details("deletedXXXX", "[Deleted video]", channel=None, duration=None)
    )

    empty = await paste(client, queue, ALBUM)
    videos.unreadable = "This playlist is private or was removed."
    unreadable = await paste(client, queue, "https://www.youtube.com/playlist?list=PLgone")

    assert empty.status_code == 409
    assert empty.json()["detail"] == (
        "There's nothing to download from “Hunting High and Low”: "
        "its videos are private, removed or already on their way."
    )
    assert unreadable.status_code == 422
    assert unreadable.json()["detail"] == "This playlist is private or was removed."
    assert await sections(client) == {"needs_you": [], "active": [], "queued": [], "finished": []}


async def test_a_pasted_video_downloads_with_youtube_left_out_of_the_source_order(
    client, queue, http_wire, slskd, videos, supervisor, folders
):
    await set_source_order(client, ["soulseek"])

    await paste(client, queue, ONE_MORE_TIME)

    (done,) = await in_section(client, "finished", state="sent")
    assert done["source"] == "youtube"
    assert slskd.searches == []
    assert (folders["import"] / "Daft Punk - One More Time (Official Video).opus").is_file()


async def test_a_failed_fetch_waits_for_another_link_with_no_options(
    client, queue, http_wire, slskd, videos, supervisor, folders
):
    videos.failing = "This video isn't available."
    await paste(client, queue, ONE_MORE_TIME)

    (waiting,) = await in_section(client, "needs_you", state="waiting-for-pick")

    assert waiting["youtube_options"] is None
    assert waiting["error"] == "This video isn't available. Paste another link."
    assert videos.searches == []

    videos.failing = None
    response = await client.post(
        f"/api/downloader/requests/{waiting['id']}/pick", json={"url": TAKE_ON_ME}
    )

    assert response.status_code == 204, response.text
    (done,) = await in_section(client, "finished", state="sent")
    assert [a["file"] for a in done["attempts"]] == [ONE_MORE_TIME, TAKE_ON_ME]
    assert videos.fetched == [ONE_MORE_TIME, TAKE_ON_ME]
    assert (folders["import"] / "a-ha - Take On Me (Official Video).opus").is_file()


async def test_try_again_on_a_failed_pasted_request_pastes_the_same_link_again(
    client, queue, http_wire, slskd, videos, supervisor, folders
):
    videos.lose_file = True  # the fetch says it's done, but its file is gone: the request fails
    await paste(client, queue, ONE_MORE_TIME)
    (failed,) = await in_section(client, "finished", state="failed")
    videos.lose_file = False

    response = await client.post(f"/api/downloader/requests/{failed['id']}/try-again")
    await run_jobs(queue)

    assert response.status_code == 204, response.text
    (done,) = await in_section(client, "finished", state="sent")
    assert done["id"] != failed["id"]
    assert (done["origin"], done["title"]) == ("pasted", "One More Time (Official Video)")
    assert [a["file"] for a in done["attempts"]] == [ONE_MORE_TIME]
    assert videos.fetched == [ONE_MORE_TIME, ONE_MORE_TIME]
    assert videos.read == [ONE_MORE_TIME]  # not read again


async def test_a_pasted_request_never_shows_in_the_library_or_discovery(
    client, queue, http_wire, slskd, videos, supervisor, track
):
    track("a-ha/01.mp3", title="Take On Me (Official Video)", artist="a-ha", album="Hunting")
    await scan_module.scan_library()
    playlist_id = await store_playlist(
        client, queue, http_wire, [lb_track("Take On Me (Official Video)", "a-ha")]
    )
    http_wire.respond(slskd.handle)
    videos.release.clear()

    await paste(client, queue, TAKE_ON_ME)
    await in_section(client, "active", state="downloading")

    (row,) = (await page(client, playlist_id))["tracks"]
    assert row["request"] is None
    assert await library_status(client) is None
    videos.release.set()
    await until(lambda: videos.fetched)


# --- Listed as soon as the paste returns (#9) ---------------------------------------------------


async def test_a_pasted_video_is_listed_as_soon_as_the_paste_returns(
    client, queue, http_wire, slskd, videos
):
    response = await client.post("/api/downloader/paste", json={"url": TAKE_ON_ME})

    assert response.json() == {"made": 1, "confirm": None}
    (queued,) = (await sections(client))["queued"]  # the job worker hasn't run
    assert (queued["artist"], queued["title"], queued["origin"]) == (
        "a-ha",
        "Take On Me (Official Video)",
        "pasted",
    )
    assert queued["source"] == "youtube"
    assert queued["attempt"]["file"] == TAKE_ON_ME


async def test_every_video_of_a_confirmed_playlist_is_listed_as_soon_as_the_call_returns(
    client, queue, http_wire, slskd, videos
):
    videos.playlists["OLAK5uy_discovery"] = album(
        details("trackAAAAA1", "a-ha - Take On Me"),
        details("trackBBBBB2", "Train of Thought", channel="a-ha - Topic"),
    )

    response = await client.post("/api/downloader/paste/playlist", json={"url": ALBUM})

    assert response.json() == {"made": 2, "confirm": None}
    queued = (await sections(client))["queued"]
    assert titles(queued) == ["Take On Me", "Train of Thought"]
    assert [r["attempt"]["file"] for r in queued] == [
        "https://www.youtube.com/watch?v=trackAAAAA1",
        "https://www.youtube.com/watch?v=trackBBBBB2",
    ]


async def core_state(session_maker) -> tuple[list[str], list[str]]:
    """The `download.request` jobs' and the core Download requests' statuses."""
    async with session_maker() as session:
        jobs = await session.scalars(select(Job.status).where(Job.type == DOWNLOAD_JOB))
        requests = await session.scalars(select(DownloadRequest.status))
        return list(jobs), list(requests)


async def test_the_queued_job_finds_a_pasted_request_already_listed(
    client, queue, http_wire, slskd, videos, session_maker
):
    await client.post("/api/downloader/paste", json={"url": TAKE_ON_ME})
    (before,) = (await sections(client))["queued"]

    await run_jobs(queue)

    (after,) = (await sections(client))["queued"]
    assert after["id"] == before["id"]
    assert await core_state(session_maker) == (["done"], ["requested"])


async def test_two_admissions_of_one_request_at_once_make_one_row(
    client, queue, http_wire, slskd, videos, session_maker, monkeypatch
):
    payload = {"artist": "a-ha", "title": "Take On Me", "duration": 244, "video_url": TAKE_ON_ME}
    async with session_maker() as session:
        request = await download_requests.request_pasted(session, queue, **payload)
    payload["request_id"] = request.id
    both_checked = asyncio.Barrier(2)

    class CheckedTogether(AsyncSession):
        """Each admission's first store waits for the other's check: neither sees the other's
        row, so one of them runs into the stored duplicate."""

        waited = False

        async def flush(self, objects=None):
            if not self.waited:
                self.waited = True
                await asyncio.wait_for(both_checked.wait(), timeout=5)
            await super().flush(objects)

    monkeypatch.setattr(
        db,
        "async_session",
        async_sessionmaker(
            session_maker.kw["bind"], class_=CheckedTogether, expire_on_commit=False
        ),
    )

    await asyncio.gather(admit(payload), admit(payload))
    monkeypatch.setattr(db, "async_session", session_maker)
    await run_jobs(queue)

    (queued,) = (await sections(client))["queued"]
    assert queued["attempt"]["file"] == TAKE_ON_ME
    assert await core_state(session_maker) == (["done"], ["requested"])
