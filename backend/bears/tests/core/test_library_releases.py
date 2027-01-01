"""Release links and cached tracklists (`bears.core.library`) on a temp music folder of real
audio files: the scan links albums by their tags' Release id, a linked album's tracklist is fetched
once and cached, and links follow (or drop with) changes made outside Bears."""

import pytest
from sqlalchemy.ext.asyncio import async_sessionmaker

from bears.core.db import make_engine
from bears.core.library import (
    album_key,
    cached_tracklist,
    load_tracklist,
    release_link,
    scan_library,
    set_hand_link,
)
from bears.core.library import scan as scan_module
from bears.core.models import Base
from bears.core.tags import TrackTags, write_tags

MBID = "0e8e6a4b-1b70-4c3e-8a5f-2d6c7f0b1a11"
OTHER_MBID = "5f0d3c2a-9b8e-4c7d-a6b5-1e2f3a4b5c6d"


@pytest.fixture
async def session_maker(monkeypatch, tmp_path):
    engine = make_engine(f"sqlite+aiosqlite:///{tmp_path / 'bears.db'}")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    maker = async_sessionmaker(engine, expire_on_commit=False)
    monkeypatch.setattr(scan_module, "async_session", maker)
    yield maker
    await engine.dispose()


@pytest.fixture
def music(tmp_path, monkeypatch, session_maker):
    root = tmp_path / "music"
    root.mkdir()
    monkeypatch.setattr(scan_module.settings, "library_dir", root)
    return root


@pytest.fixture
def track(music, audio_file):
    def _make(relative: str, **tags):
        path = music / relative
        if not path.exists():
            audio_file("mp3", dest=path)
        write_tags(path, TrackTags(**tags))
        return path

    return _make


def mb_release(mbid: str, titles: list[str]) -> dict:
    """A MusicBrainz release lookup reply with one disc of `titles`."""
    return {
        "id": mbid,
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
                        "length": 180000,
                        "artist-credit": [{"name": "Pixies", "joinphrase": ""}],
                        "recording": {"id": f"rec-{n}", "isrcs": [f"USAAA89000{n:02}"]},
                    }
                    for n, title in enumerate(titles, start=1)
                ],
            }
        ],
    }


async def _link(session_maker, key):
    async with session_maker() as session:
        return await release_link(session, key)


async def _cached(session_maker, key):
    async with session_maker() as session:
        return await cached_tracklist(session, key)


async def _load(session_maker, key, refresh=False):
    async with session_maker() as session:
        return await load_tracklist(session, key, refresh=refresh)


async def test_an_album_whose_files_name_a_release_is_linked_from_its_tags(track, session_maker):
    track("p/01.mp3", title="Debaser", album="Doolittle", artist="Pixies",
          musicbrainz_albumid=MBID.upper())  # fmt: skip
    track("s/01.mp3", title="Alison", album="Souvlaki", artist="Slowdive")

    await scan_library()

    link = await _link(session_maker, f"mbid:{MBID}")
    assert (link.source, link.release_id, link.origin) == ("musicbrainz", MBID, "tags")
    assert await _link(session_maker, album_key(None, "Slowdive", "Souvlaki", None)) is None


async def test_a_tracklist_is_fetched_once_and_then_served_from_the_cache(
    track, session_maker, http_wire
):
    track("p/01.mp3", title="Debaser", album="Doolittle", artist="Pixies", musicbrainz_albumid=MBID)
    await scan_library()
    http_wire.respond(mb_release(MBID, ["Debaser", "Tame"]))
    key = f"mbid:{MBID}"

    first = await _load(session_maker, key)
    second = await _load(session_maker, key)

    assert len(http_wire.requests) == 1
    assert http_wire.request.url.path == f"/ws/2/release/{MBID}"
    assert first == second
    assert (first.title, first.date, first.status, first.type) == (
        "Doolittle", "1989-04-17", "Official", "Album",
    )  # fmt: skip
    tame = first.tracks[1]
    assert (tame.disc, tame.position, tame.title, tame.artist, tame.length) == (
        1, 2, "Tame", "Pixies", 180.0,
    )  # fmt: skip
    assert (tame.recording_id, tame.isrc, tame.release_track_id) == (
        "rec-2",
        "USAAA8900002",
        "rt-2",
    )

    await _load(session_maker, key, refresh=True)
    assert len(http_wire.requests) == 2


async def test_a_deezer_tracklist_comes_from_the_album_and_its_tracks(
    track, session_maker, http_wire
):
    track("s/01.mp3", title="Alison", album="Souvlaki", artist="Slowdive")
    await scan_library()
    key = album_key(None, "Slowdive", "Souvlaki", None)
    async with session_maker() as session:
        await set_hand_link(session, key, "deezer", "302127")

    def reply(request):
        import httpx

        if request.url.path.endswith("/tracks"):
            return httpx.Response(200, json={"data": [{
                "id": 3135556, "title": "Alison", "duration": 230, "track_position": 1,
                "disk_number": 1, "isrc": "GBAJE9300001", "artist": {"name": "Slowdive"},
            }]})  # fmt: skip
        return httpx.Response(
            200, json={"title": "Souvlaki", "release_date": "1993-05-17", "record_type": "album"}
        )

    http_wire.respond(reply)

    tracklist = await _load(session_maker, key)

    assert (tracklist.title, tracklist.date, tracklist.status, tracklist.type) == (
        "Souvlaki", "1993-05-17", None, "album",
    )  # fmt: skip
    (alison,) = tracklist.tracks
    assert (alison.title, alison.artist, alison.length, alison.isrc) == (
        "Alison", "Slowdive", 230.0, "GBAJE9300001",
    )  # fmt: skip
    assert (alison.recording_id, alison.release_track_id) == (None, "3135556")


