"""HTTP seam: Library Candidates. When an Incoming track's recording is on a linked Library
album's Release (its cached tracklist), the importer offers "Into *Discovery* (your Library)" on
top of the list, saying whether it fills a Missing track or duplicates one, with tags that make
the track join that album. Scenario: "One More Time" arrives as the 2000 single; *Discovery* is in
the Library, linked, with track 1 missing."""

import json

import httpx
import mutagen
import pytest
from fastapi import FastAPI
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from bears.core.db import get_session
from bears.core.library import LibraryAlbum, LibraryTrack, load_tracklist, register_file
from bears.core.library import scan as library_scan
from bears.core.models import Base
from bears.core.tags import TrackTags, read_tags, write_tags
from bears.modules.importer import service
from bears.modules.importer.models import PendingImport
from bears.modules.importer.router import router as importer_router
from bears.tests.modules.importer.set_aside_area import set_aside_files

DISCOVERY = "6c2d8a5e-1f0b-4d7a-9c3e-2b1a0f9e8d7c"
DISCOVERY_KEY = f"mbid:{DISCOVERY}"
COMPILATION = "9e8d7c6b-5a4f-4e3d-8c2b-1a0f9e8d7c6b"

ALBUM_TAGS = {
    "album": "Discovery",
    "album_artist": "Daft Punk",
    "album_artists": ("Daft Punk",),
    "artist": "Daft Punk",
    "year": 2001,
    "musicbrainz_albumid": DISCOVERY,
}

# The 2000 single, as a MusicBrainz Candidate names it.
SINGLE = {
    "id": "single",
    "source": "musicbrainz",
    "confidence": 0.9,
    "title": "One More Time",
    "artist": "Daft Punk",
    "artists": ["Daft Punk"],
    "album": "One More Time",
    "album_artist": "Daft Punk",
    "album_artists": ["Daft Punk"],
    "track": 1,
    "disc": 1,
    "year": 2000,
    "musicbrainz_trackid": "rec-omt",
    "musicbrainz_releasetrackid": "single-rt-1",
    "musicbrainz_albumid": "0a1b2c3d-0000-4000-8000-000000000001",
    "release_type": "Single",
}


def release_reply(
    mbid: str,
    *,
    title: str = "Discovery",
    date: str = "2001-03-07",
    primary: str = "Album",
    secondary: tuple[str, ...] = (),
    one_more_time: dict | None = None,
) -> dict:
    """A MusicBrainz release lookup reply: One More Time, Aerodynamic, Digital Love."""
    omt = {"id": "rec-omt", "isrcs": ["GBDUW0000059"], **(one_more_time or {})}
    tracks = [
        ("One More Time", omt, 320000),
        ("Aerodynamic", {"id": "rec-aero", "isrcs": []}, 212000),
        ("Digital Love", {"id": "rec-dl", "isrcs": []}, 301000),
    ]
    return {
        "id": mbid,
        "title": title,
        "date": date,
        "status": "Official",
        "release-group": {"primary-type": primary, "secondary-types": list(secondary)},
        "media": [
            {
                "position": 1,
                "tracks": [
                    {
                        "id": f"{mbid}-rt-{n}",
                        "position": n,
                        "title": name,
                        "length": length,
                        "artist-credit": [{"name": "Daft Punk", "joinphrase": ""}],
                        "recording": recording,
                    }
                    for n, (name, recording, length) in enumerate(tracks, start=1)
                ],
            }
        ],
    }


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
def library_dir(tmp_path, monkeypatch):
    library = tmp_path / "library"
    library.mkdir()
    monkeypatch.setattr(service.settings, "library_dir", library)
    return library


@pytest.fixture(autouse=True)
def _no_navidrome(monkeypatch):
    async def _start_scan(self):
        return None

    monkeypatch.setattr(service.NavidromeClient, "start_scan", _start_scan)


@pytest.fixture
async def client(maker, library_dir, tmp_path, monkeypatch):
    import_dir = tmp_path / "import"
    import_dir.mkdir()
    monkeypatch.setattr(service.settings, "import_dir", import_dir)
    app = FastAPI()
    app.include_router(importer_router)

    async def _session():
        async with maker() as s:
            yield s

    app.dependency_overrides[get_session] = _session
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test"
    ) as c:
        yield c


