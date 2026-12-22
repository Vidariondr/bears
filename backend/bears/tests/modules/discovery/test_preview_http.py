"""Preview on the Playlist page: an In Library track plays its Library file, any other track
Deezer's 30-second clip, looked up when the button is pressed (never stored: Deezer signs it)."""

import httpx
import pytest

from bears.core.library import LibraryTrack, register_file
from bears.core.library import scan as scan_module
from bears.core.tags import TrackTags, write_tags
from bears.tests.modules.discovery.helpers import lb_track, page, store_playlist

PREVIEW = "https://cdnt-preview.dzcdn.net/api/1/a.mp3?hdnea=exp=1~hmac=signed"


@pytest.fixture
def music(tmp_path, monkeypatch, session_maker):
    root = tmp_path / "music"
    root.mkdir()
    monkeypatch.setattr(scan_module.settings, "library_dir", root)
    monkeypatch.setattr(scan_module, "async_session", session_maker)
    return root


async def track_ids(client, queue, http_wire, tracks) -> list[int]:
    playlist_id = await store_playlist(client, queue, http_wire, tracks)
    return [t["id"] for t in (await page(client, playlist_id))["tracks"]]


def deezer_track(
    title, artist, *, duration=200, preview=PREVIEW, title_short=None, title_version=""
):
    return {
        "title": title,
        "title_short": title_short or title,
        "title_version": title_version,
        "duration": duration,
        "preview": preview,
        "artist": {"name": artist},
        "album": {"title": "An Album"},
    }


def deezer(*results):
    """A Deezer whose track search answers `results`; anything else is a test failure."""

    def reply(request: httpx.Request) -> httpx.Response:
        assert request.url.host == "api.deezer.com"
        assert request.url.path == "/search/track"
        return httpx.Response(200, json={"data": list(results), "total": len(results)})

    return reply


# --- An In Library track plays its Library file ------------------------------------------------


async def test_an_in_library_track_streams_its_library_file(
    client, queue, http_wire, music, audio_file
):
    path = audio_file("mp3", dest=music / "Pixies" / "Doolittle" / "01 Debaser.mp3")
    write_tags(path, TrackTags(title="Debaser", artist="Pixies", album="Doolittle"))
    assert await register_file(path) is not None
    [track_id] = await track_ids(client, queue, http_wire, [lb_track("Debaser", "Pixies")])

    whole = await client.get(f"/api/discovery/tracks/{track_id}/audio")
    part = await client.get(
        f"/api/discovery/tracks/{track_id}/audio", headers={"Range": "bytes=100-199"}
    )

    assert whole.status_code == 200
    assert whole.headers["content-type"] == "audio/mpeg"
    assert whole.content == path.read_bytes()
    assert part.status_code == 206
    assert part.content == path.read_bytes()[100:200]


async def test_a_track_not_in_the_library_has_no_library_audio(client, queue, http_wire, music):
    [track_id] = await track_ids(client, queue, http_wire, [lb_track("Debaser", "Pixies")])

    response = await client.get(f"/api/discovery/tracks/{track_id}/audio")

    assert response.status_code == 404


async def test_a_library_file_outside_the_music_folder_is_never_served(
    client, queue, http_wire, music, audio_file, session_maker, tmp_path
):
    path = audio_file("mp3", dest=music / "Pixies" / "Debaser.mp3")
    write_tags(path, TrackTags(title="Debaser", artist="Pixies"))
    library_id = await register_file(path)
    outside = tmp_path / "secret.mp3"
    outside.write_bytes(b"not for you")
    async with session_maker() as session:
        (await session.get(LibraryTrack, library_id)).path = str(outside)
        await session.commit()
    [track_id] = await track_ids(client, queue, http_wire, [lb_track("Debaser", "Pixies")])

    response = await client.get(f"/api/discovery/tracks/{track_id}/audio")

    assert response.status_code == 404


async def test_an_unknown_track_is_404(client, music):
    assert (await client.get("/api/discovery/tracks/999/audio")).status_code == 404
    assert (await client.get("/api/discovery/tracks/999/preview")).status_code == 404


# --- Any other track plays Deezer's clip -------------------------------------------------------


async def preview_of(client, queue, http_wire, lb, *results) -> httpx.Response:
    [track_id] = await track_ids(client, queue, http_wire, [lb])
    http_wire.requests.clear()
    http_wire.respond(deezer(*results))
    return await client.get(f"/api/discovery/tracks/{track_id}/preview")


async def test_the_preview_is_deezers_clip_of_the_same_track(client, queue, http_wire):
    response = await preview_of(
        client,
        queue,
        http_wire,
        lb_track("Wave of Mutilation", "Pixies", duration=123_000),
        deezer_track("Wave of Mutilation", "Pixies", duration=125),
    )

    assert response.status_code == 200
    assert response.json() == {"url": PREVIEW}
    query = http_wire.request.url.params["q"]
    assert "Pixies" in query and "Wave of Mutilation" in query


