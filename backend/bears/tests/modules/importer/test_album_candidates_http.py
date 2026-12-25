"""HTTP seam: an Incoming album's panel. It offers album Candidates (one per Release: the
Releases its members' own Candidates name, ranked by how many members they hold; then a search
for the members' album; then the Library), chooses the top one, and shows that Release's
tracklist with each file placed on its track (`match_tracks`), Missing tracks, and the files
on no track. Every outbound call is answered by `http_wire`.

Scenario: Pixies' *Doolittle* dropped as a folder, each file identified by AcoustID →
MusicBrainz, whose Candidates name the album and, for some, a compilation."""

import json

import httpx
import mutagen
import pytest
from fastapi import FastAPI
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from bears.core.db import get_session
from bears.core.library import load_tracklist, register_file
from bears.core.library import scan as library_scan
from bears.core.models import Base
from bears.core.tags import TrackTags, write_tags
from bears.modules.importer import album_review, service
from bears.modules.importer.models import IncomingAlbum, PendingImport
from bears.modules.importer.router import router as importer_router

DOOLITTLE = "5b11f4ce-a62d-471e-81fc-a69a8278c7da"
BEST_OF = "9e8d7c6b-5a4f-4e3d-8c2b-1a0f9e8d7c6b"
TITLES = ["Debaser", "Tame", "Wave of Mutilation", "I Bleed"]


@pytest.fixture(autouse=True)
def _fresh_caches():
    album_review.forget_cached()
    yield
    album_review.forget_cached()


@pytest.fixture
async def maker(tmp_path, monkeypatch):
    engine = create_async_engine(f"sqlite+aiosqlite:///{tmp_path / 'bears.db'}")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    maker = async_sessionmaker(engine, expire_on_commit=False)
    monkeypatch.setattr(library_scan, "async_session", maker)
    yield maker
    await engine.dispose()


@pytest.fixture
async def client(maker, tmp_path, monkeypatch):
    import_dir = tmp_path / "import"
    import_dir.mkdir()
    monkeypatch.setattr(service.settings, "import_dir", import_dir)
    monkeypatch.setattr(service.settings, "library_dir", tmp_path / "library")
    app = FastAPI()
    app.include_router(importer_router)

    async def _session():
        async with maker() as s:
            yield s

    app.dependency_overrides[get_session] = _session
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test"
    ) as c:
        c.import_dir = import_dir  # type: ignore[attr-defined]
        yield c


@pytest.fixture
def length(audio_file, tmp_path) -> float:
    """How long the silent test files are, so a Release track can be as long as one."""
    return mutagen.File(audio_file("mp3", tmp_path / "probe.mp3")).info.length


def _candidate(n: int, release: str = DOOLITTLE, **fields) -> dict:
    """A MusicBrainz Candidate naming track `n` (1-based) of `release`."""
    return {
        "id": f"{release[:4]}-{n}",
        "source": "acoustid+musicbrainz",
        "confidence": 0.95,
        "title": TITLES[n - 1],
        "artist": "Pixies",
        "artists": ["Pixies"],
        "album": "Doolittle" if release == DOOLITTLE else "Best of Pixies",
        "album_artist": "Pixies",
        "album_artists": ["Pixies"],
        "track": n,
        "disc": 1,
        "year": 1989 if release == DOOLITTLE else 1997,
        "musicbrainz_trackid": f"rec-{n}",
        "musicbrainz_releasetrackid": f"{release}-rt-{n}",
        "musicbrainz_albumid": release,
        **fields,
    }


async def _album(client, maker, audio_file, files: dict[str, list[dict]], **tags) -> None:
    """Incoming album `a1` in `Pixies/Doolittle/`: one awaiting member per file name, with
    those Candidates and the file's tags (`tags[name]`)."""
    folder = client.import_dir / "Pixies" / "Doolittle"
    rows = []
    for i, (name, candidates) in enumerate(files.items()):
        path = audio_file("mp3", folder / name)
        write_tags(path, TrackTags(**tags.get(name.split(".")[0], {})))
        rows.append(
            PendingImport(
                id=f"p{i + 1}",
                source_path=str(path),
                status="needs_review",
                candidates_json=json.dumps(candidates),
                incoming_album_id="a1",
            )
        )
    async with maker() as s:
        s.add(IncomingAlbum(id="a1", folder=str(folder)))
        s.add_all(rows)
        await s.commit()