@pytest.fixture
def library_track(library_dir, audio_file):
    async def _make(relative: str, **tags):
        path = audio_file("flac", library_dir / relative)
        write_tags(path, TrackTags(**tags))
        assert await register_file(path) is not None
        return path

    return _make


@pytest.fixture
def linked_album(library_track, maker, http_wire):
    """A Library album with its tracks 2 and 3 (track 1 missing, unless `with_track_1`), linked
    from its tags to `mbid` and its tracklist cached from `reply`."""

    async def _make(mbid=DISCOVERY, reply=None, folder="Daft Punk/Discovery", **album):
        tags = {**ALBUM_TAGS, "musicbrainz_albumid": mbid, **album}
        with_track_1 = tags.pop("with_track_1", False)
        numbered = [(2, "Aerodynamic"), (3, "Digital Love")]
        if with_track_1:
            numbered.insert(0, (1, "One More Time"))
        for n, title in numbered:
            await library_track(
                f"{folder}/{n:02} - {title}.flac",
                **tags,
                title=title,
                track=n,
                musicbrainz_releasetrackid=f"{mbid}-rt-{n}",
            )
        http_wire.respond(reply or release_reply(mbid))
        async with maker() as session:
            await load_tracklist(session, f"mbid:{mbid}")

    return _make


@pytest.fixture
def incoming(maker, tmp_path, audio_file):
    """An Incoming track awaiting review: a real file with `tags`, and these Candidates."""

    async def _make(candidates, **tags):
        path = audio_file("flac", tmp_path / "import" / "omt.flac")
        write_tags(path, TrackTags(**tags))
        async with maker() as s:
            s.add(
                PendingImport(
                    id="p1",
                    source_path=str(path),
                    status="needs_review",
                    candidates_json=json.dumps(candidates),
                )
            )
            await s.commit()
        return path

    return _make


async def _candidates(client):
    response = await client.get("/api/importer/pending/p1")
    assert response.status_code == 200
    return response.json()["candidates"]


async def test_a_single_whose_recording_is_on_a_linked_album_fills_its_missing_track(
    client, maker, linked_album, incoming
):
    await linked_album()
    await incoming([SINGLE], title="One More Time", artist="Daft Punk")

    candidates = await _candidates(client)

    assert [c["source"] for c in candidates] == ["library", "musicbrainz"]
    fit = candidates[0]
    assert fit["album"] == "Discovery"
    assert (fit["disc"], fit["track"]) == (1, 1)
    assert fit["library_fit"] == {
        "kind": "fills",
        "probable": False,
        "album": "Discovery",
        "disc": 1,
        "track": 1,
        "discs": 1,
        "requested": False,
        "length_differs": False,
        "present_track_id": None,
        "track_album": None,
    }

    response = await client.post(
        "/api/importer/pending/p1/accept", json={"candidate_id": fit["id"]}
    )

    assert response.status_code == 200, response.text
    tags = response.json()["final_tags"]
    assert {k: tags[k] for k in ("album", "album_artist", "year", "musicbrainz_albumid")} == {
        "album": "Discovery",
        "album_artist": "Daft Punk",
        "year": 2001,
        "musicbrainz_albumid": DISCOVERY,
    }
    assert tags["album_artists"] == ["Daft Punk"]
    # The tracklist's disc, though the album's tracks have none (issue 39 leaves a fill's be).
    assert (tags["disc"], tags["track"]) == (1, 1)
    assert tags["musicbrainz_releasetrackid"] == f"{DISCOVERY}-rt-1"
    assert (tags["title"], tags["artist"], tags["musicbrainz_trackid"]) == (
        "One More Time",
        "Daft Punk",
        "rec-omt",
    )
    assert tags["artists"] == ["Daft Punk"]
    async with maker() as s:
        album = await s.scalar(select(LibraryAlbum).where(LibraryAlbum.key == DISCOVERY_KEY))
    assert (album.track_count, album.missing_count) == (3, 0)


async def test_the_library_candidate_keeps_its_id_across_serves(client, linked_album, incoming):
    await linked_album()
    await incoming([SINGLE])

    first, second = await _candidates(client), await _candidates(client)

    assert first[0]["id"] == second[0]["id"]


