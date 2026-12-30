"""The Library edit engine on a temp music folder of real audio files and a fake Navidrome:
PID verdicts and their messages, all-or-nothing writes, Pending moves, Undo and the history."""

import asyncio
import json
import os
from pathlib import Path

import httpx
import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker

from bears.core import library_edits
from bears.core.db import make_engine
from bears.core.library import register_file, scan_library
from bears.core.library import scan as scan_module
from bears.core.library.models import LibraryEditFile
from bears.core.library_edits import (
    ConfirmationNeeded,
    Edit,
    EditFailed,
    EditRefused,
    FileChange,
    FileMove,
    apply,
    list_history,
    moves,
    preview,
    replace_track_audio,
    set_aside,
    track_for_editing,
    undo,
)
from bears.core.library_edits import audio as audio_module
from bears.core.library_edits import engine as engine_module
from bears.core.models import Base
from bears.core.tags import TrackTags, read_tags, write_tags

DOOLITTLE = TrackTags(
    album="Doolittle", album_artist="Pixies", artist="Pixies", year=1989, disc=1
)  # fmt: skip
SONGS = ["Debaser", "Tame", "Wave of Mutilation", "I Bleed", "Here Comes Your Man"]


@pytest.fixture
async def session_maker(monkeypatch, tmp_path):
    engine = make_engine(f"sqlite+aiosqlite:///{tmp_path / 'bears.db'}")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    maker = async_sessionmaker(engine, expire_on_commit=False)
    for module in (scan_module, engine_module, moves, audio_module):
        monkeypatch.setattr(module, "async_session", maker)
    yield maker
    await moves.stop()
    await engine.dispose()


@pytest.fixture
def music(tmp_path, monkeypatch, session_maker):
    root = (tmp_path / "music").resolve()
    root.mkdir()
    monkeypatch.setattr(scan_module.settings, "library_dir", root)
    monkeypatch.setattr(scan_module.settings, "db_path", tmp_path / "state" / "bears.db")
    monkeypatch.setattr(scan_module.settings, "navidrome_username", "")
    monkeypatch.setattr(moves, "POLL_SECONDS", 0.01)
    monkeypatch.setattr(moves, "RETRY_SECONDS", 0.01)
    return root


@pytest.fixture
def album(music, audio_file):
    """Put Doolittle's first `count` songs in the music folder at their layout paths and scan;
    returns {title: path}."""

    async def _make(count: int = 5, **extra) -> dict[str, Path]:
        paths = {}
        for number, title in enumerate(SONGS[:count], start=1):
            path = audio_file("mp3", dest=music / f"Pixies/Doolittle/{number:02d} - {title}.mp3")
            write_tags(
                path, TrackTags(**{**DOOLITTLE.as_dict(), **extra}, title=title, track=number)
            )
            paths[title] = path
        await scan_library()
        return paths

    return _make


async def _track_id(path: Path) -> int:
    track_id = await register_file(path)
    assert track_id is not None
    return track_id


async def _ids(paths) -> list[int]:
    return [await _track_id(p) for p in paths]


class FakeNavidrome:
    """Answers startScan and getScanStatus; `scanning` and `down` are set by the test."""

    def __init__(self) -> None:
        self.scanning = False
        self.down = False
        self.calls: list[str] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        endpoint = request.url.path.rsplit("/", 1)[-1]
        self.calls.append(endpoint)
        if self.down:
            return httpx.Response(503)
        body: dict = {"status": "ok"}
        if endpoint == "getScanStatus":
            body["scanStatus"] = {"scanning": self.scanning}
        return httpx.Response(200, json={"subsonic-response": body})


@pytest.fixture
def navidrome(music, http_wire, monkeypatch):
    monkeypatch.setattr(scan_module.settings, "navidrome_username", "admin")
    monkeypatch.setattr(scan_module.settings, "navidrome_url", "http://navidrome:4533")
    monkeypatch.setattr(scan_module.settings, "navidrome_password", "secret")
    fake = FakeNavidrome()
    http_wire.respond(fake)
    return fake


async def _apply_confirmed(edit: Edit):
    return await apply(edit, confirm=(await preview(edit)).confirm)


# --- Verdicts ---------------------------------------------------------------------------------


