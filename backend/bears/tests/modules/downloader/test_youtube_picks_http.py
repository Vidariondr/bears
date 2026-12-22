"""Requests that reach YouTube in the source order: they wait for the user to Pick one of a few
YouTube videos (or paste a link), and the picked audio goes straight to the importer.

YouTube is the fake port in `conftest.py` (`youtube`); slskd the fake answering from the
recorded replies."""

import asyncio

import pytest

from bears.core.tags import TrackTags, write_tags
from bears.modules.downloader.supervisor import Supervisor
from bears.tests.http_wire import recorded
from bears.tests.modules.discovery.helpers import run_jobs
from bears.tests.modules.downloader.helpers import (
    discovery_request,
    discovery_status,
    four_requests,
    in_section,
    library_request,
    library_status,
    sections,
    until,
    without_lengths,
)


async def set_source_order(client, order: list[str]) -> None:
    response = await client.put("/api/downloader/settings", json={"source_order": order})
    assert response.status_code == 200, response.text


@pytest.fixture
def library_track(folders, audio_file):
    """Makes a Library track file with the tags given (scanned by `library_request`)."""

    def _make(relpath: str, **tags):
        path = audio_file("mp3", dest=folders["music"] / relpath)
        write_tags(path, TrackTags(**tags))
        return path

    return _make


# --- Reaching YouTube ---------------------------------------------------------------------------


async def test_a_request_reaching_youtube_waits_for_a_pick_with_five_options(
    client, queue, http_wire, slskd, youtube, supervisor
):
    await set_source_order(client, ["youtube"])

    playlist_id = await discovery_request(
        client, queue, http_wire, slskd, title="Take On Me (feat. X)"
    )
    (waiting,) = await in_section(client, "needs_you", state="waiting-for-pick")

    # YouTube Music first, then plain YouTube up to 5, the same video only once.
    assert [o["id"] for o in waiting["youtube_options"]] == [
        "musicA",
        "musicB",
        "plainC",
        "plainD",
        "plainE",
    ]
    first = waiting["youtube_options"][0]
    assert first == {
        "id": "musicA",
        "title": "Take On Me",
        "channel": "a-ha",
        "duration": 228,
        "thumbnail": "https://i.ytimg.com/vi/musicA/hqdefault.jpg",
        "url": "https://www.youtube.com/watch?v=musicA",
        "music": True,
    }
    assert youtube.searches == [("a-ha Take On Me", 5, True), ("a-ha Take On Me", 5, False)]
    assert slskd.searches == []
    status = await discovery_status(client, playlist_id)
    assert status["status"] == "waiting"


async def test_a_request_moves_on_to_youtube_when_soulseek_runs_out(
    client, queue, http_wire, slskd, youtube, supervisor
):
    # The default order. The recorded files are all ~3:48: none fits a 3-minute track.
    playlist_id = await discovery_request(client, queue, http_wire, slskd, duration=180_000)

    (waiting,) = await in_section(client, "needs_you", state="waiting-for-pick")

    assert waiting["source"] == "youtube"
    assert len(waiting["youtube_options"]) == 5
    assert slskd.searches == ["a-ha Take On Me", "Take On Me"]  # then the title alone
    assert (await discovery_status(client, playlist_id))["status"] == "waiting"


async def test_with_youtube_first_soulseek_isnt_searched(
    client, queue, http_wire, slskd, youtube, supervisor
):
    await set_source_order(client, ["youtube", "soulseek"])

    await discovery_request(client, queue, http_wire, slskd)
    await in_section(client, "needs_you", state="waiting-for-pick")

    assert slskd.searches == []
    assert len(youtube.searches) == 2


async def test_with_youtube_left_out_a_request_soulseek_cant_fill_fails(
    client, queue, http_wire, slskd, youtube, supervisor
):
    await set_source_order(client, ["soulseek"])

    playlist_id = await discovery_request(client, queue, http_wire, slskd, duration=180_000)
    (failed,) = await in_section(client, "finished", state="failed")

    reason = "Nothing found on Soulseek. YouTube is turned off."
    assert failed["error"] == reason
    assert youtube.searches == []
    status = await discovery_status(client, playlist_id)
    assert (status["status"], status["error"]) == ("failed", reason)


