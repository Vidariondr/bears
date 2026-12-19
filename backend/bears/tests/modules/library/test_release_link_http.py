"""Linking an unlinked album to a Release by hand (Find Release): the search over MusicBrainz and
Deezer ranked by fit, the preview of a result's tracklist against the album's tracks, a pasted
release link, Link and Unlink. Every outbound call is answered by `http_wire`."""

import httpx
import pytest
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from bears.core import http
from bears.core import jobs as jobs_module
from bears.core.db import get_session
from bears.core.library import scan as scan_module
from bears.core.models import Base
from bears.core.tags import TrackTags, write_tags
from bears.main import app

MBID = "5b11f4ce-a62d-471e-81fc-a69a8278c7da"
TAGGED_MBID = "0e8e6a4b-1b70-4c3e-8a5f-2d6c7f0b1a11"


@pytest.fixture
async def session_maker(monkeypatch, tmp_path):
    engine = create_async_engine(f"sqlite+aiosqlite:///{tmp_path / 'bears.db'}")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    maker = async_sessionmaker(engine, expire_on_commit=False)
    monkeypatch.setattr(jobs_module, "async_session", maker)
    monkeypatch.setattr(scan_module, "async_session", maker)
    yield maker
    await engine.dispose()


@pytest.fixture
async def client(session_maker, tmp_path, monkeypatch):
    root = tmp_path / "music"
    root.mkdir()
    monkeypatch.setattr(scan_module.settings, "library_dir", root)

    async def _session():
        async with session_maker() as s:
            yield s

    app.dependency_overrides[get_session] = _session
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as c:
        yield c
    app.dependency_overrides.pop(get_session, None)


@pytest.fixture
def track(tmp_path, audio_file):
    def _make(relpath: str, **tags) -> None:
        write_tags(audio_file("mp3", dest=tmp_path / "music" / relpath), TrackTags(**tags))

    return _make


async def _album(client, name: str) -> dict:
    page = (await client.get("/api/library/albums", params={"q": name})).json()
    return next(a for a in page["albums"] if a["album"] == name)


async def _doolittle(client, track, numbers=(1, 2, 3)) -> dict:
    """An unlinked album of a few tracks from 1989."""
    for n in numbers:
        track(f"pixies/{n:02}.mp3", title=f"Song {n}", track=n, album="Doolittle",
              album_artist="Pixies", artist="Pixies", year=1989)  # fmt: skip
    await scan_module.scan_library()
    return await _album(client, "Doolittle")


def _mb_release(mbid, *, tracks, date=None, status="Official", title="Doolittle") -> dict:
    """One release in a MusicBrainz release search reply."""
    return {
        "id": mbid,
        "title": title,
        "status": status,
        "date": date,
        "country": "GB",
        "artist-credit": [{"name": "Pixies", "artist": {"name": "Pixies"}}],
        "release-group": {"primary-type": "Album"},
        "track-count": tracks,
        "media": [{"format": "CD", "track-count": tracks}],
    }


def _dz_album(album_id, *, tracks, title="Doolittle") -> dict:
    return {
        "id": album_id,
        "title": title,
        "nb_tracks": tracks,
        "record_type": "album",
        "artist": {"name": "Pixies"},
    }


def _searches(mb_releases: list[dict], dz_albums: list[dict]):
    def reply(request: httpx.Request) -> httpx.Response:
        if request.url.host == "musicbrainz.org":
            return httpx.Response(200, json={"releases": mb_releases})
        return httpx.Response(200, json={"data": dz_albums, "total": len(dz_albums)})

    return reply


async def test_search_asks_both_sources_with_fielded_queries(client, track, http_wire):
    album = await _doolittle(client, track)
    http_wire.respond(_searches([], []))

    response = await client.post(
        f"/api/library/albums/{album['id']}/release-search",
        json={"artist": 'The "Pixies"', "album": "Doolittle"},
    )

    assert response.status_code == 200, response.text
    by_host = {r.url.host: r for r in http_wire.requests}
    assert set(by_host) == {"musicbrainz.org", "api.deezer.com"}
    assert by_host["musicbrainz.org"].url.path == "/ws/2/release"
    assert (
        by_host["musicbrainz.org"].url.params["query"]
        == 'artist:"The \\"Pixies\\"" AND release:"Doolittle"'
    )
    assert by_host["api.deezer.com"].url.path == "/search/album"
    deezer_q = by_host["api.deezer.com"].url.params["q"]
    assert deezer_q == 'artist:"The \\"Pixies\\"" album:"Doolittle"'