async def test_a_recording_the_album_already_has_is_a_duplicate_and_accept_still_works(
    client, linked_album, incoming
):
    await linked_album(with_track_1=True)
    await incoming([SINGLE])

    fit = (await _candidates(client))[0]

    assert fit["library_fit"]["kind"] == "duplicate"
    assert (fit["library_fit"]["disc"], fit["library_fit"]["track"]) == (1, 1)
    # It lands on the library file's own path: the usual Replace prompt, then Replace.
    body = {"candidate_id": fit["id"]}
    response = await client.post("/api/importer/pending/p1/accept", json=body)
    assert response.status_code == 409
    assert "already in your library" in response.json()["detail"]
    response = await client.post("/api/importer/pending/p1/accept", json={**body, "force": True})
    assert response.status_code == 200, response.text


async def test_an_isrc_alone_is_enough_to_fit(client, linked_album, incoming):
    await linked_album()
    deezer = {**SINGLE, "id": "dz", "source": "deezer", "musicbrainz_trackid": None,
              "isrc": "gbduw0000059"}  # fmt: skip
    await incoming([deezer])

    fit = (await _candidates(client))[0]

    assert fit["source"] == "library"
    assert fit["library_fit"]["probable"] is False


async def test_the_file_s_own_isrc_counts_for_every_candidate(client, linked_album, incoming):
    await linked_album()
    itunes = {**SINGLE, "id": "it", "source": "itunes", "musicbrainz_trackid": None}
    path = await incoming([itunes])
    audio = mutagen.File(path)  # write_tags never writes an ISRC
    audio["isrc"] = "GBDUW0000059"
    audio.save()

    assert (await _candidates(client))[0]["source"] == "library"


@pytest.mark.parametrize(("release_length_ms", "fits"), [(3000, True), (3200, False)])
async def test_a_title_alone_probably_fits_within_three_seconds(
    client, linked_album, incoming, release_length_ms, fits
):
    # The Incoming file is 0.1 s long: 2.9 s off fits, 3.1 s off doesn't.
    reply = release_reply(DISCOVERY, one_more_time={"id": "other-rec", "isrcs": []})
    reply["media"][0]["tracks"][0]["length"] = release_length_ms
    await linked_album(reply=reply)
    itunes = {**SINGLE, "id": "it", "source": "itunes", "title": "one more  TIME",
              "musicbrainz_trackid": None}  # fmt: skip
    await incoming([itunes])

    candidates = await _candidates(client)

    if fits:
        assert candidates[0]["source"] == "library"
        assert candidates[0]["library_fit"]["probable"] is True
        assert candidates[0]["confidence"] < 1
    else:
        assert [c["source"] for c in candidates] == ["itunes"]


async def test_an_unlinked_album_never_fits(client, library_track, incoming):
    # Discovery in the Library by name only: no Release id, no hand link, nothing cached.
    for n, title in [(2, "Aerodynamic"), (3, "Digital Love")]:
        await library_track(
            f"Daft Punk/Discovery/{n:02}.flac",
            **{**ALBUM_TAGS, "musicbrainz_albumid": None},
            title=title,
            track=n,
        )
    await incoming([SINGLE])

    assert [c["source"] for c in await _candidates(client)] == ["musicbrainz"]


async def test_a_no_match_row_fits_by_its_own_tags(client, linked_album, incoming):
    await linked_album()
    tags_only = {"id": "tags", "source": "tags-only", "confidence": 0.1,
                 "title": "One More Time", "artist": "Daft Punk", "album": "One More Time",
                 "album_artist": "Daft Punk", "musicbrainz_trackid": "rec-omt"}  # fmt: skip
    await incoming([tags_only], title="One More Time", artist="Daft Punk",
                   musicbrainz_trackid="rec-omt")  # fmt: skip

    candidates = await _candidates(client)

    assert [c["source"] for c in candidates] == ["library", "tags-only"]
    fit = candidates[0]
    assert (fit["title"], fit["artist"], fit["album"], fit["track"]) == (
        "One More Time", "Daft Punk", "Discovery", 1,
    )  # fmt: skip


async def test_a_row_without_candidates_fits_by_the_file_s_tags(client, linked_album, incoming):
    await linked_album()
    await incoming([], title="One More Time", artist="Daft Punk", musicbrainz_trackid="rec-omt")

    candidates = await _candidates(client)

    assert [(c["source"], c["title"]) for c in candidates] == [("library", "One More Time")]