def _release(mbid: str, titles: list[str], length: float, **fields) -> dict:
    """A MusicBrainz release lookup reply with these tracks, each `length` long."""
    return {
        "id": mbid,
        "title": "Doolittle",
        "date": "1989-04-17",
        "status": "Official",
        "artist-credit": [{"name": "Pixies", "joinphrase": ""}],
        "release-group": {"primary-type": "Album", "secondary-types": []},
        "media": [
            {
                "position": 1,
                "tracks": [
                    {
                        "id": f"{mbid}-rt-{n}",
                        "position": n,
                        "title": title,
                        "length": round(length * 1000),
                        "artist-credit": [{"name": "Pixies", "joinphrase": ""}],
                        "recording": {"id": f"rec-{n}", "isrcs": []},
                    }
                    for n, title in enumerate(titles, start=1)
                ],
            }
        ],
        **fields,
    }


def _services(lookups: dict[str, dict], mb_search: list[dict] = (), dz_search: list[dict] = ()):
    """MusicBrainz release lookups by id, and the release searches' replies."""

    def reply(request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if request.url.host == "musicbrainz.org" and path.startswith("/ws/2/release/"):
            mbid = path.rsplit("/", 1)[-1]
            if mbid in lookups:
                return httpx.Response(200, json=lookups[mbid])
            return httpx.Response(404, json={"error": "Not Found"})
        if request.url.host == "musicbrainz.org":
            return httpx.Response(200, json={"releases": list(mb_search)})
        return httpx.Response(200, json={"data": list(dz_search), "total": len(dz_search)})

    return reply


async def test_the_release_its_members_name_is_chosen_with_each_file_on_its_track(
    client, maker, audio_file, http_wire, length
) -> None:
    await _album(
        client,
        maker,
        audio_file,
        {"01 - Debaser.mp3": [_candidate(1)], "02 - Tame.mp3": [_candidate(2)]},
    )
    http_wire.respond(_services({DOOLITTLE: _release(DOOLITTLE, TITLES, length)}))

    resp = await client.get("/api/importer/albums/a1")

    assert resp.status_code == 200, resp.text
    album = resp.json()
    top = album["candidates"][0]
    assert (top["source"], top["release_id"], top["held"]) == ("musicbrainz", DOOLITTLE, 2)
    assert album["chosen_id"] == top["id"]
    assert (album["album"], album["album_artist"], album["total"]) == ("Doolittle", "Pixies", 2)
    placed = {(t["position"], t["title"]): t["member_ids"] for t in album["tracks"]}
    assert placed == {
        (1, "Debaser"): ["p1"],
        (2, "Tame"): ["p2"],
        (3, "Wave of Mutilation"): [],
        (4, "I Bleed"): [],
    }
    assert album["not_on_release"] == []


async def test_a_compilation_holding_fewer_files_ranks_below_the_album(
    client, maker, audio_file, http_wire, length
) -> None:
    on_both = {n: [_candidate(n, BEST_OF), _candidate(n)] for n in (1, 2)}
    await _album(
        client,
        maker,
        audio_file,
        {
            "01 - Debaser.mp3": on_both[1],
            "02 - Tame.mp3": on_both[2],
            "03 - Wave of Mutilation.mp3": [_candidate(3)],
        },
    )
    http_wire.respond(_services({DOOLITTLE: _release(DOOLITTLE, TITLES, length)}))

    album = (await client.get("/api/importer/albums/a1")).json()

    ranked = [(c["release_id"], c["held"]) for c in album["candidates"]]
    assert ranked == [(DOOLITTLE, 3), (BEST_OF, 2)]
    assert album["chosen_id"] == f"musicbrainz:{DOOLITTLE}"


async def _choose(maker, release_id: str = DOOLITTLE) -> None:
    async with maker() as s:
        album = await s.get(IncomingAlbum, "a1")
        album.set_state(
            chosen_release={
                "id": f"musicbrainz:{release_id}",
                "source": "musicbrainz",
                "release_id": release_id,
                "origin": "manual",
            }
        )
        await s.commit()


async def test_files_without_release_ids_place_by_number_title_and_length_within_3_s(
    client, maker, audio_file, http_wire, length
) -> None:
    # Tags only, no Candidates. Track 2 on this Release is "Hey" 27 s longer (a live
    # recording); track 3 is "Interlude, Vol. 2" while the file is "Vol. 1".
    titles = ["Debaser", "Hey", "Interlude, Vol. 2"]
    release = _release(DOOLITTLE, titles, length)
    release["media"][0]["tracks"][1]["length"] += 27000
    release["media"][0]["tracks"][0]["length"] += 2500  # a rip 2.5 s off still places
    for track in release["media"][0]["tracks"]:
        track["recording"] = {"id": f"other-{track['position']}", "isrcs": []}
    await _album(
        client,
        maker,
        audio_file,
        {"01.mp3": [], "02.mp3": [], "03.mp3": []},
        **{
            "01": {"title": "Debaser", "track": 1},
            "02": {"title": "Hey", "track": 2},
            "03": {"title": "Interlude, Vol. 1", "track": 3},
        },
    )
    await _choose(maker)
    http_wire.respond(_services({DOOLITTLE: release}))

    album = (await client.get("/api/importer/albums/a1")).json()

    assert [t["member_ids"] for t in album["tracks"]] == [["p1"], [], []]
    assert album["not_on_release"] == ["p2", "p3"]


async def test_two_files_of_one_track_are_both_on_it(
    client, maker, audio_file, http_wire, length
) -> None:
    await _album(
        client,
        maker,
        audio_file,
        {
            "01 - Debaser.mp3": [_candidate(1)],
            "01 - Debaser (copy).mp3": [_candidate(1, id="copy")],
            "02 - Tame.mp3": [_candidate(2)],
        },
    )
    http_wire.respond(_services({DOOLITTLE: _release(DOOLITTLE, TITLES, length)}))

    album = (await client.get("/api/importer/albums/a1")).json()

    assert [sorted(t["member_ids"]) for t in album["tracks"]][:2] == [["p1", "p2"], ["p3"]]
    assert album["not_on_release"] == []


async def test_the_search_for_the_members_album_comes_after_the_named_releases(
    client, maker, audio_file, http_wire, length
) -> None:
    await _album(
        client,
        maker,
        audio_file,
        {"01.mp3": [_candidate(1)], "02.mp3": [_candidate(2)]},
        **{n: {"album": "Doolittle", "album_artist": "Pixies"} for n in ("01", "02")},
    )
    mb_found = {"id": "d0", "title": "Doolittle", "date": "2014-12-01", "status": "Official",
                "country": "XE", "track-count": 15, "artist-credit": [{"name": "Pixies"}],
                "release-group": {"primary-type": "Album"},
                "media": [{"format": "CD"}]}  # fmt: skip
    named_again = {**mb_found, "id": DOOLITTLE, "date": "1989-04-17", "country": "GB"}
    dz_found = {"id": 302127, "title": "Doolittle", "nb_tracks": 15, "record_type": "album",
                "artist": {"name": "Pixies"}, "cover_xl": "https://dz/cover.jpg"}  # fmt: skip
    http_wire.respond(
        _services(
            {DOOLITTLE: _release(DOOLITTLE, TITLES, length)}, [named_again, mb_found], [dz_found]
        )  # fmt: skip
    )

    album = (await client.get("/api/importer/albums/a1")).json()

    searches = {r.url.host: r for r in http_wire.requests if "/ws/2/release/" not in r.url.path}
    mb_query = searches["musicbrainz.org"].url.params["query"]
    assert mb_query == 'artist:"Pixies" AND release:"Doolittle"'
    assert searches["api.deezer.com"].url.params["q"] == 'artist:"Pixies" album:"Doolittle"'
    rows = [(c["id"], c["origin"], c["held"]) for c in album["candidates"]]
    assert rows == [
        (f"musicbrainz:{DOOLITTLE}", "candidates", 2),
        ("musicbrainz:d0", "search", None),
        ("deezer:302127", "search", None),
    ]
    # What the search knows of a named Release fills it in.
    assert album["candidates"][0]["country"] == "GB"
    assert album["candidates"][2]["cover_url"] == "https://dz/cover.jpg"


async def test_a_failing_search_source_is_named_and_the_rest_still_show(
    client, maker, audio_file, http_wire, length
) -> None:
    await _album(client, maker, audio_file, {"01.mp3": [_candidate(1)], "02.mp3": [_candidate(2)]})
    services = _services({DOOLITTLE: _release(DOOLITTLE, TITLES, length)})

    def reply(request: httpx.Request) -> httpx.Response:
        if request.url.host == "api.deezer.com":
            return httpx.Response(500)
        return services(request)

    http_wire.respond(reply)

    album = (await client.get("/api/importer/albums/a1")).json()

    assert album["search_failed"] == ["Couldn't search Deezer."]
    assert album["candidates"][0]["release_id"] == DOOLITTLE


async def test_a_release_whose_tracks_cant_be_fetched_says_so_and_others_stay_choosable(
    client, maker, audio_file, http_wire, length
) -> None:
    await _album(
        client,
        maker,
        audio_file,
        {"01.mp3": [_candidate(1, BEST_OF), _candidate(1)], "02.mp3": [_candidate(2, BEST_OF)]},
    )
    http_wire.respond(_services({DOOLITTLE: _release(DOOLITTLE, TITLES, length)}))

    album = (await client.get("/api/importer/albums/a1")).json()

    assert album["chosen_id"] == f"musicbrainz:{BEST_OF}"
    assert album["tracks"] is None
    assert album["tracklist_error"].startswith(
        "Couldn't get this Release's tracks from MusicBrainz"
    )

    other = next(c for c in album["candidates"] if c["release_id"] == DOOLITTLE)
    chosen = (await client.put("/api/importer/albums/a1/release", json=other)).json()

    assert chosen["chosen_id"] == f"musicbrainz:{DOOLITTLE}"
    assert chosen["tracklist_error"] is None
    # p2 names only the compilation, but its recording is on this Release too.
    assert [t["member_ids"] for t in chosen["tracks"]][:2] == [["p1"], ["p2"]]
    assert chosen["not_on_release"] == []
    # The choice is kept.
    again = (await client.get("/api/importer/albums/a1")).json()
    assert again["chosen_id"] == f"musicbrainz:{DOOLITTLE}"


async def test_members_still_matching_are_counted_and_join_the_ranking_when_done(
    client, maker, audio_file, http_wire, length
) -> None:
    await _album(client, maker, audio_file, {"01.mp3": [_candidate(1)], "02.mp3": [], "03.mp3": []})
    async with maker() as s:
        for pid in ("p2", "p3"):
            (await s.get(PendingImport, pid)).status = "scanning"
        await s.commit()
    http_wire.respond(_services({DOOLITTLE: _release(DOOLITTLE, TITLES, length)}))

    album = (await client.get("/api/importer/albums/a1")).json()
    assert (album["matching"], album["total"], album["candidates"][0]["held"]) == (2, 3, 1)

    async with maker() as s:
        p2 = await s.get(PendingImport, "p2")
        p2.status, p2.candidates_json = "needs_review", json.dumps([_candidate(2)])
        await s.commit()

    album = (await client.get("/api/importer/albums/a1")).json()
    assert (album["matching"], album["candidates"][0]["held"]) == (1, 2)


async def test_a_deezer_candidate_names_its_deezer_album(
    client, maker, audio_file, http_wire, length
) -> None:
    def deezer(n: int) -> dict:
        return {"id": f"dz-{n}", "source": "deezer", "confidence": 0.9, "title": TITLES[n - 1],
                "artist": "Pixies", "album": "Doolittle", "album_artist": "Pixies",
                "deezer_album_id": "302127"}  # fmt: skip

    await _album(
        client, maker, audio_file, {"01.mp3": [deezer(1)], "02.mp3": [deezer(2)]},
        **{f"0{n}": {"title": TITLES[n - 1], "track": n} for n in (1, 2)},
    )  # fmt: skip
    dz_tracks = [{"id": 900 + n, "title": t, "track_position": n, "disk_number": 1,
                  "duration": max(1, round(length)), "isrc": None, "artist": {"name": "Pixies"}}
                 for n, t in enumerate(TITLES, start=1)]  # fmt: skip
    dz_album = {"id": 302127, "title": "Doolittle", "artist": {"name": "Pixies"},
                "release_date": "1989-04-17", "record_type": "album"}  # fmt: skip

    def reply(request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if path == "/album/302127":
            return httpx.Response(200, json=dz_album)
        if path == "/album/302127/tracks":
            return httpx.Response(200, json={"data": dz_tracks, "total": len(dz_tracks)})
        if request.url.host == "musicbrainz.org":
            return httpx.Response(200, json={"releases": []})
        return httpx.Response(200, json={"data": [], "total": 0})

    http_wire.respond(reply)

    album = (await client.get("/api/importer/albums/a1")).json()

    assert (album["chosen_id"], album["candidates"][0]["held"]) == ("deezer:302127", 2)
    assert [t["member_ids"] for t in album["tracks"]] == [["p1"], ["p2"], [], []]


async def test_the_search_box_takes_artist_dash_album_or_a_release_link(
    client, maker, audio_file, http_wire, length
) -> None:
    await _album(client, maker, audio_file, {"01.mp3": [], "02.mp3": []})
    http_wire.respond(_services({DOOLITTLE: _release(DOOLITTLE, TITLES, length)}))

    searched = await client.post(
        "/api/importer/albums/a1/release-search", json={"query": "Pixies - Doolittle"}
    )
    assert searched.status_code == 200, searched.text
    mb = [r for r in http_wire.requests if r.url.path == "/ws/2/release"][-1]
    assert mb.url.params["query"] == 'artist:"Pixies" AND release:"Doolittle"'

    linked = await client.post(
        "/api/importer/albums/a1/release-search",
        json={"query": f"https://musicbrainz.org/release/{DOOLITTLE}"},
    )
    [found] = linked.json()["results"]
    assert (found["id"], found["album"], found["album_artist"], found["track_count"]) == (
        f"musicbrainz:{DOOLITTLE}",
        "Doolittle",
        "Pixies",
        4,
    )
    assert found["origin"] == "manual"


async def test_files_that_fit_a_linked_library_album_are_offered_into_it(
    client, maker, audio_file, http_wire, length, tmp_path
) -> None:
    # Doolittle is in the Library with tracks 3 and 4, linked from its tags, tracklist cached.
    album_tags = {"album": "Doolittle", "album_artist": "Pixies", "artist": "Pixies",
                  "year": 1989, "musicbrainz_albumid": DOOLITTLE}  # fmt: skip
    for n in (3, 4):
        path = audio_file("mp3", tmp_path / "library" / "Pixies" / "Doolittle" / f"0{n}.mp3")
        write_tags(path, TrackTags(**album_tags, title=TITLES[n - 1], track=n,
                                   musicbrainz_releasetrackid=f"{DOOLITTLE}-rt-{n}"))  # fmt: skip
        assert await register_file(path) is not None
    http_wire.respond(_services({DOOLITTLE: _release(DOOLITTLE, TITLES, length)}))
    async with maker() as s:
        await load_tracklist(s, f"mbid:{DOOLITTLE}")
    await _album(
        client,
        maker,
        audio_file,
        {"01.mp3": [], "02.mp3": []},
        **{f"0{n}": {"title": TITLES[n - 1], "track": n} for n in (1, 2)},
    )

    album = (await client.get("/api/importer/albums/a1")).json()

    [into] = album["candidates"]
    assert (into["id"], into["origin"], into["album"], into["held"]) == (
        f"library:mbid:{DOOLITTLE}",
        "library",
        "Doolittle",
        2,
    )
    assert album["chosen_id"] == into["id"]
    assert [t["member_ids"] for t in album["tracks"]] == [["p1"], ["p2"], [], []]


async def test_an_unknown_album_is_404(client) -> None:
    assert (await client.get("/api/importer/albums/nope")).status_code == 404
