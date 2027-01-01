"""Albums without a MusicBrainz album id are grouped by their release comment too, as Navidrome's
default album PID does (`albumversion`, #24): the key rule, and what a scan makes of it."""

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker

from bears.core.db import make_engine
from bears.core.library import LibraryAlbum, album_key, album_key_of, register_file, scan_library
from bears.core.library import scan as scan_module
from bears.core.library.grouping import AlbumTrack, summarise_album
from bears.core.models import Base
from bears.core.tags import TrackTags, write_tags

MBID = "0e8e6a4b-1b70-4c3e-8a5f-2d6c7f0b1a11"


def _key(**tags) -> str:
    return album_key_of(TrackTags(album="Black", album_artist="Pearl Jam", **tags))


def test_a_release_comment_splits_two_editions_without_an_album_id():
    assert _key(album_comment="Streaming release") != _key(album_comment="")
    assert _key(album_comment="Streaming release") != _key()


def test_case_and_spacing_in_the_comment_dont_split_an_album():
    assert _key(album_comment="Streaming release") == _key(album_comment="  streaming   RELEASE ")


@pytest.mark.parametrize("comment", ["", "   ", "\t", None])
def test_no_comment_keeps_the_key_from_before_comments_counted(comment):
    # The key before #24: album artist and album only.
    assert _key(album_comment=comment) == "tags:pearl jam\x1fblack"


def test_with_an_album_id_the_comment_plays_no_part():
    assert _key(musicbrainz_albumid=MBID, album_comment="Streaming release") == f"mbid:{MBID}"
    assert _key(musicbrainz_albumid=MBID) == f"mbid:{MBID}"


def test_album_key_takes_the_comment_after_the_album():
    assert album_key(None, "Pearl Jam", "Black", "Streaming release") == _key(
        album_comment="Streaming release"
    )
    assert album_key(None, "Pearl Jam", "Black", None) == _key()


def test_an_album_shows_its_most_common_comment():
    def track(path: str, comment: str | None) -> AlbumTrack:
        return AlbumTrack(path, 1, "Black", "Pearl Jam", 1991, album_comment=comment)

    summary = summarise_album(
        [track("a/1", "Streaming release"), track("a/2", "Streaming release"), track("a/3", "CD")]
    )
    assert summary.album_comment == "Streaming release"
    assert summarise_album([track("a/1", None), track("a/2", "  ")]).album_comment is None


# --- The scan ---------------------------------------------------------------------------------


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
        write_tags(path, TrackTags(album="Black", album_artist="Pearl Jam", **tags))
        return path

    return _make


async def _albums(session_maker) -> dict[str, LibraryAlbum]:
    async with session_maker() as session:
        return {a.key: a for a in await session.scalars(select(LibraryAlbum))}


async def test_a_scan_makes_two_albums_of_two_editions_and_each_carries_its_comment(
    track, session_maker
):
    track("a/01.mp3", title="Once")
    track("a/02.mp3", title="Alive", album_comment="")
    track("b/01.mp3", title="Once", album_comment="Streaming release")
    track("b/02.mp3", title="Alive", album_comment="streaming  release")

    await scan_library()

    albums = await _albums(session_maker)
    assert {key: (a.track_count, a.album_comment) for key, a in albums.items()} == {
        "tags:pearl jam\x1fblack": (2, None),
        "tags:pearl jam\x1fblack\x1fstreaming release": (2, "Streaming release"),
    }


async def test_an_album_with_an_album_id_shows_its_comment_but_stays_one_album(
    track, session_maker
):
    track("a/01.mp3", title="Once", musicbrainz_albumid=MBID, album_comment="Streaming release")
    track("a/02.mp3", title="Alive", musicbrainz_albumid=MBID)

    await scan_library()

    albums = await _albums(session_maker)
    assert [(a.key, a.track_count, a.album_comment) for a in albums.values()] == [
        (f"mbid:{MBID}", 2, "Streaming release")
    ]


async def test_writing_a_comment_moves_the_track_to_another_album(track, session_maker):
    path = track("a/01.mp3", title="Once")
    track("a/02.mp3", title="Alive")
    await scan_library()

    write_tags(
        path, TrackTags(album="Black", album_artist="Pearl Jam", title="Once", album_comment="CD")
    )
    await register_file(path)

    albums = await _albums(session_maker)
    assert {key: a.track_count for key, a in albums.items()} == {
        "tags:pearl jam\x1fblack": 1,
        "tags:pearl jam\x1fblack\x1fcd": 1,
    }