async def test_a_title_change_on_a_track_with_a_release_track_id_needs_no_confirmation(album):
    paths = await album(1, musicbrainz_releasetrackid="rt-1")
    edit = Edit(
        "Edit track",
        (FileChange(await _track_id(paths["Debaser"]), TrackTags(title="Debaser (Live)")),),
    )

    result = await apply(edit)

    assert (await preview(edit)).verdict == "unchanged"
    assert read_tags(result.files[0].path).title == "Debaser (Live)"


async def test_changing_one_tracks_album_asks_first_saying_it_leaves_the_album(album):
    paths = await album(2)
    edit = Edit(
        "Edit track",
        (FileChange(await _track_id(paths["Tame"]), TrackTags(album="Tame (Single)")),),
    )

    shown = await preview(edit)
    with pytest.raises(ConfirmationNeeded) as refused:
        await apply(edit)
    await apply(edit, confirm=shown.confirm)

    assert shown.verdict == "changes"
    assert "This track leaves “Doolittle” and becomes its own album." in shown.messages
    assert str(refused.value) == " ".join(shown.messages)
    assert read_tags(paths["Tame"]).album == "Tame (Single)"


async def test_renaming_a_whole_album_says_its_star_moves_to_the_new_album(album):
    paths = await album(2)
    edit = Edit(
        "Edit album",
        tuple(
            FileChange(i, TrackTags(album="Doolittle (Remaster)"))
            for i in await _ids(paths.values())
        ),
    )

    shown = await preview(edit)

    assert shown.messages == [
        "The album's star and rating move to the new album “Doolittle (Remaster)”."
    ]


async def test_renaming_the_artist_of_an_album_without_album_artist_moves_its_star(album):
    # Navidrome names such an album after its track artist, so the album gets a new id.
    paths = await album(2, album_artist=None)
    edit = Edit(
        "Rename artist",
        tuple(FileChange(i, TrackTags(artist="The Pixies")) for i in await _ids(paths.values())),
    )

    shown = await preview(edit)

    assert shown.verdict == "changes"
    assert shown.messages == [
        "The album's star and rating move with it to its new identity in Navidrome."
    ]


async def test_an_artist_change_leaves_the_album_alone_when_it_has_an_album_artist(album):
    paths = await album(2, musicbrainz_releasetrackid="rt-1")
    edit = Edit(
        "Edit track",
        (FileChange(await _track_id(paths["Tame"]), TrackTags(artist="Black Francis")),),
    )

    assert (await preview(edit)).verdict == "unchanged"


# --- All or nothing ---------------------------------------------------------------------------


async def test_an_album_edit_whose_third_write_fails_leaves_every_file_as_it_was(album):
    paths = await album(5)
    files = list(paths.values())
    files[2].chmod(0o444)  # the 3rd write fails
    edit = Edit(
        "Edit album",
        tuple(
            FileChange(i, TrackTags(album="Doolittle (Remaster)", year=2014))
            for i in await _ids(files)
        ),
    )

    with pytest.raises(EditFailed) as failed:
        await _apply_confirmed(edit)

    assert "no file was changed" in str(failed.value)
    assert [read_tags(p).album for p in files] == ["Doolittle"] * 5
    assert [read_tags(p).year for p in files] == [1989] * 5
    assert await list_history() == []


async def test_a_move_only_edit_whose_last_move_fails_puts_every_file_back(album, music):
    paths = await album(2)
    files = list(paths.values())
    lyrics = files[0].with_suffix(".lrc")
    lyrics.write_text("[00:01] lyrics")
    elsewhere = music / "Elsewhere"
    edit = Edit(
        "Gather",
        tuple(
            FileChange(i, path=elsewhere / p.name)
            for i, p in zip(await _ids(files), files, strict=True)
        ),
        moves=(
            FileMove(lyrics, elsewhere / lyrics.name),
            FileMove(music / "gone.lrc", elsewhere / "gone.lrc"),  # disappeared since the preview
        ),
        prune_folders=True,
    )

    with pytest.raises(EditFailed):
        await apply(edit)

    assert all(p.exists() for p in [*files, lyrics])
    assert not elsewhere.exists()
    assert await list_history() == []


# --- Pending moves ----------------------------------------------------------------------------


def _retitle(track_id: int, title: str) -> FileChange:
    return FileChange(track_id, TrackTags(title=title), relayout=True)


