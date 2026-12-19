"""Link all albums: the job proposing a Release for every unlinked album it is confident about,
and the review that turns proposals into links ("Link checked"). MusicBrainz and Deezer are
answered by a fake catalogue on `http_wire`."""

from dataclasses import dataclass, field

import httpx
import pytest
from sqlalchemy import update
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from bears.core import jobs as jobs_module
from bears.core.db import get_session
from bears.core.library import scan as scan_module
from bears.core.models import Base, Job
from bears.core.tags import TrackTags, write_tags
from bears.main import app, job_queue
from bears.modules.library import link_all


@pytest.fixture
async def session_maker(monkeypatch, tmp_path):
    engine = create_async_engine(f"sqlite+aiosqlite:///{tmp_path / 'bears.db'}")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    maker = async_sessionmaker(engine, expire_on_commit=False)
    for module in (jobs_module, scan_module, link_all):
        monkeypatch.setattr(module, "async_session", maker)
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


@pytest.fixture
def album(track):
    """An unlinked album: files numbered `numbers`, titled "Song <n>"."""

    def _make(name: str, numbers, artist: str = "Band", year: int | None = None) -> None:
        for n in numbers:
            track(f"{artist}/{name}/{n:02}.mp3", title=f"Song {n}", track=n, album=name,
                  album_artist=artist, artist=artist, year=year)  # fmt: skip

    return _make


@dataclass
class Release:
    id: str
    album: str
    tracks: int
    status: str | None = "Official"
    date: str | None = None
    recordings: str = "rec"  # recording ids are "<recordings>-<n>"