async def test_the_same_title_by_another_artist_is_not_picked(client, queue, http_wire):
    other = "https://cdnt-preview.dzcdn.net/api/1/cover-version.mp3"
    response = await preview_of(
        client,
        queue,
        http_wire,
        lb_track("Wave of Mutilation", "Pixies"),
        deezer_track("Wave of Mutilation", "The Cover Band", preview=other),
    )

    assert response.status_code == 404
    assert response.json()["detail"] == "No preview found"


async def test_case_and_spacing_dont_matter_and_the_closest_length_wins(client, queue, http_wire):
    far = "https://cdnt-preview.dzcdn.net/api/1/far.mp3"
    response = await preview_of(
        client,
        queue,
        http_wire,
        lb_track("Wave of Mutilation", "Pixies", duration=123_000),
        deezer_track("Wave Of  Mutilation", "PIXIES", duration=131, preview=far),
        deezer_track("wave of mutilation", "pixies", duration=124),
    )

    assert response.json() == {"url": PREVIEW}


async def test_a_track_more_than_ten_seconds_longer_or_shorter_is_not_picked(
    client, queue, http_wire
):
    response = await preview_of(
        client,
        queue,
        http_wire,
        lb_track("Wave of Mutilation", "Pixies", duration=123_000),
        deezer_track("Wave of Mutilation", "Pixies", duration=180),  # the UK Surf mix
    )

    assert response.status_code == 404


async def test_a_versioned_title_matches_by_its_short_title(client, queue, http_wire):
    response = await preview_of(
        client,
        queue,
        http_wire,
        lb_track("Debaser", "Pixies", duration=172_000),
        deezer_track(
            "Debaser (Remastered 2004)",
            "Pixies",
            duration=172,
            title_short="Debaser",
            title_version="(Remastered 2004)",
        ),
    )

    assert response.json() == {"url": PREVIEW}


@pytest.mark.parametrize("version", ["(Live)", "(Remix)", "(Acoustic Version)"])
async def test_a_live_or_remixed_version_does_not_match_by_its_short_title(
    client, queue, http_wire, version
):
    response = await preview_of(
        client,
        queue,
        http_wire,
        lb_track("Debaser", "Pixies", duration=172_000),
        deezer_track(
            f"Debaser {version}",
            "Pixies",
            duration=172,
            title_short="Debaser",
            title_version=version,
        ),
    )

    assert response.status_code == 404


@pytest.mark.parametrize("deezer_artist", ["Ben Böhmer", "Lykke Li", "ben böhmer"])
async def test_a_track_by_several_artists_matches_any_credited_one(
    client, queue, http_wire, deezer_artist
):
    response = await preview_of(
        client,
        queue,
        http_wire,
        lb_track("Beyond Beliefs", "Ben Böhmer feat. Lykke Li", duration=240_000),
        deezer_track("Beyond Beliefs", deezer_artist, duration=240),
    )

    assert response.json() == {"url": PREVIEW}


@pytest.mark.parametrize("deezer_artist", ["Ben", "Böhmer", "Lykke"])
async def test_part_of_a_credited_name_is_not_a_credited_artist(
    client, queue, http_wire, deezer_artist
):
    response = await preview_of(
        client,
        queue,
        http_wire,
        lb_track("Beyond Beliefs", "Ben Böhmer feat. Lykke Li", duration=240_000),
        deezer_track("Beyond Beliefs", deezer_artist, duration=240),
    )

    assert response.status_code == 404


async def test_a_different_title_by_the_same_artist_is_not_picked(client, queue, http_wire):
    response = await preview_of(
        client,
        queue,
        http_wire,
        lb_track("Debaser", "Pixies"),
        deezer_track("Debaser (Live)", "Pixies"),
        deezer_track("Hey", "Pixies"),
    )

    assert response.status_code == 404


async def test_a_result_without_a_preview_is_not_picked(client, queue, http_wire):
    response = await preview_of(
        client,
        queue,
        http_wire,
        lb_track("Debaser", "Pixies"),
        deezer_track("Debaser", "Pixies", preview=""),
    )

    assert response.status_code == 404


async def test_deezer_failing_is_not_the_same_as_no_preview(client, queue, http_wire):
    [track_id] = await track_ids(client, queue, http_wire, [lb_track("Debaser", "Pixies")])
    http_wire.respond(lambda _request: httpx.Response(500))

    response = await client.get(f"/api/discovery/tracks/{track_id}/preview")

    assert response.status_code == 502
