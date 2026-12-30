"""The Library scan on a temp music folder of real audio files: what it adds, re-reads, removes
and pairs as moved, how it groups albums and flags Scattered ones, and Bears' own writes."""

import json
import os

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker

from bears.core import library
from bears.core.db import make_engine
from bears.core.library import LibraryAlbum, LibraryTrack, forget_file, register_file, scan_library
from bears.core.library import scan as scan_module
from bears.core.models import Base
from bears.core.tags import TrackTags, write_tags

DOOLITTLE = TrackTags(album="Doolittle", album_artist="Pixies", artist="Pixies", year=1989)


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
    """Put a tagged audio file at `relative` inside the music folder."""

    def _make(relative: str, tags: TrackTags, ext: str = "mp3"):
        path = audio_file(ext, dest=music / relative)
        write_tags(path, tags)
        return path

    return _make


def _song(title: str, number: int, base: TrackTags = DOOLITTLE, **extra) -> TrackTags:
    return TrackTags(**{**base.as_dict(), "title": title, "track": number, **extra})


async def _tracks(session_maker) -> dict[str, LibraryTrack]:
    async with session_maker() as session:
        rows = (await session.execute(select(LibraryTrack))).scalars()
        return {row.title: row for row in rows}


async def _albums(session_maker) -> list[LibraryAlbum]:
    async with session_maker() as session:
        return list((await session.execute(select(LibraryAlbum))).scalars())


async def test_first_scan_finds_every_track_and_album(track, music, session_maker):
    track("Pixies/Doolittle/01.mp3", _song("Debaser", 1))
    track("Pixies/Doolittle/02.flac", _song("Tame", 2), ext="flac")
    track(
        "Slowdive/Souvlaki/01.mp3", TrackTags(title="Alison", album="Souvlaki", artist="Slowdive")
    )
    (music / "Pixies" / "Doolittle" / "cover.jpg").write_bytes(b"not audio")

    summary = await scan_library()

    assert (summary.added, summary.removed, summary.changed, summary.unreadable) == (3, 0, 0, 0)
    tracks = await _tracks(session_maker)
    assert set(tracks) == {"Debaser", "Tame", "Alison"}
    assert tracks["Tame"].format == "flac"
    assert tracks["Debaser"].path == str(music / "Pixies/Doolittle/01.mp3")
    albums = {album.album: album for album in await _albums(session_maker)}
    assert set(albums) == {"Doolittle", "Souvlaki"}
    assert albums["Doolittle"].track_count == 2
    assert albums["Doolittle"].album_artist == "Pixies"
    assert albums["Doolittle"].year == 1989
    # No album artist tag: the artist stands in, as in Navidrome.
    assert albums["Souvlaki"].album_artist == "Slowdive"
    assert not albums["Doolittle"].scattered


async def test_an_untouched_file_is_not_read_again(track, session_maker):
    path = track("Pixies/Doolittle/01.mp3", _song("Debaser", 1))
    await scan_library()

    # Garbage of the same size, with the old mtime: only a re-read would notice.
    stat = path.stat()
    path.write_bytes(b"\0" * stat.st_size)
    os.utime(path, ns=(stat.st_atime_ns, stat.st_mtime_ns))
    summary = await scan_library()

    assert (summary.added, summary.removed, summary.changed, summary.unreadable) == (0, 0, 0, 0)
    assert set(await _tracks(session_maker)) == {"Debaser"}


async def test_a_full_rescan_reads_every_file_again(track):
    path = track("Pixies/Doolittle/01.mp3", _song("Debaser", 1))
    await scan_library()
    stat = path.stat()
    path.write_bytes(b"\0" * stat.st_size)
    os.utime(path, ns=(stat.st_atime_ns, stat.st_mtime_ns))

    summary = await scan_library(full=True)

    assert summary.unreadable_paths == [str(path)]
    assert summary.removed == 1


async def test_a_retagged_file_is_read_again(track, session_maker):
    path = track("Pixies/Doolittle/01.mp3", _song("Debaser", 1))
    await scan_library()
    write_tags(path, TrackTags(title="Debaser (live)"))
    stat = path.stat()
    os.utime(path, ns=(stat.st_atime_ns, stat.st_mtime_ns + 1_000_000_000))

    summary = await scan_library()

    assert summary.changed == 1
    assert set(await _tracks(session_maker)) == {"Debaser (live)"}


