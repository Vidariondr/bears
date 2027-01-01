"""Regrouping an existing Library once after the release comment joined the album key (#24): a
database from before the change, migrated to head, then the start's `regroup_if_pending`. The
album that stays keeps its link, tracklist and requests; one that moves whole takes them along;
a second start doesn't regroup again; and it runs with the library module turned off."""

import json
import logging
import os
import sqlite3
import subprocess
import sys
from contextlib import closing
from pathlib import Path

import pytest
from alembic import command
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker

import bears
from bears.core.db import make_engine
from bears.core.library import (
    LibraryAlbum,
    LibraryProposedRelease,
    LibraryScanState,
    LibraryTrack,
    cached_tracklist,
    fingerprint,
    release_link,
)
from bears.core.library import regroup as regroup_module
from bears.core.library.models import DownloadRequest
from bears.core.library.regroup import regroup_if_pending
from bears.upgrade import alembic_config

BEFORE = "a9c4e7f1b3d8"  # the last revision before #24
PLAIN = "tags:pearl jam\x1fblack"
STREAMING = "tags:pearl jam\x1fblack\x1fstreaming release"
DELUXE_OLD = "tags:pearl jam\x1fvs."
DELUXE_NEW = "tags:pearl jam\x1fvs.\x1fdeluxe"
TEN_OLD = "tags:pearl jam\x1ften"
TEN_NEW = "tags:pearl jam\x1ften\x1fremaster"
NOW = "2027-01-01 00:00:00"


def _tracklist(titles: list[str]) -> str:
    return json.dumps(
        [
            {"disc": 1, "position": n, "title": title, "artist": "Pearl Jam", "length": 180.0,
             "recording_id": None, "isrc": None, "release_track_id": f"rt-{n}"}
            for n, title in enumerate(titles, start=1)
        ]
    )  # fmt: skip


class OldLibrary:
    """Rows written as Bears wrote them before #24, into a database at `BEFORE`."""

    def __init__(self, db: Path) -> None:
        self.db = db
        self._n = 0

    def _run(self, sql: str, values: tuple = ()) -> int:
        with closing(sqlite3.connect(self.db)) as connection:
            cursor = connection.execute(sql, values)
            connection.commit()
            return cursor.lastrowid

    def track(self, key: str, album: str, title: str, number: int, comment: str | None) -> int:
        self._n += 1
        return self._run(
            "INSERT INTO library_tracks (path, size, mtime_ns, title, album, album_artist, track, "
            "album_comment, format, album_key, scanned_at, length) "
            "VALUES (?, 1, 1, ?, ?, 'Pearl Jam', ?, ?, 'mp3', ?, ?, 180.0)",
            (f"/music/{self._n}.mp3", title, album, number, comment, key, NOW),
        )

    def album(self, key: str, album: str, tracks: int, missing: int | None = None) -> None:
        self._run(
            "INSERT INTO library_albums (key, album, album_artist, track_count, scattered, "
            "release_track_count, missing_count) VALUES (?, ?, 'Pearl Jam', ?, 0, ?, ?)",
            (key, album, tracks, None if missing is None else 3, missing),
        )

    def hand_link(self, key: str, release_id: str, titles: list[str]) -> None:
        link = self._run(
            "INSERT INTO library_release_links (album_key, source, release_id, origin) "
            "VALUES (?, 'musicbrainz', ?, 'hand')",
            (key, release_id),
        )
        self._run(
            "INSERT INTO library_release_tracklists (link_id, title, tracks, fetched_at) "
            "VALUES (?, 'Release', ?, ?)",
            (link, _tracklist(titles), NOW),
        )

    def request(self, key: str, release_track_id: str) -> int:
        return self._run(
            "INSERT INTO download_requests (album_key, release_track_id, status, created_at, "
            "updated_at) VALUES (?, ?, 'requested', ?, ?)",
            (key, release_track_id, NOW, NOW),
        )

    def proposal(self, key: str, missing: int) -> None:
        tracklist = {"title": "Ten", "date": None, "status": None, "type": None,
                     "tracks": json.loads(_tracklist(["Once", "Alive", "Jeremy"]))}  # fmt: skip
        self._run(
            "INSERT INTO library_proposed_releases (album_key, kind, fingerprint, tried_at, "
            "source, release_id, tracklist, editions, missing_count) "
            "VALUES (?, 'confident', 'set below', ?, 'musicbrainz', 'rel-ten', ?, 1, ?)",
            (key, NOW, json.dumps(tracklist), missing),
        )

    def scanned(self) -> None:
        self._run(
            "INSERT INTO library_scan_state (id, added, removed, changed, unreadable, "
            "unreadable_paths, first_scan_done) VALUES (1, 0, 0, 0, 0, '[]', 1)"
        )


