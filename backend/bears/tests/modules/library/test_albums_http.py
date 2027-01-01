"""The album table's endpoints: the paged album list (search, artist filter, Scattered filter)
and one album with its tracks, read from a real music folder after a Library scan."""

import httpx
import pytest
from sqlalchemy.ext.asyncio import async_sessionmaker

from bears.core import jobs as jobs_module
from bears.core.db import get_session, make_engine
from bears.core.library import scan as scan_module
from bears.core.models import Base
from bears.core.tags import TrackTags, write_tags
from bears.main import app


@pytest.fixture
async def session_maker(monkeypatch, tmp_path):
    engine = make_engine(f"sqlite+aiosqlite:///{tmp_path / 'bears.db'}")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    maker = async_sessionmaker(engine, expire_on_commit=False)
    monkeypatch.setattr(jobs_module, "async_session", maker)
    monkeypatch.setattr(scan_module, "async_session", maker)
    yield maker
    await engine.dispose()


@pytest.fixture
def music(tmp_path, monkeypatch):
    root = tmp_path / "music"
    root.mkdir()
    monkeypatch.setattr(scan_module.settings, "library_dir", root)
    return root


@pytest.fixture
async def client(session_maker, music):
    async def _session():
        async with session_maker() as s:
            yield s

    app.dependency_overrides[get_session] = _session
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as c:
        yield c
    app.dependency_overrides.pop(get_session, None)


@pytest.fixture
def track(music, audio_file):
    """Put a tagged track at `relpath` in the music folder."""

    def _make(relpath: str, **tags) -> None:
        write_tags(audio_file("mp3", dest=music / relpath), TrackTags(**tags))

    return _make


async def _albums(client, **params) -> dict:
    response = await client.get("/api/library/albums", params=params)
    assert response.status_code == 200, response.text
    return response.json()


def _titles(page: dict) -> list[str]:
    return [a["album"] for a in page["albums"]]


async def test_albums_come_in_pages_sorted_by_album_artist_year_and_album(client, track) -> None:
    track("b/1.mp3", title="One", album="Zebra", album_artist="Beta", year=2001)
    track("b/2.mp3", title="Two", album="Alpha", album_artist="Beta", year=2005)
    track("b/3.mp3", title="Three", album="Middle", album_artist="Beta", year=2001)
    track("a/1.mp3", title="Four", album="Last", album_artist="Alpha", year=2020)
    track("a/2.mp3", title="Five", album="Last", album_artist="Alpha", year=2020)
    await scan_module.scan_library()

    first = await _albums(client, limit=2)
    second = await _albums(client, limit=2, cursor=first["next_cursor"])

    assert _titles(first) == ["Last", "Middle"]
    assert _titles(second) == ["Zebra", "Alpha"]
    assert second["next_cursor"] is None
    assert first["total"] == 4
    last = first["albums"][0]
    assert (last["album_artist"], last["year"], last["track_count"]) == ("Alpha", 2020, 2)


async def test_two_editions_apart_by_their_release_comment_are_two_albums(client, track) -> None:
    track("a/1.mp3", title="Once", album="Black", album_artist="Pearl Jam")
    track("b/1.mp3", title="Once", album="Black", album_artist="Pearl Jam",
          album_comment="Streaming release")  # fmt: skip
    await scan_module.scan_library()

    page = await _albums(client)

    assert sorted((a["album"], a["album_comment"] or "") for a in page["albums"]) == [
        ("Black", ""),
        ("Black", "Streaming release"),
    ]
    plain = next(a for a in page["albums"] if a["album_comment"] is None)
    one = (await client.get(f"/api/library/albums/{plain['id']}")).json()
    assert one["album_comment"] is None


async def test_search_finds_an_album_by_one_of_its_track_titles(client, track) -> None:
    track("p/1.mp3", title="Debaser", album="Doolittle", album_artist="Pixies")
    track("p/2.mp3", title="Where Is My Mind?", album="Surfer Rosa", album_artist="Pixies")
    track("b/1.mp3", title="Hyperballad", album="Post", album_artist="Björk")
    await scan_module.scan_library()

    assert _titles(await _albums(client, q="where is my")) == ["Surfer Rosa"]
    assert _titles(await _albums(client, q="Björk")) == ["Post"]
    assert _titles(await _albums(client, q="pixies")) == ["Doolittle", "Surfer Rosa"]
    assert _titles(await _albums(client, q="100%")) == []