async def test_fills_come_before_duplicates_and_albums_before_compilations(
    client, linked_album, incoming
):
    best_of = "0f1e2d3c-4b5a-4968-8776-655443322110"
    # A 1999 compilation that lacks it, a 1998 album that already has it, and Discovery (2001).
    await linked_album(
        mbid=COMPILATION,
        folder="VA/Club Hits",
        album="Club Hits",
        album_artist="Various Artists",
        reply=release_reply(COMPILATION, title="Club Hits", date="1999",
                            secondary=("Compilation",)),
    )  # fmt: skip
    await linked_album(
        mbid=best_of,
        folder="Daft Punk/Best Of",
        album="Best Of",
        with_track_1=True,
        reply=release_reply(best_of, title="Best Of", date="1998"),
    )
    await linked_album()
    await incoming([SINGLE])

    candidates = await _candidates(client)

    assert [(c["album"], c["library_fit"]["kind"]) for c in candidates[:3]] == [
        ("Discovery", "fills"),
        ("Club Hits", "fills"),
        ("Best Of", "duplicate"),
    ]
    assert candidates[1]["release_type"] == "Compilation"
    assert candidates[3]["source"] == "musicbrainz"


async def test_a_fill_lands_in_the_album_s_own_folder_not_the_layout_folder(
    client, linked_album, incoming, library_dir
):
    await linked_album(folder="Daft Punk/2001 - Discovery")
    await incoming([SINGLE])
    fit = (await _candidates(client))[0]

    response = await client.post(
        "/api/importer/pending/p1/accept", json={"candidate_id": fit["id"]}
    )

    assert response.status_code == 200, response.text
    assert response.json()["library_path"] == str(
        library_dir / "Daft Punk/2001 - Discovery/01 - One More Time.flac"
    )
    assert not (library_dir / "Daft Punk/Discovery").exists()


async def test_a_duplicate_replaces_the_library_file_wherever_it_is(
    client, linked_album, incoming, library_dir
):
    await linked_album(with_track_1=True, folder="Daft Punk/2001 - Discovery")
    old = library_dir / "Daft Punk/2001 - Discovery/01 - One More Time.flac"
    await incoming([SINGLE])
    body = {"candidate_id": (await _candidates(client))[0]["id"]}
    before = old.read_bytes()

    conflict = await client.post("/api/importer/pending/p1/accept", json=body)
    replaced = await client.post("/api/importer/pending/p1/accept", json={**body, "force": True})

    assert conflict.status_code == 409
    assert str(old) in conflict.json()["detail"]
    assert replaced.status_code == 200, replaced.text
    assert replaced.json()["library_path"] == str(old)
    assert not (library_dir / "Daft Punk/Discovery").exists()  # no second copy in the library
    # A Replace of the same format keeps the old file in the set-aside area (importer-backlog 53).
    assert old.read_bytes() != before
    assert set_aside_files() == {old.name: before}


async def test_a_duplicate_of_another_format_takes_the_library_file_s_place(
    client, maker, linked_album, library_dir, tmp_path, audio_file, monkeypatch
):
    monkeypatch.setattr(service.settings, "db_path", tmp_path / "state" / "bears.db")
    await linked_album(with_track_1=True)
    old = library_dir / "Daft Punk/Discovery/01 - One More Time.flac"
    async with maker() as s:
        track_id = (await s.scalar(select(LibraryTrack).where(LibraryTrack.path == str(old)))).id
    path = audio_file("mp3", tmp_path / "import" / "omt.mp3")
    async with maker() as s:
        s.add(
            PendingImport(
                id="p1",
                source_path=str(path),
                status="needs_review",
                candidates_json=json.dumps([SINGLE]),
            )
        )
        await s.commit()
    body = {"candidate_id": (await _candidates(client))[0]["id"]}

    conflict = await client.post("/api/importer/pending/p1/accept", json=body)
    replaced = await client.post("/api/importer/pending/p1/accept", json={**body, "force": True})

    assert conflict.status_code == 409
    assert str(old) in conflict.json()["detail"]
    assert replaced.status_code == 200, replaced.text
    new = old.with_suffix(".mp3")
    assert replaced.json()["library_path"] == str(new)
    assert new.exists() and not old.exists()
    async with maker() as s:
        row = await s.scalar(select(LibraryTrack).where(LibraryTrack.path == str(new)))
    assert row.id == track_id  # the same Library track, its history kept