async def test_search_defaults_to_the_albums_own_artist_and_title(client, track, http_wire):
    album = await _doolittle(client, track)
    http_wire.respond(_searches([], []))

    response = await client.post(f"/api/library/albums/{album['id']}/release-search", json={})

    assert response.status_code == 200, response.text
    assert (response.json()["artist"], response.json()["album"]) == ("Pixies", "Doolittle")
    mb = next(r for r in http_wire.requests if r.url.host == "musicbrainz.org")
    assert mb.url.params["query"] == 'artist:"Pixies" AND release:"Doolittle"'


async def test_results_are_ranked_by_track_count_then_date_then_status(client, track, http_wire):
    album = await _doolittle(client, track)  # 3 files, 1989
    http_wire.respond(
        _searches(
            [
                _mb_release("short", tracks=2, date="1989"),
                _mb_release("long", tracks=9, date="1989"),
                _mb_release("reissue", tracks=3, date="2014-12-01"),
                _mb_release("bootleg", tracks=3, date="1989", status="Bootleg"),
                _mb_release("original", tracks=3, date="1989-04-17"),
            ],
            [_dz_album(106387, tracks=3)],
        )
    )

    response = await client.post(f"/api/library/albums/{album['id']}/release-search", json={})

    results = response.json()["results"]
    assert [r["release_id"] for r in results] == [
        "original",  # 3 tracks, 1989, Official
        "bootleg",  # 3 tracks, 1989, not Official
        "reissue",  # 3 tracks, 25 years off
        "106387",  # 3 tracks, Deezer's search gives no date
        "long",  # more tracks than files: Missing tracks, still fits
        "short",  # fewer tracks than files: last
    ]
    first = results[0]
    assert first == {
        "source": "musicbrainz",
        "release_id": "original",
        "url": "https://musicbrainz.org/release/original",
        "title": "Doolittle",
        "artist": "Pixies",
        "date": "1989-04-17",
        "country": "GB",
        "format": "CD",
        "track_count": 3,
        "status": "Official",
        "type": "Album",
    }
    deezer = results[3]
    assert (deezer["source"], deezer["url"], deezer["track_count"], deezer["type"]) == (
        "deezer",
        "https://www.deezer.com/album/106387",
        3,
        "album",
    )
    assert response.json()["failed"] == []


async def test_a_busy_musicbrainz_says_so_and_deezer_results_still_show(client, track, http_wire):
    album = await _doolittle(client, track)

    def reply(request: httpx.Request) -> httpx.Response:
        if request.url.host == "musicbrainz.org":
            raise http.ServiceBusy("gave up waiting for a turn at the service", request=request)
        return httpx.Response(200, json={"data": [_dz_album(1, tracks=3)]})

    http_wire.respond(reply)

    response = await client.post(f"/api/library/albums/{album['id']}/release-search", json={})

    assert response.status_code == 200
    assert [r["source"] for r in response.json()["results"]] == ["deezer"]
    assert response.json()["failed"] == ["MusicBrainz is busy, try again."]


async def test_searches_run_as_calls_the_user_is_waiting_on(client, track, http_wire, monkeypatch):
    album = await _doolittle(client, track)
    seen = []
    real_send = http._PacedClient.send

    async def send(self, request, **kwargs):
        seen.append(http._user_waiting.get())
        return await real_send(self, request, **kwargs)

    monkeypatch.setattr(http._PacedClient, "send", send)
    http.set_pacing(http.Pacing(min_interval_s={"musicbrainz": 0.0, "deezer": 0.0}))
    http_wire.respond(_searches([], []))

    await client.post(f"/api/library/albums/{album['id']}/release-search", json={})

    assert seen == [True, True]