async def test_options_are_searched_once_not_on_each_page_load_or_restart(
    client, queue, http_wire, slskd, youtube, supervisor
):
    await set_source_order(client, ["youtube"])
    await discovery_request(client, queue, http_wire, slskd)
    (first,) = await in_section(client, "needs_you", state="waiting-for-pick")

    await supervisor.stop()
    restarted = Supervisor()
    restarted.start()
    try:
        await asyncio.sleep(0.05)
        for _ in range(3):
            (again,) = (await sections(client))["needs_you"]
    finally:
        await restarted.stop()

    assert again["youtube_options"] == first["youtube_options"]
    assert len(youtube.searches) == 2


async def test_requests_waiting_for_a_pick_hold_no_download_slot(
    client, queue, http_wire, slskd, youtube, supervisor, library_track
):
    await set_source_order(client, ["youtube"])
    await four_requests(client, queue, http_wire, slskd)
    await in_section(client, "needs_you", count=4, state="waiting-for-pick")

    # Four wait, with three slots: a Soulseek request still gets one.
    await set_source_order(client, ["soulseek"])
    slskd.responses = without_lengths(recorded("slskd/search_responses"))
    await library_request(client, library_track)
    await run_jobs(queue)

    (active,) = await in_section(client, "active", state="queued-remote")
    assert active["origin"] == "redownload"


async def test_a_failed_search_still_waits_with_the_paste_box(
    client, queue, http_wire, slskd, youtube, supervisor
):
    async def broken(query, count, *, music):
        raise RuntimeError("no network")

    youtube.search = broken
    await set_source_order(client, ["youtube"])
    await discovery_request(client, queue, http_wire, slskd)

    (waiting,) = await in_section(client, "needs_you", state="waiting-for-pick")

    assert waiting["youtube_options"] == []
    assert waiting["error"] == "Couldn't search YouTube just now. Paste a link to a video instead."


async def test_a_library_row_shows_its_request_waiting(
    client, queue, http_wire, slskd, youtube, supervisor, library_track
):
    await set_source_order(client, ["youtube"])
    await library_request(client, library_track)
    await run_jobs(queue)
    await in_section(client, "needs_you", state="waiting-for-pick")

    assert (await library_status(client))["status"] == "waiting"
    # On its way: asking again gives the same request.
    (album,) = (await client.get("/api/library/albums")).json()["albums"]
    (row,) = (await client.get(f"/api/library/albums/{album['id']}")).json()["tracks"]
    again = await client.post(f"/api/library/tracks/{row['id']}/redownload")
    assert again.status_code == 200
    await run_jobs(queue)
    assert len((await sections(client))["needs_you"]) == 1


# --- Picking ------------------------------------------------------------------------------------


async def waiting_request(client, queue, http_wire, slskd) -> tuple[int, dict]:
    """One Discovery request waiting for a pick (YouTube only): its Playlist's id and its entry
    on the Downloader page."""
    await set_source_order(client, ["youtube"])
    playlist_id = await discovery_request(client, queue, http_wire, slskd)
    (waiting,) = await in_section(client, "needs_you", state="waiting-for-pick")
    return playlist_id, waiting


def pick_path(waiting: dict) -> str:
    return f"/api/downloader/requests/{waiting['id']}/pick"