async def test_an_album_without_album_artist_gives_the_fill_navidrome_s_album_artist(
    client, linked_album, incoming
):
    # Navidrome names such an album after its first artist, and so does the fill's album artist.
    await linked_album(album_artist=None, album_artists=None, artist="Daft Punk feat. Romanthony")
    await incoming([SINGLE])

    fit = (await _candidates(client))[0]

    assert fit["source"] == "library"
    assert (fit["album_artist"], fit["album_artists"]) == ("Daft Punk", [])


# A Library Candidate by album name: a Library album by the same album artist whose name is the
# track's album without its edition suffix, or the same name on another Release (issues 01, 29).

DOOLITTLE_TRACK = {"album": "Doolittle", "album_artist": "Pixies", "artist": "Pixies", "year": 1989}


def _edition(album: str, **fields) -> dict:
    """A MusicBrainz Candidate for "Here Comes Your Man" on another edition of Doolittle."""
    return {
        "id": "edition",
        "source": "musicbrainz",
        "confidence": 0.9,
        "title": "Here Comes Your Man",
        "artist": "Pixies",
        "album": album,
        "album_artist": "Pixies",
        "track": 7,
        "disc": 1,
        "year": 2014,
        "musicbrainz_trackid": "rec-hcym",
        "musicbrainz_albumid": "5b6c7d8e-0000-4000-8000-000000000001",
        **fields,
    }


OTHER = {"id": "other", "source": "itunes", "confidence": 0.5, "title": "Here Comes Your Man",
         "artist": "Pixies", "album": "Wave of Mutilation", "album_artist": "Pixies"}  # fmt: skip


@pytest.fixture
async def doolittle(library_track):
    """Doolittle by Pixies in the Library, unlinked, in a folder the layout wouldn't pick."""
    await library_track("Pixies/1989 Doolittle/01 - Debaser.flac", **DOOLITTLE_TRACK,
                        title="Debaser", track=1)  # fmt: skip


async def test_a_suffixed_edition_is_offered_the_library_album_of_that_name_second(
    client, doolittle, incoming, library_dir
):
    await incoming([_edition("Doolittle (Remastered)"), OTHER])

    candidates = await _candidates(client)

    assert [c["id"] for c in candidates][::2] == ["edition", "other"]
    near = candidates[1]
    assert near["source"] == "library"
    assert (near["album"], near["album_artist"], near["year"]) == ("Doolittle", "Pixies", 1989)
    # Doolittle's Debaser has no disc, so neither will it (issue 39).
    assert (near["title"], near["track"], near["disc"]) == ("Here Comes Your Man", 7, None)
    assert near["musicbrainz_albumid"] is None
    assert near["fits_existing_album"] is True
    assert near["library_fit"]["kind"] == "joins"
    assert near["library_fit"]["track_album"] == "Doolittle (Remastered)"
    assert near["confidence"] < 0.5
    assert near["id"] == (await _candidates(client))[1]["id"]

    response = await client.post(
        "/api/importer/pending/p1/accept", json={"candidate_id": near["id"]}
    )

    assert response.status_code == 200, response.text
    assert response.json()["library_path"] == str(
        library_dir / "Pixies/1989 Doolittle/07 - Here Comes Your Man.flac"
    )
    tags = response.json()["final_tags"]
    assert (tags["album"], tags["album_artist"], tags["year"]) == ("Doolittle", "Pixies", 1989)
    assert tags.get("musicbrainz_albumid") is None


@pytest.mark.parametrize("album", ["Doolittle - 2009 Remaster", "doolittle [Deluxe Edition]"])
async def test_dashed_and_other_edition_suffixes_match_too(client, doolittle, incoming, album):
    await incoming([_edition(album), OTHER])

    near = (await _candidates(client))[1]

    assert (near["source"], near["album"]) == ("library", "Doolittle")
    assert near["library_fit"]["track_album"] == album


@pytest.mark.parametrize(
    "edition",
    [
        _edition("Doolittle (Remastered)", album_artist="Frank Black", artist="Frank Black"),
        _edition("Doolittle Live"),
        _edition("Doolittle", musicbrainz_albumid=None),  # already joins it: an Existing album
    ],
    ids=["another album artist", "no bracket or dash", "same album key"],
)
async def test_no_offer_for_an_album_that_isn_t_the_same_by_name(
    client, doolittle, incoming, edition
):
    await incoming([edition, OTHER])

    assert [c["id"] for c in await _candidates(client)] == ["edition", "other"]