@dataclass
class Catalogue:
    """MusicBrainz and Deezer as the job sees them: searches by album title, lookups by id."""

    musicbrainz: list[Release] = field(default_factory=list)
    deezer: list[Release] = field(default_factory=list)

    def _mb_tracklist(self, r: Release) -> dict:
        return {
            "id": r.id,
            "title": r.album,
            "date": r.date,
            "status": r.status,
            "release-group": {"primary-type": "Album"},
            "media": [
                {
                    "position": 1,
                    "tracks": [
                        {
                            "id": f"{r.id}-t{n}",
                            "position": n,
                            "title": f"Song {n}",
                            "length": 1000,
                            "recording": {"id": f"{r.recordings}-{n}"},
                        }
                        for n in range(1, r.tracks + 1)
                    ],
                }
            ],
        }

    def reply(self, request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if request.url.host == "musicbrainz.org":
            if path == "/ws/2/release":
                query = request.url.params["query"]
                found = [r for r in self.musicbrainz if f'release:"{r.album}"' in query]
                return httpx.Response(
                    200,
                    json={
                        "releases": [
                            {
                                "id": r.id,
                                "title": r.album,
                                "status": r.status,
                                "date": r.date,
                                "track-count": r.tracks,
                            }  # fmt: skip
                            for r in found
                        ]
                    },
                )
            release = next(r for r in self.musicbrainz if path == f"/ws/2/release/{r.id}")
            return httpx.Response(200, json=self._mb_tracklist(release))
        if path == "/search/album":
            query = request.url.params["q"]
            found = [r for r in self.deezer if f'album:"{r.album}"' in query]
            return httpx.Response(
                200,
                json={
                    "data": [
                        {"id": int(r.id), "title": r.album, "nb_tracks": r.tracks} for r in found
                    ]
                },  # fmt: skip
            )
        release = next(r for r in self.deezer if path.startswith(f"/album/{r.id}"))
        if path.endswith("/tracks"):
            tracks = [
                {
                    "id": n,
                    "title": f"Song {n}",
                    "track_position": n,
                    "disk_number": 1,
                    "duration": 1,
                    "isrc": f"{release.recordings}-{n}",
                }  # fmt: skip
                for n in range(1, release.tracks + 1)
            ]
            return httpx.Response(200, json={"data": tracks})
        return httpx.Response(200, json={"id": int(release.id), "title": release.album})


async def _run_link_all(client, retry_skipped: bool = False) -> None:
    started = await client.post("/api/library/link-all", json={"retry_skipped": retry_skipped})
    assert started.status_code == 200, started.text
    while await job_queue._run_once():
        pass


async def _albums(client, *filters: str) -> dict[str, dict]:
    page = (await client.get("/api/library/albums", params={"filter": list(filters)})).json()
    return {a["album"]: a for a in page["albums"]}


async def test_a_partial_album_gets_the_standard_edition_not_the_deluxe(client, album, http_wire):
    album("Fourteen", range(1, 9))  # 8 of the standard edition's 10 tracks
    await scan_module.scan_library()
    catalogue = Catalogue(
        musicbrainz=[Release("deluxe", "Fourteen", 14), Release("standard", "Fourteen", 10)]
    )
    http_wire.respond(catalogue.reply)

    await _run_link_all(client)

    albums = await _albums(client, "proposed")
    proposal = albums["Fourteen"]["proposal"]
    assert (proposal["kind"], proposal["source"], proposal["release_id"]) == (
        "confident",
        "musicbrainz",
        "standard",
    )
    assert (proposal["editions"], proposal["missing_count"]) == (1, 2)
    assert albums["Fourteen"]["release_source"] is None  # proposed, not linked
    assert not any(r.url.host == "api.deezer.com" for r in http_wire.requests)


async def test_identical_editions_collapse_to_one(client, album, http_wire):
    album("Doolittle", range(1, 4), year=1989)
    await scan_module.scan_library()
    catalogue = Catalogue(
        musicbrainz=[
            Release("remaster", "Doolittle", 3, date="2014-12-01"),
            Release("original", "Doolittle", 3, date="1989-04-17"),
            Release("bootleg", "Doolittle", 3, status="Bootleg", date="1989"),
        ]
    )
    http_wire.respond(catalogue.reply)

    await _run_link_all(client)

    proposal = (await _albums(client, "proposed"))["Doolittle"]["proposal"]
    assert (proposal["release_id"], proposal["editions"]) == ("original", 3)


async def test_fitting_releases_with_different_recordings_are_ambiguous(client, album, http_wire):
    album("Live", range(1, 4))
    await scan_module.scan_library()
    catalogue = Catalogue(
        musicbrainz=[
            Release("night-one", "Live", 3, recordings="one"),
            Release("night-two", "Live", 3, recordings="two"),
        ]
    )
    http_wire.respond(catalogue.reply)

    await _run_link_all(client)

    row = (await _albums(client, "proposed"))["Live"]
    assert row["proposal"]["kind"] == "ambiguous"
    assert row["proposal"]["release_id"] is None
    detail = (await client.get(f"/api/library/albums/{row['id']}/proposal")).json()
    assert detail["preview"] is None
    assert {r["release_id"] for r in detail["results"]} == {"night-one", "night-two"}
    # Deezer was tried too (MusicBrainz had no confident match), and has none.
    assert any(r.url.host == "api.deezer.com" for r in http_wire.requests)
    linked = await client.post("/api/library/proposals/link", json={"album_ids": [row["id"]]})
    assert linked.json() == {"linked": []}  # chosen by hand only


async def test_no_musicbrainz_match_falls_back_to_deezer(client, album, http_wire):
    album("Obscure", range(1, 4))
    await scan_module.scan_library()
    catalogue = Catalogue(
        # Too short for the album's files: not even looked up.
        musicbrainz=[Release("single", "Obscure", 1)],
        deezer=[Release("302127", "Obscure", 3)],
    )
    http_wire.respond(catalogue.reply)

    await _run_link_all(client)

    row = (await _albums(client, "proposed"))["Obscure"]
    assert (row["proposal"]["source"], row["proposal"]["release_id"]) == ("deezer", "302127")
    detail = (await client.get(f"/api/library/albums/{row['id']}/proposal")).json()
    assert detail["preview"]["matched"] == 3


async def test_a_tried_album_is_skipped_until_retried(client, album, http_wire):
    album("Nowhere", range(1, 3))
    await scan_module.scan_library()
    http_wire.respond(Catalogue().reply)

    await _run_link_all(client)
    assert (await _albums(client, "proposed")) == {}
    state = (await client.get("/api/library/link-all")).json()
    assert (state["running"], state["proposed"], state["skipped"]) == (False, 0, 1)
    sent = len(http_wire.requests)

    await _run_link_all(client)
    assert len(http_wire.requests) == sent  # skipped: nothing asked

    await _run_link_all(client, retry_skipped=True)
    assert len(http_wire.requests) > sent


async def test_cancel_stops_between_albums_and_a_restart_resumes(client, album, http_wire):
    for name in ("Alpha", "Beta", "Gamma"):
        album(name, range(1, 3))
    await scan_module.scan_library()
    catalogue = Catalogue(
        musicbrainz=[Release(n.lower(), n, 2) for n in ("Alpha", "Beta", "Gamma")]
    )

    def reply(request: httpx.Request) -> httpx.Response:
        if "Alpha" in str(request.url):  # cancel while the first album is being looked up
            for job_id in list(job_queue._running):
                job_queue.cancel(job_id)
        return catalogue.reply(request)

    http_wire.respond(reply)
    await _run_link_all(client)

    assert set(await _albums(client, "proposed")) == {"Alpha"}
    # As if the app stopped mid-run: the job is queued again at the next start.
    async with link_all.async_session() as session:
        await session.execute(update(Job).values(status="queued"))
        await session.commit()
    http_wire.requests.clear()
    while await job_queue._run_once():
        pass

    assert set(await _albums(client, "proposed")) == {"Alpha", "Beta", "Gamma"}
    assert not any("Alpha" in str(r.url) for r in http_wire.requests)


async def test_link_checked_links_only_the_checked_rows(client, album, http_wire):
    for name in ("Alpha", "Beta"):
        album(name, range(1, 3))
    await scan_module.scan_library()
    catalogue = Catalogue(musicbrainz=[Release(n.lower(), n, 3) for n in ("Alpha", "Beta")])
    http_wire.respond(catalogue.reply)
    await _run_link_all(client)
    alpha = (await _albums(client, "proposed"))["Alpha"]
    http_wire.requests.clear()

    response = await client.post("/api/library/proposals/link", json={"album_ids": [alpha["id"]]})

    assert response.json() == {
        "linked": [
            {
                "album_id": alpha["id"],
                "release_source": "musicbrainz",
                "release_track_count": 3,
                "missing_count": 1,
            }  # fmt: skip
        ]
    }
    assert http_wire.requests == []  # the stored tracklist is cached, not fetched again
    albums = await _albums(client)
    assert albums["Alpha"]["release_source"] == "musicbrainz"
    assert albums["Alpha"]["proposal"] is None
    assert albums["Beta"]["release_source"] is None
    assert set(await _albums(client, "proposed")) == {"Beta"}


async def test_a_retag_after_proposing_drops_the_proposal(client, album, track, http_wire):
    album("Alpha", range(1, 3))
    await scan_module.scan_library()
    http_wire.respond(Catalogue(musicbrainz=[Release("alpha", "Alpha", 2)]).reply)
    await _run_link_all(client)
    assert set(await _albums(client, "proposed")) == {"Alpha"}

    track("Band/Alpha/02.mp3", title="Renamed", track=2, album="Alpha", album_artist="Band",
          artist="Band")  # fmt: skip
    await scan_module.scan_library()

    assert await _albums(client, "proposed") == {}
    state = (await client.get("/api/library/link-all")).json()
    assert (state["proposed"], state["skipped"]) == (0, 0)  # the next run tries it again
