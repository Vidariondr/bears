"""`set_aside.replace_folder_cover`: the one way the Library's Change cover and the importer's
Accept make a cover the album's only Folder cover, setting the old ones aside, never deleting."""

import pytest

from bears.core.covers import CoverImage
from bears.core.library_edits import set_aside

NEW = CoverImage(b"\xff\xd8\xff the new cover", "image/jpeg")


@pytest.fixture
def album(tmp_path):
    folder = tmp_path / "album"
    folder.mkdir()
    (folder / "cover.jpg").write_bytes(b"\xff\xd8\xff old")
    (folder / "folder.webp").write_bytes(b"RIFF old webp")
    return folder


def _contents(folder):
    return {p.name: p.read_bytes() for p in folder.iterdir()}


def test_every_old_cover_goes_aside_and_the_new_one_stays(album, tmp_path):
    aside = tmp_path / "aside"
    aside.mkdir()

    written, before = set_aside.replace_folder_cover(album, NEW, lambda: aside)

    assert written == album / "cover.jpg"
    assert _contents(album) == {"cover.jpg": NEW.data}
    assert _contents(aside) == {"cover.jpg": b"\xff\xd8\xff old", "folder.webp": b"RIFF old webp"}
    assert sorted(name for _, name in before) == ["cover.jpg", "folder.webp"]

    set_aside.put_back_folder_covers(album, written, before)

    assert _contents(album) == {"cover.jpg": b"\xff\xd8\xff old", "folder.webp": b"RIFF old webp"}


def test_a_failure_part_way_puts_the_album_folder_back(album, tmp_path, monkeypatch):
    aside = tmp_path / "aside"
    aside.mkdir()
    original = _contents(album)

    def _fails(folder, path):
        raise OSError(28, "No space left on device")

    monkeypatch.setattr(set_aside, "move_aside", _fails)  # after the new cover is written

    with pytest.raises(OSError):
        set_aside.replace_folder_cover(album, NEW, lambda: aside)

    assert _contents(album) == original