async def test_a_retag_that_changes_the_path_moves_only_after_navidrome_has_rescanned(
    album, navidrome, music
):
    paths = await album(1, musicbrainz_releasetrackid="rt-1")
    old = paths["Debaser"]
    new = music / "Pixies/Doolittle/01 - Debaser (Live).mp3"
    navidrome.scanning = True

    result = await apply(Edit("Edit track", (_retitle(await _track_id(old), "Debaser (Live)"),)))
    await asyncio.sleep(0.1)

    assert result.files[0].outcome == "pending_move"
    assert read_tags(old).title == "Debaser (Live)"  # retagged where it is
    assert not new.exists()
    assert (await list_history())[0].files[0].outcome == "pending_move"
    assert "startScan" not in navidrome.calls  # still waiting for the running scan

    navidrome.scanning = False
    await moves.settled()

    assert not old.exists()
    assert read_tags(new).title == "Debaser (Live)"
    entry = (await list_history())[0]
    assert (entry.files[0].outcome, entry.files[0].after_path) == ("done", new)
    # One scan for the retag, then one for the move.
    assert navidrome.calls.count("startScan") == 2


async def test_without_navidrome_a_path_changing_retag_moves_at_once(album, music):
    paths = await album(1, musicbrainz_releasetrackid="rt-1")

    result = await apply(
        Edit("Edit track", (_retitle(await _track_id(paths["Debaser"]), "Debaser (Live)"),))
    )

    new = music / "Pixies/Doolittle/01 - Debaser (Live).mp3"
    assert result.files[0].outcome == "done"
    assert not paths["Debaser"].exists()
    assert read_tags(new).title == "Debaser (Live)"


async def test_a_pending_move_is_dropped_when_the_file_was_retagged_outside_bears(
    album, navidrome, music
):
    paths = await album(1, musicbrainz_releasetrackid="rt-1")
    old = paths["Debaser"]
    navidrome.scanning = True
    await apply(Edit("Edit track", (_retitle(await _track_id(old), "Debaser (Live)"),)))

    write_tags(old, TrackTags(title="Debaser (Demo)"))  # another tagger, before the move
    navidrome.scanning = False
    await moves.settled()

    assert read_tags(old).title == "Debaser (Demo)"
    assert not (music / "Pixies/Doolittle/01 - Debaser (Live).mp3").exists()
    entry = (await list_history())[0]
    assert (entry.files[0].outcome, entry.files[0].note) == (
        "not_moved",
        "not moved: changed outside Bears",
    )


async def test_pending_moves_wait_for_navidrome_while_it_cant_be_reached(album, navidrome, music):
    paths = await album(1, musicbrainz_releasetrackid="rt-1")
    navidrome.down = True
    await apply(
        Edit("Edit track", (_retitle(await _track_id(paths["Debaser"]), "Debaser (Live)"),))
    )
    await asyncio.sleep(0.1)

    assert (await list_history())[0].waiting_for_navidrome
    assert paths["Debaser"].exists()

    navidrome.down = False
    await moves.settled()

    assert (music / "Pixies/Doolittle/01 - Debaser (Live).mp3").exists()
    assert not (await list_history())[0].waiting_for_navidrome


async def test_a_file_with_a_pending_move_cant_be_edited_again(album, navidrome):
    paths = await album(1, musicbrainz_releasetrackid="rt-1")
    track_id = await _track_id(paths["Debaser"])
    navidrome.scanning = True
    await apply(Edit("Edit track", (_retitle(track_id, "Debaser (Live)"),)))

    with pytest.raises(EditRefused, match="Waiting for Navidrome"):
        await apply(Edit("Edit track", (FileChange(track_id, TrackTags(year=1990)),)))


# --- Refusals ---------------------------------------------------------------------------------


async def test_edits_are_refused_until_the_first_scan_has_finished(music, audio_file):
    path = audio_file("mp3", dest=music / "Pixies/Doolittle/01 - Debaser.mp3")
    write_tags(path, DOOLITTLE.merged_with(TrackTags(title="Debaser", track=1)))
    track_id = await _track_id(path)  # known to the Library, but no scan has finished

    with pytest.raises(EditRefused, match="still reading your library"):
        await apply(Edit("Edit track", (FileChange(track_id, TrackTags(year=1990)),)))