def _mb_lookup(titles: list[str]) -> dict:
    """A MusicBrainz release lookup: one disc of 1-second tracks."""
    return {
        "id": MBID,
        "title": "Doolittle",
        "date": "1989-04-17",
        "status": "Official",
        "release-group": {"primary-type": "Album"},
        "media": [
            {
                "position": 1,
                "tracks": [
                    {
                        "id": f"rt-{n}",
                        "position": n,
                        "title": title,
                        "length": 1000,
                        "recording": {"id": f"rec-{n}"},
                    }  # fmt: skip
                    for n, title in enumerate(titles, start=1)
                ],
            }
        ],
    }


FOUR = ["Song 1", "Song 2", "Song 3", "Song 4"]


async def test_preview_pairs_the_releases_tracks_with_the_albums(client, track, http_wire):
    track("pixies/bonus.mp3", title="Demo", album="Doolittle", album_artist="Pixies", year=1989)
    album = await _doolittle(client, track, numbers=(1, 2, 3))
    http_wire.respond(_mb_lookup(FOUR))

    response = await client.post(
        f"/api/library/albums/{album['id']}/release-preview",
        json={"source": "musicbrainz", "release_id": MBID},
    )

    assert response.status_code == 200, response.text
    preview = response.json()
    assert (preview["source"], preview["release_id"]) == ("musicbrainz", MBID)
    assert preview["url"] == f"https://musicbrainz.org/release/{MBID}"
    assert (preview["title"], preview["date"]) == ("Doolittle", "1989-04-17")
    paired = [(t["title"], t["track_id"] is not None) for t in preview["tracks"]]
    assert paired == [("Song 1", True), ("Song 2", True), ("Song 3", True), ("Song 4", False)]
    assert (preview["matched"], preview["total"]) == (3, 4)
    detail = (await client.get(f"/api/library/albums/{album['id']}")).json()
    demo = next(t["id"] for t in detail["tracks"] if t["title"] == "Demo")
    assert preview["unmatched_track_ids"] == [demo]
    # A preview links nothing.
    assert detail["release"] is None


@pytest.mark.parametrize(
    ("pasted", "source", "release_id", "path"),
    [
        (f"https://musicbrainz.org/release/{MBID}", "musicbrainz", MBID, f"/ws/2/release/{MBID}"),
        (
            f"https://beta.musicbrainz.org/release/{MBID.upper()}/discids",
            "musicbrainz",
            MBID,
            f"/ws/2/release/{MBID}",
        ),  # fmt: skip
        (f"  {MBID}  ", "musicbrainz", MBID, f"/ws/2/release/{MBID}"),
        (
            "https://www.deezer.com/en/album/106387?utm_source=x",
            "deezer",
            "106387",
            "/album/106387",
        ),  # fmt: skip
        ("deezer.com/album/106387", "deezer", "106387", "/album/106387"),
        ("106387", "deezer", "106387", "/album/106387"),
    ],
)
async def test_a_pasted_release_link_previews_that_release(
    client, track, http_wire, pasted, source, release_id, path
):
    album = await _doolittle(client, track)

    def reply(request: httpx.Request) -> httpx.Response:
        if request.url.host == "musicbrainz.org":
            return httpx.Response(200, json=_mb_lookup(FOUR))
        if request.url.path.endswith("/tracks"):
            return httpx.Response(200, json={"data": []})
        return httpx.Response(200, json={"id": 106387, "title": "Doolittle"})

    http_wire.respond(reply)

    response = await client.post(
        f"/api/library/albums/{album['id']}/release-preview", json={"ref": pasted}
    )

    assert response.status_code == 200, response.text
    assert (response.json()["source"], response.json()["release_id"]) == (source, release_id)
    assert http_wire.requests[0].url.path == path


@pytest.mark.parametrize(
    "pasted",
    [
        "https://musicbrainz.org/release-group/5b11f4ce-a62d-471e-81fc-a69a8278c7da",
        "https://open.spotify.com/album/1",
        "Doolittle",
    ],
)
async def test_a_pasted_link_that_isnt_a_release_is_refused(client, track, pasted):
    album = await _doolittle(client, track)

    response = await client.post(
        f"/api/library/albums/{album['id']}/release-preview", json={"ref": pasted}
    )

    assert response.status_code == 422
    assert response.json()["detail"] == "That isn't a MusicBrainz or Deezer release link."