async def test_picking_an_option_sends_its_audio_straight_to_the_importer(
    client, queue, http_wire, slskd, youtube, supervisor, folders
):
    playlist_id, waiting = await waiting_request(client, queue, http_wire, slskd)
    youtube.release.clear()

    response = await client.post(pick_path(waiting), json={"option_id": "musicB"})

    assert response.status_code == 204, response.text
    (active,) = await in_section(client, "active", state="downloading")
    assert active["source"] == "youtube"
    assert (await discovery_status(client, playlist_id))["status"] == "requested"

    assert active["attempt"]["file"] == "Take On Me (2015 Remaster)"

    youtube.release.set()
    (done,) = await in_section(client, "finished", state="sent")
    # "What was tried" names the video by its title.
    assert done["attempts"] == [
        {
            "source": "youtube",
            "peer": "a-ha",
            "file": "Take On Me (2015 Remaster)",
            "quality": None,
            "outcome": "downloaded",
        }
    ]
    assert youtube.fetched == ["https://www.youtube.com/watch?v=musicB"]
    assert (folders["import"] / "musicB.opus").read_bytes() == b"OggS fake opus"
    assert list(folders["downloads"].iterdir()) == []
    assert (await discovery_status(client, playlist_id))["status"] == "arrived"
    assert (await sections(client))["needs_you"] == []


@pytest.mark.parametrize(
    "link",
    [
        "https://www.youtube.com/watch?v=dQw4w9WgXcQ&list=RDdQw4w9WgXcQ",
        "https://youtu.be/dQw4w9WgXcQ?si=abc",
        "https://music.youtube.com/watch?v=dQw4w9WgXcQ&feature=share",
        "https://m.youtube.com/shorts/dQw4w9WgXcQ",
    ],
)
async def test_a_pasted_youtube_link_is_picked(
    client, queue, http_wire, slskd, youtube, supervisor, folders, link
):
    _, waiting = await waiting_request(client, queue, http_wire, slskd)

    response = await client.post(pick_path(waiting), json={"url": link})

    assert response.status_code == 204, response.text
    (done,) = await in_section(client, "finished", state="sent")
    (tried,) = done["attempts"]
    assert tried["file"] == "https://www.youtube.com/watch?v=dQw4w9WgXcQ"  # no title known
    assert youtube.fetched == ["https://www.youtube.com/watch?v=dQw4w9WgXcQ"]
    assert (folders["import"] / "dQw4w9WgXcQ.opus").is_file()


@pytest.mark.parametrize(
    "link",
    [
        "https://vimeo.com/123456",
        "https://www.youtube.com/@aha",
        "https://www.youtube.com.evil.example/watch?v=dQw4w9WgXcQ",
        "not a link",
        "",
    ],
)
async def test_anything_but_a_youtube_video_link_is_refused(
    client, queue, http_wire, slskd, youtube, supervisor, link
):
    _, waiting = await waiting_request(client, queue, http_wire, slskd)

    response = await client.post(pick_path(waiting), json={"url": link})

    assert response.status_code == 422
    assert response.json()["detail"] == "That isn't a link to a YouTube video."
    (still,) = (await sections(client))["needs_you"]
    assert still["state"] == "waiting-for-pick"
    assert youtube.fetched == []


async def test_a_request_not_waiting_cant_be_picked(
    client, queue, http_wire, slskd, youtube, supervisor
):
    _, waiting = await waiting_request(client, queue, http_wire, slskd)
    await client.post(pick_path(waiting), json={"option_id": "musicA"})
    await in_section(client, "finished", state="sent")

    response = await client.post(pick_path(waiting), json={"option_id": "musicA"})

    assert response.status_code == 409
    assert response.json()["detail"] == "This download isn't waiting for a pick."
    assert (await client.post("/api/downloader/requests/999/pick", json={})).status_code == 404


async def test_a_failed_fetch_puts_the_request_back_to_waiting_with_the_error(
    client, queue, http_wire, slskd, youtube, supervisor, folders
):
    playlist_id, waiting = await waiting_request(client, queue, http_wire, slskd)
    youtube.failing = "This video isn't available."

    await client.post(pick_path(waiting), json={"option_id": "musicA"})
    await until(lambda: youtube.fetched)

    (again,) = await in_section(client, "needs_you", state="waiting-for-pick")
    assert again["error"] == "This video isn't available. Pick another or paste a link."
    assert again["youtube_options"] == waiting["youtube_options"]
    assert list(folders["downloads"].iterdir()) == []
    assert (await discovery_status(client, playlist_id))["status"] == "waiting"

    youtube.failing = None
    await client.post(pick_path(waiting), json={"option_id": "musicB"})
    (done,) = await in_section(client, "finished", state="sent")
    assert done["error"] is None