@pytest.fixture
def old(tmp_path) -> OldLibrary:
    db = tmp_path / "bears.db"
    command.upgrade(alembic_config(db), BEFORE)
    return OldLibrary(db)


@pytest.fixture
async def migrate(old, monkeypatch):
    """Migrate the old database to head and point the regroup at it."""
    engines = []

    def _migrate() -> async_sessionmaker:
        command.upgrade(alembic_config(old.db), "head")
        engine = make_engine(f"sqlite+aiosqlite:///{old.db}")
        engines.append(engine)
        maker = async_sessionmaker(engine, expire_on_commit=False)
        monkeypatch.setattr(regroup_module, "async_session", maker)
        return maker

    yield _migrate
    for engine in engines:
        await engine.dispose()


@pytest.fixture(autouse=True)
def _logger_on(monkeypatch):
    # Alembic's own setup in an earlier test may have disabled the loggers that existed then.
    monkeypatch.setattr(logging.getLogger("bears.core.library.regroup"), "disabled", False)


async def _albums(maker) -> dict[str, LibraryAlbum]:
    async with maker() as session:
        return {a.key: a for a in await session.scalars(select(LibraryAlbum))}


async def _request(maker, request_id: int) -> DownloadRequest:
    async with maker() as session:
        return await session.get(DownloadRequest, request_id)


async def test_a_linked_album_holding_two_editions_splits_and_the_plain_one_keeps_everything(
    old, migrate, caplog
):
    old.scanned()
    old.track(PLAIN, "Black", "Once", 1, None)
    old.track(PLAIN, "Black", "Alive", 2, "")
    old.track(PLAIN, "Black", "Once", 1, "Streaming release")
    old.track(PLAIN, "Black", "Alive", 2, "Streaming release")
    old.album(PLAIN, "Black", 4, missing=1)
    old.hand_link(PLAIN, "rel-black", ["Once", "Alive", "Jeremy"])
    request = old.request(PLAIN, "rt-3")
    maker = migrate()

    with caplog.at_level(logging.INFO, logger="bears"):
        assert await regroup_if_pending() == 1

    albums = await _albums(maker)
    assert {key: (a.track_count, a.album_comment) for key, a in albums.items()} == {
        PLAIN: (2, None),
        STREAMING: (2, "Streaming release"),
    }
    assert albums[PLAIN].missing_count == 1
    async with maker() as session:
        link = await release_link(session, PLAIN)
        assert (link.release_id, link.origin) == ("rel-black", "hand")
        assert [t.title for t in (await cached_tracklist(session, PLAIN)).tracks] == [
            "Once", "Alive", "Jeremy",
        ]  # fmt: skip
        assert await release_link(session, STREAMING) is None
    kept = await _request(maker, request)
    assert (kept.album_key, kept.status) == (PLAIN, "requested")
    assert "Regrouped the Library by release comment: 1 albums split" in caplog.messages


async def test_a_second_start_doesnt_regroup_again(old, migrate, caplog):
    old.scanned()
    old.track(PLAIN, "Black", "Once", 1, "Streaming release")
    old.track(PLAIN, "Black", "Alive", 2, None)
    old.album(PLAIN, "Black", 2)
    maker = migrate()
    assert await regroup_if_pending() == 1
    caplog.clear()

    with caplog.at_level(logging.INFO, logger="bears"):
        assert await regroup_if_pending() is None

    assert not [m for m in caplog.messages if m.startswith("Regrouped")]
    async with maker() as session:
        assert (await session.get(LibraryScanState, 1)).regroup_pending is False