@pytest.mark.parametrize(
    ("library_album", "track_album"),
    [
        ("Greatest Hits - Vol. 1", "Greatest Hits - Vol. 2"),
        ("Greatest Hits (Part 1)", "Greatest Hits (Part 2)"),
        ("Greatest Hits", "Greatest Hits (Disc 2)"),
    ],
)
async def test_no_offer_for_another_volume_or_part_of_the_album(
    client, library_track, incoming, library_album, track_album
):
    # The dropped suffix numbers another album, not an edition (a 4-digit year is an edition).
    await library_track("Pixies/Greatest Hits/01 - Debaser.flac",
                        **{**DOOLITTLE_TRACK, "album": library_album}, title="Debaser",
                        track=1)  # fmt: skip
    await incoming([_edition(track_album), OTHER])

    assert [c["id"] for c in await _candidates(client)] == ["edition", "other"]


async def test_a_joining_track_whose_number_is_taken_is_warned_about(client, doolittle, incoming):
    await incoming([_edition("Doolittle (Remastered)", title="Debaser", track=1), OTHER])

    near = (await _candidates(client))[1]

    assert near["library_fit"]["kind"] == "joins"
    assert [t["title"] for t in near["existing_album_tracks"]] == ["Debaser"]
    assert near["track_number_taken"] is True


async def test_no_offer_for_the_album_the_file_s_own_tags_already_join(client, doolittle, incoming):
    await incoming([_edition("Doolittle (Remastered)"), OTHER], **DOOLITTLE_TRACK,
                   title="Here Comes Your Man")  # fmt: skip

    assert [c["id"] for c in await _candidates(client)] == ["edition", "other"]


async def test_no_second_offer_for_an_album_a_recording_already_fits(
    client, linked_album, incoming
):
    await linked_album()
    await incoming([{**SINGLE, "album": "Discovery (Deluxe)"}])

    candidates = await _candidates(client)

    assert [(c["source"], c["album"]) for c in candidates] == [
        ("library", "Discovery"),
        ("musicbrainz", "Discovery (Deluxe)"),
    ]
    assert candidates[0]["library_fit"]["kind"] == "fills"


SLIP_TRACK = {"album": "The Slip", "album_artist": "Nine Inch Nails",
              "artist": "Nine Inch Nails", "year": 2008}  # fmt: skip


def _slip_release(album_id: str, **fields) -> dict:
    return {
        "id": album_id[:8],
        "source": "musicbrainz",
        "confidence": 0.9,
        "title": "Discipline",
        "artist": "Nine Inch Nails",
        "album": "The Slip",
        "album_artist": "Nine Inch Nails",
        "track": 2,
        "disc": 1,
        "year": 2008,
        "musicbrainz_albumid": album_id,
        **fields,
    }


async def test_another_release_of_an_equally_named_album_is_offered_once_and_joins_it(
    client, library_track, incoming, library_dir
):
    # Issue 29: The Slip in the Library without a Release id; the track's only Candidates are
    # two Releases of it, each with its own MusicBrainz Album Id.
    await library_track("Nine Inch Nails/The Slip/01 - 999,999.flac", **SLIP_TRACK,
                        title="999,999", track=1)  # fmt: skip
    releases = [
        _slip_release("12b57d46-0000-4000-8000-000000000001"),
        _slip_release("d3252f73-0000-4000-8000-000000000002", year=2009),
    ]
    await incoming(releases, musicbrainz_albumid=releases[0]["musicbrainz_albumid"])

    candidates = await _candidates(client)

    assert [c["source"] for c in candidates] == ["musicbrainz", "library", "musicbrainz"]
    assert not any(c["fits_existing_album"] for c in candidates if c["source"] != "library")
    near = candidates[1]
    assert near["album"] == "The Slip"
    assert near["library_fit"]["kind"] == "joins"
    assert near["library_fit"]["track_album"] == "The Slip"

    response = await client.post(
        "/api/importer/pending/p1/accept", json={"candidate_id": near["id"]}
    )

    assert response.status_code == 200, response.text
    assert response.json()["library_path"] == str(
        library_dir / "Nine Inch Nails/The Slip/02 - Discipline.flac"
    )
    assert response.json()["final_tags"].get("musicbrainz_albumid") is None
    path = library_dir / "Nine Inch Nails/The Slip/02 - Discipline.flac"
    assert read_tags(path).musicbrainz_albumid is None  # so its album key is the Library album's