async def test_a_removed_file_and_its_emptied_album_disappear(track, session_maker):
    track("Pixies/Doolittle/01.mp3", _song("Debaser", 1))
    gone = track("Slowdive/Souvlaki/01.mp3", TrackTags(title="Alison", album="Souvlaki"))
    await scan_library()
    gone.unlink()

    summary = await scan_library()

    assert summary.removed == 1
    assert set(await _tracks(session_maker)) == {"Debaser"}
    assert [album.album for album in await _albums(session_maker)] == ["Doolittle"]


async def test_a_file_moved_outside_bears_keeps_its_track_id(track, music, session_maker):
    path = track("Pixies/Doolittle/01.mp3", _song("Debaser", 1))
    await scan_library()
    before = (await _tracks(session_maker))["Debaser"].id
    moved = music / "Pixies" / "Doolittle (1989)" / "01 Debaser.mp3"
    moved.parent.mkdir()
    path.rename(moved)

    summary = await scan_library()

    assert (summary.added, summary.removed) == (0, 0)
    after = (await _tracks(session_maker))["Debaser"]
    assert (after.id, after.path) == (before, str(moved))


async def test_an_unreadable_audio_file_is_listed_not_added(track, music, session_maker):
    track("Pixies/Doolittle/01.mp3", _song("Debaser", 1))
    broken = music / "Pixies" / "Doolittle" / "02.mp3"
    broken.write_bytes(b"this is not an mp3")

    summary = await scan_library()

    assert summary.unreadable_paths == [str(broken)]
    assert summary.added == 1
    assert set(await _tracks(session_maker)) == {"Debaser"}


async def test_two_folders_of_one_album_make_it_scattered(track, music, session_maker):
    track("Pixies/Doolittle/01.mp3", _song("Debaser", 1))
    track("Downloads/Debaser single/02.mp3", _song("Tame", 2))

    await scan_library()

    [album] = await _albums(session_maker)
    assert album.scattered
    assert sorted(json.loads(album.scattered_folders)) == sorted(
        [str(music / "Pixies/Doolittle"), str(music / "Downloads/Debaser single")]
    )


async def test_disc_folders_of_one_album_are_not_scattered(track, session_maker):
    track("Pixies/Doolittle/CD1/01.mp3", _song("Debaser", 1, disc=1))
    track("Pixies/Doolittle/CD2/01.mp3", _song("Tame", 1, disc=2))

    await scan_library()

    [album] = await _albums(session_maker)
    assert not album.scattered
    assert album.track_count == 2


async def test_two_release_ids_with_one_name_are_two_albums(track, session_maker):
    original = "11111111-0000-4000-8000-000000000001"
    remaster = "11111111-0000-4000-8000-000000000002"
    track("Pixies/Doolittle/01.mp3", _song("Debaser", 1, musicbrainz_albumid=original))
    track("Pixies/Doolittle (2014)/01.mp3", _song("Debaser", 1, musicbrainz_albumid=remaster))

    await scan_library()

    albums = await _albums(session_maker)
    assert len(albums) == 2
    assert not any(album.scattered for album in albums)


async def test_a_file_bears_registers_after_writing_is_not_a_change(track, session_maker):
    path = track("Pixies/Doolittle/01.mp3", _song("Debaser", 1))
    await scan_library()
    write_tags(path, TrackTags(title="Debaser (remaster)"))
    stat = path.stat()
    os.utime(path, ns=(stat.st_atime_ns, stat.st_mtime_ns + 1_000_000_000))

    await register_file(path)
    assert set(await _tracks(session_maker)) == {"Debaser (remaster)"}
    summary = await scan_library()

    assert (summary.added, summary.removed, summary.changed) == (0, 0, 0)


async def test_a_file_bears_forgets_leaves_the_library_at_once(track, session_maker):
    path = track("Pixies/Doolittle/01.mp3", _song("Debaser", 1))
    await scan_library()
    path.unlink()

    await forget_file(path)

    assert await _tracks(session_maker) == {}
    assert await _albums(session_maker) == []


async def test_a_file_in_use_is_left_alone(track, session_maker):
    path = track("Pixies/Doolittle/01.mp3", _song("Debaser", 1))
    await scan_library()
    path.unlink()

    with library.files_in_use([path]):
        summary = await scan_library()

    assert summary.removed == 0
    assert set(await _tracks(session_maker)) == {"Debaser"}