async def test_an_edit_that_would_land_on_another_file_is_refused(album, music, audio_file):
    paths = await album(1, musicbrainz_releasetrackid="rt-1")
    taken = audio_file("mp3", dest=music / "Pixies/Doolittle/01 - Debaser (Live).mp3")
    edit = Edit("Edit track", (_retitle(await _track_id(paths["Debaser"]), "Debaser (Live)"),))

    shown = await preview(edit)
    with pytest.raises(EditRefused, match="Another file is already where this track would go"):
        await apply(edit)

    assert shown.files[0].clash
    assert read_tags(paths["Debaser"]).title == "Debaser"
    assert taken.exists()


# --- Undo -------------------------------------------------------------------------------------


async def test_undo_puts_tags_and_path_back(album, music):
    paths = await album(1, musicbrainz_releasetrackid="rt-1")
    old = paths["Debaser"]
    before = read_tags(old)
    change = FileChange(
        await _track_id(old),
        TrackTags(title="Debaser (Live)", musicbrainz_trackid="rec-1"),  # a field it lacked
        clear=frozenset({"year"}),
        relayout=True,
    )
    entry_id = (await _apply_confirmed(Edit("Edit track", (change,)))).entry_id

    edit = await library_edits.preview_undo(entry_id)
    result = await undo(entry_id, confirm=edit.confirm)

    assert result.files[0].path == old
    assert read_tags(old) == before
    assert not (music / "Pixies/Doolittle/01 - Debaser (Live).mp3").exists()
    history = await list_history()
    assert [(e.label, e.undone) for e in history] == [
        ("Undo: Edit track", False),
        ("Edit track", True),
    ]


async def test_undo_is_refused_once_the_file_changed_outside_bears(album):
    paths = await album(1, musicbrainz_releasetrackid="rt-1")
    path = paths["Debaser"]
    entry_id = (
        await apply(
            Edit(
                "Edit track",
                (FileChange(await _track_id(path), TrackTags(title="Debaser (Live)")),),
            )
        )
    ).entry_id

    write_tags(path, TrackTags(year=2001))

    with pytest.raises(EditRefused, match="changed outside Bears since this edit"):
        await undo(entry_id)


async def test_swapped_in_audio_is_set_aside_and_undo_brings_it_back(album, audio_file, tmp_path):
    paths = await album(1, musicbrainz_releasetrackid="rt-1")
    path = paths["Debaser"]
    old_bytes = path.read_bytes()
    replacement = audio_file("flac", dest=tmp_path / "import" / "debaser.flac")
    track_id = await _track_id(path)

    result = await apply(Edit("Redownload", (FileChange(track_id, audio=replacement),)))

    flac = path.with_suffix(".flac")
    assert result.files[0].path == flac
    assert not path.exists() and not replacement.exists()
    assert read_tags(flac).title == "Debaser"  # the track's tags, on the new audio

    await undo(result.entry_id)

    assert path.read_bytes() == old_bytes
    assert not flac.exists()


async def test_undo_of_swapped_audio_is_refused_once_the_old_audio_was_purged(
    album, audio_file, tmp_path
):
    paths = await album(1, musicbrainz_releasetrackid="rt-1")
    replacement = audio_file("flac", dest=tmp_path / "import" / "debaser.flac")
    result = await apply(
        Edit("Redownload", (FileChange(await _track_id(paths["Debaser"]), audio=replacement),))
    )

    set_aside.purge(now=10**12)

    with pytest.raises(EditRefused, match="cleared out"):
        await undo(result.entry_id)


# --- Audio replaced in place (the audio editor's contract) -----------------------------------


async def test_replacing_a_tracks_audio_keeps_its_path_and_tags_and_undo_restores_it(
    album, tone_file, tmp_path
):
    paths = await album(1, musicbrainz_releasetrackid="rt-1")
    path = paths["Debaser"]
    old_bytes, old_tags = path.read_bytes(), read_tags(path)
    trimmed = tone_file("mp3", dest=tmp_path / "trimmer" / "trimmed.mp3")
    track_id = await _track_id(path)

    editing = await track_for_editing(track_id)
    assert (editing.path, editing.editable, editing.reason) == (path, True, None)

    result = await replace_track_audio(track_id, trimmed)

    assert result.files[0].path == path
    assert not trimmed.exists()
    assert read_tags(path) == old_tags
    assert path.read_bytes() != old_bytes
    entry = (await list_history())[0]
    assert (entry.label, entry.files[0].after_path) == ("Trim", path)

    await undo(result.entry_id)

    assert path.read_bytes() == old_bytes
    assert await _track_id(path) == track_id