async def test_an_album_whose_every_track_has_the_comment_keeps_link_proposal_and_requests(
    old, migrate
):
    old.scanned()
    old.track(DELUXE_OLD, "Vs.", "Go", 1, "Deluxe")
    old.track(DELUXE_OLD, "Vs.", "Animal", 2, "deluxe")
    old.album(DELUXE_OLD, "Vs.", 2, missing=1)
    old.hand_link(DELUXE_OLD, "rel-vs", ["Go", "Animal", "Daughter"])
    request = old.request(DELUXE_OLD, "rt-3")
    old.track(TEN_OLD, "Ten", "Once", 1, "Remaster")
    old.track(TEN_OLD, "Ten", "Alive", 2, "Remaster")
    old.album(TEN_OLD, "Ten", 2)
    old.proposal(TEN_OLD, missing=1)
    maker = migrate()
    async with maker() as session:  # the proposal was made for these very tracks
        tracks = list(
            await session.scalars(select(LibraryTrack).where(LibraryTrack.album_key == TEN_OLD))
        )
        (await session.scalars(select(LibraryProposedRelease))).one().fingerprint = fingerprint(
            tracks
        )
        await session.commit()

    assert await regroup_if_pending() == 0

    albums = await _albums(maker)
    assert set(albums) == {DELUXE_NEW, TEN_NEW}
    assert albums[DELUXE_NEW].missing_count == 1
    async with maker() as session:
        link = await release_link(session, DELUXE_NEW)
        assert (link.release_id, link.origin) == ("rel-vs", "hand")
        assert await cached_tracklist(session, DELUXE_NEW) is not None
        proposal = (await session.scalars(select(LibraryProposedRelease))).one()
        assert (proposal.album_key, proposal.release_id) == (TEN_NEW, "rel-ten")
    moved = await _request(maker, request)
    assert (moved.album_key, moved.status) == (DELUXE_NEW, "requested")


async def test_a_split_album_keeps_its_proposal_for_the_tracks_it_kept(old, migrate):
    old.scanned()
    old.track(TEN_OLD, "Ten", "Once", 1, None)
    old.track(TEN_OLD, "Ten", "Alive", 2, None)
    old.track(TEN_OLD, "Ten", "Once", 1, "Remaster")
    old.album(TEN_OLD, "Ten", 3)
    old.proposal(TEN_OLD, missing=0)
    maker = migrate()
    async with maker() as session:
        tracks = list(await session.scalars(select(LibraryTrack)))
        (await session.scalars(select(LibraryProposedRelease))).one().fingerprint = fingerprint(
            tracks
        )
        await session.commit()

    assert await regroup_if_pending() == 1

    async with maker() as session:
        proposal = (await session.scalars(select(LibraryProposedRelease))).one()
        assert (proposal.album_key, proposal.missing_count) == (TEN_OLD, 1)


async def test_a_library_without_comments_keeps_every_key(old, migrate):
    old.scanned()
    old.track(PLAIN, "Black", "Once", 1, None)
    old.track(PLAIN, "Black", "Alive", 2, "  ")
    old.track(TEN_OLD, "Ten", "Once", 1, "")
    old.album(PLAIN, "Black", 2)
    old.album(TEN_OLD, "Ten", 1)
    maker = migrate()

    assert await regroup_if_pending() == 0

    async with maker() as session:
        keys = list(await session.scalars(select(LibraryTrack.album_key).order_by(LibraryTrack.id)))
    assert keys == [PLAIN, PLAIN, TEN_OLD]
    assert set(await _albums(maker)) == {PLAIN, TEN_OLD}


_START = """
from fastapi.testclient import TestClient
from bears.main import app
with TestClient(app, base_url="http://localhost"):
    pass
"""


def test_the_regroup_runs_at_start_with_the_library_module_turned_off(old, tmp_path):
    old.scanned()
    old.track(PLAIN, "Black", "Once", 1, "Streaming release")
    old.track(PLAIN, "Black", "Alive", 2, None)
    old.album(PLAIN, "Black", 2)
    command.upgrade(alembic_config(old.db), "head")
    for folder in ("import", "library", "downloads"):
        (tmp_path / folder).mkdir()

    result = subprocess.run(
        [sys.executable, "-c", _START],
        env={
            **os.environ,
            "PYTHONPATH": str(Path(bears.__file__).resolve().parents[1]),
            "BEARS_DB_PATH": str(old.db),
            "BEARS_IMPORT_DIR": str(tmp_path / "import"),
            "BEARS_LIBRARY_DIR": str(tmp_path / "library"),
            "BEARS_DOWNLOADS_DIR": str(tmp_path / "downloads"),
            # Port 9 refuses at once: nothing leaves the machine.
            "BEARS_NAVIDROME_URL": "http://127.0.0.1:9",
            "BEARS_NAVIDROME_USERNAME": "test",
            "BEARS_NAVIDROME_PASSWORD": "test",
            "BEARS_SLSKD_URL": "",
            "BEARS_DISABLED_MODULES": "library",
        },
        cwd=tmp_path,
        capture_output=True,
        text=True,
        check=True,
    )

    assert "Regrouped the Library by release comment: 1 albums split" in result.stderr
    with closing(sqlite3.connect(old.db)) as connection:
        keys = {row[0] for row in connection.execute("SELECT key FROM library_albums")}
        (pending,) = connection.execute("SELECT regroup_pending FROM library_scan_state").fetchone()
    assert keys == {PLAIN, STREAMING}
    assert pending == 0