async def _preview(client, candidate_id):
    response = await client.post(
        "/api/importer/pending/p1/library-target", json={"candidate_id": candidate_id}
    )
    assert response.status_code == 200, response.text
    return response.json()["target_path"]


async def test_into_a_library_album_without_discs_a_disc_1_track_is_written_without_one(
    client, library_track, incoming, library_dir
):
    # Issue 39's steps: Square Wave, tagged disc 1, goes "Into Waveforms (your Library)", whose
    # only track has no disc. Navidrome would split them into "Disc 0" and "Disc 1".
    waveforms = {"album": "Waveforms", "album_artist": "The Oscillators",
                 "artist": "The Oscillators"}  # fmt: skip
    await library_track("The Oscillators/Waveforms/01 - Pure Tone.flac", **waveforms,
                        title="Pure Tone", track=1)  # fmt: skip
    file_tags = {**waveforms, "album": "Waveforms (Remastered)", "title": "Square Wave",
                 "track": 3, "disc": 1}  # fmt: skip
    await incoming([{"id": "tags", "source": "tags-only", "confidence": 0.3, **file_tags}],
                   **file_tags)  # fmt: skip
    expected = library_dir / "The Oscillators/Waveforms/03 - Square Wave.flac"

    near = (await _candidates(client))[1]

    assert near["library_fit"]["kind"] == "joins"
    # What the tag comparison shows: no disc, the file's own removed (not kept).
    assert (near["disc"], near["disc_cleared"], near["disc_warning"]) == (None, True, None)
    assert await _preview(client, near["id"]) == str(expected)

    response = await client.post(
        "/api/importer/pending/p1/accept", json={"candidate_id": near["id"]}
    )

    assert response.status_code == 200, response.text
    assert response.json()["library_path"] == str(expected)
    assert response.json()["final_tags"].get("disc") is None
    assert read_tags(expected).disc is None


async def test_a_candidate_joining_a_one_disc_existing_album_takes_its_disc(
    client, doolittle, incoming
):
    await incoming([_edition("Doolittle", musicbrainz_albumid=None, disc=2), OTHER])

    joining = (await _candidates(client))[0]

    assert joining["fits_existing_album"] is True
    assert (joining["disc"], joining["disc_cleared"]) == (None, True)


async def test_a_track_without_a_disc_joining_a_two_disc_album_is_warned_about(
    client, library_track, incoming
):
    for disc, title in ((1, "Debaser"), (2, "Tame")):
        await library_track(f"Pixies/1989 Doolittle/{disc}-01 - {title}.flac",
                            **DOOLITTLE_TRACK, title=title, track=1, disc=disc)  # fmt: skip
    await incoming([_edition("Doolittle (Remastered)", disc=None), OTHER])

    near = (await _candidates(client))[1]

    warning = (
        "“Here Comes Your Man” has no disc number, so Navidrome will show it as Disc 0 in "
        "“Doolittle”. Set one in the track's Disc field after the move."
    )
    assert (near["disc"], near["disc_warning"]) == (None, warning)
    response = await client.post(
        "/api/importer/pending/p1/accept", json={"candidate_id": near["id"]}
    )
    assert response.status_code == 200, response.text
    assert warning in response.json()["warning"]


@pytest.mark.parametrize(
    ("own", "disc", "cleared"),
    [(2, 2, False), (1, None, True)],
    ids=["another disc of the release stays", "disc 1 agrees with the album's blank"],
)
async def test_on_the_release_the_album_is_keyed_by_only_blank_and_disc_1_agree(
    client, library_track, incoming, own, disc, cleared
):
    # The album is keyed by the Candidate's Release id: a disc it has no track on yet is that
    # Release's next disc, not a stray one.
    album_id = "5b6c7d8e-0000-4000-8000-000000000001"
    await library_track("Pixies/Doolittle/01 - Debaser.flac", **DOOLITTLE_TRACK,
                        title="Debaser", track=1, musicbrainz_albumid=album_id)  # fmt: skip
    await incoming([_edition("Doolittle", disc=own, musicbrainz_albumid=album_id)])

    joining = (await _candidates(client))[0]

    assert joining["fits_existing_album"] is True
    assert (joining["disc"], joining["disc_cleared"]) == (disc, cleared)