@pytest.mark.parametrize("ext", ["wav", "aiff"])
async def test_a_wav_or_aiff_tracks_audio_can_be_replaced_and_undone(
    music, tone_file, tmp_path, ext
):
    # Bears has no tag interface for WAV/AIFF (the scan reads them as untagged), so the edit
    # must leave whatever tag chunk the new file carries alone.
    path = tone_file(ext, dest=music / f"Pixies/Doolittle/Debaser.{ext}")
    await scan_library()
    track_id = await register_file(path)
    old_bytes = path.read_bytes()
    trimmed = tone_file(ext, volume=0.5, dest=tmp_path / "trimmer" / f"trimmed.{ext}")
    new_bytes = trimmed.read_bytes()

    result = await replace_track_audio(track_id, trimmed)

    assert path.read_bytes() == new_bytes

    assert not (await library_edits.preview_undo(result.entry_id)).blocked
    await undo(result.entry_id)

    assert path.read_bytes() == old_bytes


async def test_a_track_with_a_pending_move_opens_read_only_and_cant_be_replaced(
    album, navidrome, tone_file, tmp_path
):
    paths = await album(1, musicbrainz_releasetrackid="rt-1")
    track_id = await _track_id(paths["Debaser"])
    navidrome.scanning = True
    await apply(Edit("Edit track", (_retitle(track_id, "Debaser (Live)"),)))

    editing = await track_for_editing(track_id)
    assert (editing.path, editing.editable) == (paths["Debaser"], False)
    assert editing.reason == "Waiting for Navidrome to rescan"

    trimmed = tone_file("mp3", dest=tmp_path / "trimmer" / "trimmed.mp3")
    with pytest.raises(EditRefused, match="Waiting for Navidrome"):
        await replace_track_audio(track_id, trimmed)
    assert trimmed.exists()


async def test_an_unknown_track_has_nothing_to_edit(music):
    assert await track_for_editing(999) is None


# --- History ----------------------------------------------------------------------------------


async def test_a_track_removed_outside_bears_takes_its_history_with_it(album):
    paths = await album(2, musicbrainz_releasetrackid="rt")
    tame = await _track_id(paths["Tame"])
    await apply(Edit("Edit track", (FileChange(tame, TrackTags(year=1990)),)))
    await apply(
        Edit("Edit track", (FileChange(await _track_id(paths["Debaser"]), TrackTags(year=1990)),))
    )

    os.remove(paths["Tame"])
    await scan_library()

    history = await list_history()
    assert [e.files[0].before_path for e in history] == [paths["Debaser"]]
    assert await list_history(track_id=tame) == []


# --- Sidecars, Folder covers and emptied folders follow the tracks -----------------------------


def _rename_album(ids, album_name: str = "Doolittle (Remaster)") -> Edit:
    return Edit(
        "Edit album",
        tuple(FileChange(i, TrackTags(album=album_name), relayout=True) for i in ids),
        carry_companions=True,
        prune_folders=True,
    )


async def test_renaming_a_whole_album_takes_its_sidecars_and_folder_cover_along(album, music):
    paths = await album(2)
    old = music / "Pixies/Doolittle"
    (old / "01 - Debaser.lrc").write_text("[00:01] lyrics")
    (old / "cover.jpg").write_bytes(b"jpeg")

    entry_id = (await _apply_confirmed(_rename_album(await _ids(paths.values())))).entry_id

    new = music / "Pixies/Doolittle (Remaster)"
    assert sorted(p.name for p in new.iterdir()) == [
        "01 - Debaser.lrc",
        "01 - Debaser.mp3",
        "02 - Tame.mp3",
        "cover.jpg",
    ]
    assert not old.exists()

    await undo(entry_id, confirm=(await library_edits.preview_undo(entry_id)).confirm)

    assert sorted(p.name for p in old.iterdir()) == [
        "01 - Debaser.lrc",
        "01 - Debaser.mp3",
        "02 - Tame.mp3",
        "cover.jpg",
    ]
    assert not new.exists()