async def test_two_quick_picks_fetch_only_the_first(
    client, queue, http_wire, slskd, youtube, supervisor
):
    _, waiting = await waiting_request(client, queue, http_wire, slskd)
    youtube.release.clear()

    first, second = await asyncio.gather(
        client.post(pick_path(waiting), json={"option_id": "musicA"}),
        client.post(pick_path(waiting), json={"option_id": "musicB"}),
    )

    assert sorted([first.status_code, second.status_code]) == [204, 409]
    youtube.release.set()
    (done,) = await in_section(client, "finished", state="sent")
    assert len(done["attempts"]) == 1
    assert len(youtube.fetched) == 1


async def test_cancel_stops_a_running_youtube_download_and_removes_what_arrived(
    client, queue, http_wire, slskd, youtube, supervisor, folders
):
    playlist_id, waiting = await waiting_request(client, queue, http_wire, slskd)
    youtube.release.clear()
    await client.post(pick_path(waiting), json={"option_id": "musicA"})
    await in_section(client, "active", state="downloading")
    await until(lambda: list(folders["downloads"].rglob("*.part")))

    response = await client.post(f"/api/downloader/requests/{waiting['id']}/cancel")

    assert response.status_code == 204
    await until(lambda: youtube.stopped)
    await in_section(client, "finished", state="cancelled")
    await until(lambda: list(folders["downloads"].iterdir()) == [])
    assert list(folders["import"].iterdir()) == []
    assert await discovery_status(client, playlist_id) is None


async def test_cancelling_a_waiting_request_frees_its_track(
    client, queue, http_wire, slskd, youtube, supervisor
):
    playlist_id, waiting = await waiting_request(client, queue, http_wire, slskd)

    response = await client.post(f"/api/downloader/requests/{waiting['id']}/cancel")

    assert response.status_code == 204
    (done,) = (await sections(client))["finished"]
    assert done["state"] == "cancelled"
    assert await discovery_status(client, playlist_id) is None


# --- The source order setting -------------------------------------------------------------------


async def test_the_source_order_defaults_to_soulseek_then_youtube_and_is_kept(client):
    order = (await client.get("/api/downloader/settings")).json()["source_order"]
    assert order == ["soulseek", "youtube"]

    await set_source_order(client, ["youtube", "soulseek"])

    order = (await client.get("/api/downloader/settings")).json()["source_order"]
    assert order == ["youtube", "soulseek"]


@pytest.mark.parametrize(
    ("order", "message"),
    [
        ([], "Keep at least one of Soulseek and YouTube."),
        (["soulseek", "bandcamp"], "The order can only list Soulseek and YouTube, each once."),
        (["youtube", "youtube"], "The order can only list Soulseek and YouTube, each once."),
    ],
)
async def test_a_source_order_without_a_source_is_refused(client, order, message):
    response = await client.put(
        "/api/downloader/settings", json={"source_order": order, "downloads_at_once": 5}
    )

    assert response.status_code == 400
    assert response.json()["detail"] == message
    kept = (await client.get("/api/downloader/settings")).json()
    assert (kept["source_order"], kept["downloads_at_once"]) == (["soulseek", "youtube"], 3)


# --- The number of YouTube options --------------------------------------------------------------


async def test_the_number_of_youtube_options_is_a_setting(
    client, queue, http_wire, slskd, youtube, supervisor
):
    assert (await client.get("/api/downloader/settings")).json()["youtube_option_count"] == 5
    for count in (0, 11, "a few"):
        response = await client.put(
            "/api/downloader/settings", json={"youtube_option_count": count}
        )
        assert response.status_code == 400
        assert response.json()["detail"] == "YouTube options takes a whole number from 1 to 10."

    response = await client.put("/api/downloader/settings", json={"youtube_option_count": 3})
    assert response.json()["youtube_option_count"] == 3
    _, waiting = await waiting_request(client, queue, http_wire, slskd)

    assert [o["id"] for o in waiting["youtube_options"]] == ["musicA", "musicB", "plainC"]
    assert youtube.searches == [("a-ha Take On Me", 3, True), ("a-ha Take On Me", 3, False)]