async def test_a_hand_link_never_overrides_the_tags(track, session_maker):
    track("p/01.mp3", title="Debaser", album="Doolittle", artist="Pixies", musicbrainz_albumid=MBID)
    await scan_library()

    async with session_maker() as session:
        with pytest.raises(ValueError):
            await set_hand_link(session, f"mbid:{MBID}", "deezer", "1")

    assert (await _link(session_maker, f"mbid:{MBID}")).origin == "tags"


async def test_an_outside_change_of_release_id_moves_the_link_and_clears_the_cache(
    track, session_maker, http_wire
):
    tags = {"album": "Doolittle", "artist": "Pixies"}
    track("p/01.mp3", title="Debaser", musicbrainz_albumid=MBID, **tags)
    track("p/02.mp3", title="Tame", musicbrainz_albumid=MBID, **tags)
    await scan_library()
    http_wire.respond(mb_release(MBID, ["Debaser", "Tame"]))
    await _load(session_maker, f"mbid:{MBID}")

    track("p/01.mp3", title="Debaser", musicbrainz_albumid=OTHER_MBID, **tags)
    track("p/02.mp3", title="Tame", musicbrainz_albumid=OTHER_MBID, **tags)
    await scan_library()

    assert await _link(session_maker, f"mbid:{MBID}") is None
    link = await _link(session_maker, f"mbid:{OTHER_MBID}")
    assert (link.release_id, link.origin) == (OTHER_MBID, "tags")
    assert await _cached(session_maker, f"mbid:{OTHER_MBID}") is None


async def test_a_hand_link_follows_an_outside_album_rename(track, session_maker, http_wire):
    track("p/01.mp3", title="Debaser", album="Dolittle", artist="Pixies")
    track("p/02.mp3", title="Tame", album="Dolittle", artist="Pixies")
    await scan_library()
    old_key = album_key(None, "Pixies", "Dolittle", None)
    async with session_maker() as session:
        await set_hand_link(session, old_key, "musicbrainz", MBID)
    http_wire.respond(mb_release(MBID, ["Debaser", "Tame"]))
    await _load(session_maker, old_key)

    track("p/01.mp3", title="Debaser", album="Doolittle", artist="Pixies")
    track("p/02.mp3", title="Tame", album="Doolittle", artist="Pixies")
    await scan_library()

    new_key = album_key(None, "Pixies", "Doolittle", None)
    link = await _link(session_maker, new_key)
    assert (link.source, link.release_id, link.origin) == ("musicbrainz", MBID, "hand")
    assert (await _cached(session_maker, new_key)).title == "Doolittle"
    assert await _link(session_maker, old_key) is None


async def test_a_hand_link_is_dropped_when_the_album_splits(track, session_maker):
    track("p/01.mp3", title="Debaser", album="Dolittle", artist="Pixies")
    track("p/02.mp3", title="Tame", album="Dolittle", artist="Pixies")
    await scan_library()
    old_key = album_key(None, "Pixies", "Dolittle", None)
    async with session_maker() as session:
        await set_hand_link(session, old_key, "musicbrainz", MBID)

    track("p/01.mp3", title="Debaser", album="Doolittle", artist="Pixies")
    track("p/02.mp3", title="Tame", album="Doolittle (Remaster)", artist="Pixies")
    await scan_library()

    assert await _link(session_maker, album_key(None, "Pixies", "Doolittle", None)) is None
    assert (
        await _link(session_maker, album_key(None, "Pixies", "Doolittle (Remaster)", None)) is None
    )


async def test_a_hand_link_is_dropped_when_the_album_merges_into_another(track, session_maker):
    track("p/01.mp3", title="Debaser", album="Dolittle", artist="Pixies")
    track("q/01.mp3", title="Tame", album="Doolittle", artist="Pixies")
    await scan_library()
    old_key = album_key(None, "Pixies", "Dolittle", None)
    async with session_maker() as session:
        await set_hand_link(session, old_key, "musicbrainz", MBID)

    track("p/01.mp3", title="Debaser", album="Doolittle", artist="Pixies")
    await scan_library()

    assert await _link(session_maker, album_key(None, "Pixies", "Doolittle", None)) is None


async def test_an_album_removed_outside_takes_its_link_and_tracklist_with_it(
    track, session_maker, http_wire
):
    path = track("s/01.mp3", title="Alison", album="Souvlaki", artist="Slowdive")
    await scan_library()
    key = album_key(None, "Slowdive", "Souvlaki", None)
    async with session_maker() as session:
        await set_hand_link(session, key, "musicbrainz", MBID)
    http_wire.respond(mb_release(MBID, ["Alison"]))
    await _load(session_maker, key)

    path.unlink()
    await scan_library()
    # The same album coming back is a new album: no link, nothing cached.
    track("s/01.mp3", title="Alison", album="Souvlaki", artist="Slowdive")
    await scan_library()

    assert await _link(session_maker, key) is None
    assert await _cached(session_maker, key) is None