async def test_link_then_unlink_round_trip(client, track, http_wire):
    album = await _doolittle(client, track)
    http_wire.respond(_mb_lookup(FOUR))

    linked = await client.put(
        f"/api/library/albums/{album['id']}/release",
        json={"source": "musicbrainz", "release_id": MBID},
    )

    assert linked.status_code == 200, linked.text
    body = linked.json()
    assert (body["origin"], body["matched"], body["total"]) == ("hand", 3, 4)
    detail = (await client.get(f"/api/library/albums/{album['id']}")).json()
    assert detail["release"] == {"source": "musicbrainz", "release_id": MBID, "origin": "hand"}
    row = await _album(client, "Doolittle")
    assert (row["release_source"], row["release_track_count"], row["missing_count"]) == (
        "musicbrainz",
        4,
        1,
    )
    calls = len(http_wire.requests)
    cached = await client.get(f"/api/library/albums/{album['id']}/release")
    assert cached.status_code == 200
    assert len(http_wire.requests) == calls  # Link cached the tracklist

    unlinked = await client.delete(f"/api/library/albums/{album['id']}/release")

    assert unlinked.status_code == 204
    detail = (await client.get(f"/api/library/albums/{album['id']}")).json()
    assert detail["release"] is None
    row = await _album(client, "Doolittle")
    assert (row["release_source"], row["release_track_count"], row["missing_count"]) == (
        None,
        None,
        None,
    )
    assert (await client.get(f"/api/library/albums/{album['id']}/release")).status_code == 404
    again = await client.delete(f"/api/library/albums/{album['id']}/release")
    assert again.status_code == 404


async def test_a_release_that_cant_be_fetched_isnt_linked(client, track, http_wire):
    album = await _doolittle(client, track)
    http_wire.respond(lambda request: httpx.Response(404, json={"error": "Not Found"}))

    response = await client.put(
        f"/api/library/albums/{album['id']}/release",
        json={"source": "musicbrainz", "release_id": MBID},
    )

    assert response.status_code == 502
    assert response.json()["detail"] == "Couldn't load the Release."
    assert (await client.get(f"/api/library/albums/{album['id']}")).json()["release"] is None


async def test_a_busy_source_says_so_in_the_preview(client, track, http_wire):
    album = await _doolittle(client, track)

    def busy(request: httpx.Request) -> httpx.Response:
        raise http.ServiceBusy("gave up", request=request)

    http_wire.respond(busy)

    response = await client.post(
        f"/api/library/albums/{album['id']}/release-preview",
        json={"source": "musicbrainz", "release_id": MBID},
    )

    assert response.status_code == 503
    assert response.json()["detail"] == "MusicBrainz is busy, try again."


async def test_an_album_linked_by_its_tags_cant_be_linked_or_unlinked(client, track, http_wire):
    track("tagged/01.mp3", title="One", track=1, album="Tagged", album_artist="X",
          musicbrainz_albumid=TAGGED_MBID)  # fmt: skip
    await scan_module.scan_library()
    album = await _album(client, "Tagged")

    preview = await client.post(
        f"/api/library/albums/{album['id']}/release-preview",
        json={"source": "musicbrainz", "release_id": MBID},
    )
    linked = await client.put(
        f"/api/library/albums/{album['id']}/release",
        json={"source": "deezer", "release_id": "1"},
    )
    unlinked = await client.delete(f"/api/library/albums/{album['id']}/release")

    message = "This album's Release comes from its files' tags."
    assert (preview.status_code, preview.json()["detail"]) == (409, message)
    assert (linked.status_code, linked.json()["detail"]) == (409, message)
    assert (unlinked.status_code, unlinked.json()["detail"]) == (409, message)
    assert http_wire.requests == []
    detail = (await client.get(f"/api/library/albums/{album['id']}")).json()
    assert detail["release"] == {
        "source": "musicbrainz",
        "release_id": TAGGED_MBID,
        "origin": "tags",
    }


async def test_unknown_album_is_404(client):
    ref = {"source": "deezer", "release_id": "1"}
    responses = [
        await client.post("/api/library/albums/999/release-search", json={}),
        await client.post("/api/library/albums/999/release-preview", json=ref),
        await client.put("/api/library/albums/999/release", json=ref),
        await client.delete("/api/library/albums/999/release"),
    ]
    assert [r.status_code for r in responses] == [404, 404, 404, 404]