async def test_sidecars_and_folder_cover_wait_with_a_pending_move(album, navidrome, music):
    paths = await album(2)
    old = music / "Pixies/Doolittle"
    (old / "02 - Tame.lrc").write_text("[00:01] lyrics")
    (old / "folder.jpg").write_bytes(b"jpeg")
    navidrome.scanning = True

    await _apply_confirmed(_rename_album(await _ids(paths.values())))
    await asyncio.sleep(0.05)

    assert (old / "02 - Tame.lrc").exists()  # still beside its track
    assert (old / "folder.jpg").exists()

    navidrome.scanning = False
    await moves.settled()

    new = music / "Pixies/Doolittle (Remaster)"
    assert sorted(p.name for p in new.iterdir()) == [
        "01 - Debaser.mp3",
        "02 - Tame.lrc",
        "02 - Tame.mp3",
        "folder.jpg",
    ]
    assert not old.exists()


async def test_one_track_leaving_its_folder_takes_its_sidecar_but_not_the_folder_cover(
    album, music
):
    paths = await album(2, musicbrainz_releasetrackid="rt-1")
    old = music / "Pixies/Doolittle"
    (old / "02 - Tame.lrc").write_text("[00:01] lyrics")
    (old / "cover.jpg").write_bytes(b"jpeg")
    edit = Edit(
        "Edit track",
        (FileChange(await _track_id(paths["Tame"]), TrackTags(album="Tame"), relayout=True),),
        carry_companions=True,
        prune_folders=True,
    )

    await _apply_confirmed(edit)

    assert sorted(p.name for p in (music / "Pixies/Tame").iterdir()) == [
        "02 - Tame.lrc",
        "02 - Tame.mp3",
    ]
    assert sorted(p.name for p in old.iterdir()) == ["01 - Debaser.mp3", "cover.jpg"]


# --- A failed edit, and Undo after an outside change ---------------------------------------------


async def test_a_failed_edit_has_navidrome_rescan_the_files_it_put_back(album, navidrome):
    paths = await album(3)
    files = list(paths.values())
    files[2].chmod(0o444)
    edit = Edit(
        "Edit album",
        tuple(FileChange(i, TrackTags(album="Doolittle (Remaster)")) for i in await _ids(files)),
    )
    shown = await preview(edit)
    scans = navidrome.calls.count("startScan")

    with pytest.raises(EditFailed):
        await apply(edit, confirm=shown.confirm)

    assert navidrome.calls.count("startScan") == scans + 1


async def test_undo_is_refused_once_the_file_changed_outside_bears_under_the_same_tags(album):
    paths = await album(1, musicbrainz_releasetrackid="rt-1")
    path = paths["Debaser"]
    change = FileChange(await _track_id(path), TrackTags(title="Debaser (Live)"))
    entry_id = (await apply(Edit("Edit track", (change,)))).entry_id

    later = path.stat().st_mtime_ns + 5_000_000_000
    os.utime(path, ns=(later, later))  # e.g. another program rewrote the audio

    with pytest.raises(EditRefused, match="changed outside Bears since this edit"):
        await undo(entry_id)


async def test_an_earlier_edit_can_still_be_undone_after_bears_own_later_edits(album):
    paths = await album(1, musicbrainz_releasetrackid="rt-1")
    path = paths["Debaser"]
    track_id = await _track_id(path)
    retitle = FileChange(track_id, TrackTags(title="Debaser (Live)"))
    first = (await apply(Edit("Edit track", (retitle,)))).entry_id
    second = await apply(Edit("Edit track", (FileChange(track_id, TrackTags(year=2001)),)))
    second = second.entry_id

    await undo(second)
    await undo(first)

    assert (read_tags(path).title, read_tags(path).year) == ("Debaser", 1989)


async def test_undo_of_an_edit_recorded_before_genres_were_kept_leaves_the_genre_alone(
    album, session_maker
):
    paths = await album(1, musicbrainz_releasetrackid="rt-1", genre=("Rock",))
    path = paths["Debaser"]
    change = FileChange(await _track_id(path), TrackTags(title="Debaser (Live)"))
    entry_id = (await apply(Edit("Edit track", (change,)))).entry_id
    async with session_maker() as s:  # as an older Bears recorded it: no genre at all
        (row,) = (await s.execute(select(LibraryEditFile))).scalars()
        for name in ("before_tags", "after_tags"):
            values = json.loads(getattr(row, name))
            del values["genre"]
            setattr(row, name, json.dumps(values))
        await s.commit()

    await undo(entry_id)

    assert (read_tags(path).title, read_tags(path).genre) == ("Debaser", ("Rock",))