async def test_artist_filter_matches_a_featured_track_artist_by_whole_name(client, track) -> None:
    track(
        "dp/1.mp3",
        title="Get Lucky",
        artist="Daft Punk feat. Pharrell Williams",
        album="Random Access Memories",
        album_artist="Daft Punk",
    )
    track("dp/2.mp3", title="Contact", artist="Daft Punk", album="Random Access Memories",
          album_artist="Daft Punk")  # fmt: skip
    track("pw/1.mp3", title="Happy", artist="Pharrell Williams", album="Girl",
          album_artist="Pharrell Williams")  # fmt: skip
    track("pw/2.mp3", title="Marilyn Monroe", artist="Pharrell Williams", album="Girl",
          album_artist="Pharrell Williams")  # fmt: skip
    track("other/1.mp3", title="Song", artist="Pharrell Williamson", album="Lookalike")
    track("multi/1.mp3", title="Duet", artist="Somebody & Pharrell",
          artists=("Somebody", "Pharrell Williams"), album="Separate")  # fmt: skip
    await scan_module.scan_library()

    page = await _albums(client, artist="Pharrell Williams")

    assert _titles(page) == ["Random Access Memories", "Girl", "Separate"]
    assert page["artist"] == {"name": "Pharrell Williams", "albums": 3, "tracks": 4}
    assert _titles(await _albums(client, artist="Pharrell")) == []
    assert (await _albums(client))["artist"] is None


async def test_scattered_filter_and_the_folders_of_a_scattered_album(client, track) -> None:
    track("Air/Moon Safari/01.mp3", title="La Femme d'Argent", album="Moon Safari",
          album_artist="Air", track=1)  # fmt: skip
    track("Downloads/02.mp3", title="Sexy Boy", album="Moon Safari", album_artist="Air", track=2)
    track("Air/Talkie Walkie/01.mp3", title="Venus", album="Talkie Walkie", album_artist="Air")
    await scan_module.scan_library()

    everything = await _albums(client)
    scattered = await _albums(client, filter="scattered")

    assert everything["counts"] == {
        "missing": 0, "scattered": 1, "unlinked": 2, "pending_move": 0, "proposed": 0
    }  # fmt: skip
    assert _titles(scattered) == ["Moon Safari"]
    assert scattered["total"] == 1
    album = scattered["albums"][0]
    assert album["scattered"] is True
    detail = (await client.get(f"/api/library/albums/{album['id']}")).json()
    assert detail["scattered_folders"] == ["Air/Moon Safari", "Downloads"]
    assert [t["folder"] for t in detail["tracks"]] == ["Air/Moon Safari", "Downloads"]
    bad = await client.get("/api/library/albums", params={"filter": "nonsense"})
    assert bad.status_code == 422


async def test_an_album_lists_its_tracks_in_disc_and_track_order(client, track) -> None:
    for disc, number, title in ((2, 1, "D2T1"), (1, 2, "D1T2"), (1, 1, "D1T1"), (2, 2, "D2T2")):
        track(f"a/{disc}-{number}.mp3", title=title, artist="A feat. B", album="Double",
              album_artist="A", disc=disc, track=number)  # fmt: skip
    await scan_module.scan_library()
    album_id = (await _albums(client))["albums"][0]["id"]

    detail = (await client.get(f"/api/library/albums/{album_id}")).json()

    assert [t["title"] for t in detail["tracks"]] == ["D1T1", "D1T2", "D2T1", "D2T2"]
    first = detail["tracks"][0]
    assert (first["disc"], first["track"], first["format"]) == (1, 1, "mp3")
    assert first["artist_names"] == ["A", "B"]
    assert first["length"] > 0
    assert detail["scattered_folders"] is None
    assert (await client.get("/api/library/albums/9999")).status_code == 404


async def test_an_album_cover_is_its_folder_cover_and_none_without_one(client, track, music):
    track("with/1.mp3", title="One", album="With Cover", album_artist="X")
    (music / "with/cover.png").write_bytes(b"\x89PNG\r\n\x1a\nfake")
    track("without/1.mp3", title="Two", album="Without Cover", album_artist="X")
    await scan_module.scan_library()
    with_cover, without = (await _albums(client))["albums"]

    found = await client.get(f"/api/library/albums/{with_cover['id']}/cover")
    missing = await client.get(f"/api/library/albums/{without['id']}/cover")

    assert (found.status_code, found.headers["content-type"]) == (200, "image/png")
    assert found.content.startswith(b"\x89PNG")
    assert missing.status_code == 204


async def test_an_album_cover_is_served_only_as_a_jpeg_or_png_and_never_sniffed(
    client, track, music
):
    # A "cover" holding SVG or HTML would run script in Bears' origin if served as such.
    track("svg/1.mp3", title="One", album="Svg Cover", album_artist="X")
    (music / "svg/cover.jpg").write_bytes(b'<svg xmlns="http://www.w3.org/2000/svg"><script/>')
    track("png/1.mp3", title="Two", album="Png Cover", album_artist="X")
    (music / "png/cover.png").write_bytes(b"\x89PNG\r\n\x1a\nfake")
    await scan_module.scan_library()
    albums = {a["album"]: a["id"] for a in (await _albums(client))["albums"]}

    svg = await client.get(f"/api/library/albums/{albums['Svg Cover']}/cover")
    png = await client.get(f"/api/library/albums/{albums['Png Cover']}/cover")

    assert svg.status_code == 204  # as with no cover: the table shows its placeholder
    assert (png.status_code, png.headers["content-type"]) == (200, "image/png")
    assert png.headers["x-content-type-options"] == "nosniff"