async def test_one_youtube_option_comes_from_youtube_music_alone(
    client, queue, http_wire, slskd, youtube, supervisor
):
    await client.put("/api/downloader/settings", json={"youtube_option_count": 1})

    _, waiting = await waiting_request(client, queue, http_wire, slskd)

    assert [o["id"] for o in waiting["youtube_options"]] == ["musicA"]
    assert youtube.searches == [("a-ha Take On Me", 1, True)]


# --- The YouTube cookies file -------------------------------------------------------------------

COOKIES = (
    "# Netscape HTTP Cookie File\n"
    "\n"
    ".youtube.com\tTRUE\t/\tTRUE\t1798761600\tSID\tsecret-sid\n"
    "#HttpOnly_.youtube.com\tTRUE\t/\tTRUE\t1798761600\t__Secure-3PSID\tsecret-3psid\n"
)
COOKIES_PATH = "/api/downloader/settings/youtube-cookies"


async def upload_cookies(client, text: str | bytes):
    return await client.put(COOKIES_PATH, files={"file": ("cookies.txt", text, "text/plain")})


async def test_an_uploaded_cookies_file_is_kept_and_used_for_searching_and_fetching(
    client, queue, http_wire, slskd, youtube, supervisor, state_dir
):
    assert (await client.get("/api/downloader/settings")).json()["youtube_cookies"] is False

    response = await upload_cookies(client, COOKIES)

    assert response.status_code == 200, response.text
    assert response.json()["youtube_cookies"] is True
    assert (await client.get("/api/downloader/settings")).json()["youtube_cookies"] is True
    (kept,) = state_dir.iterdir()
    assert kept.read_text() == COOKIES

    _, waiting = await waiting_request(client, queue, http_wire, slskd)
    await client.post(pick_path(waiting), json={"option_id": "musicA"})
    await in_section(client, "finished", state="sent")
    # Both searches and the fetch.
    assert youtube.cookies == [COOKIES, COOKIES, COOKIES]


async def test_a_removed_cookies_file_is_no_longer_used(
    client, queue, http_wire, slskd, youtube, supervisor, state_dir
):
    await upload_cookies(client, COOKIES)

    response = await client.delete(COOKIES_PATH)

    assert response.status_code == 200
    assert response.json()["youtube_cookies"] is False
    assert list(state_dir.iterdir()) == []
    assert (await client.delete(COOKIES_PATH)).status_code == 200  # nothing to remove: fine
    await waiting_request(client, queue, http_wire, slskd)
    assert youtube.cookies == [None, None]


@pytest.mark.parametrize(
    ("upload", "message"),
    [
        (
            "<html>not cookies</html>",
            "That isn't a cookies file. Export your youtube.com cookies in the Netscape format "
            "(cookies.txt) and upload that.",
        ),
        (
            "# Netscape HTTP Cookie File\n",
            "That isn't a cookies file. Export your youtube.com cookies in the Netscape format "
            "(cookies.txt) and upload that.",
        ),
        (
            b"\x89PNG\r\n\x1a\n",
            "That isn't a cookies file. Export your youtube.com cookies in the Netscape format "
            "(cookies.txt) and upload that.",
        ),
        ("#" * (1024 * 1024 + 1), "That file is too large to be a cookies file."),
    ],
)
async def test_anything_but_a_cookies_file_is_refused_and_the_one_before_kept(
    client, state_dir, upload, message
):
    await upload_cookies(client, COOKIES)

    response = await upload_cookies(client, upload)

    assert response.status_code == 422
    assert response.json()["detail"] == message
    (kept,) = state_dir.iterdir()
    assert kept.read_text() == COOKIES
