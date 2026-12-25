"""The grouping rule: which Incoming tracks of the import folder make one Incoming album, by the
folder they arrived in (`.scratch/album-review/spec.md`, "Where an Incoming album comes
from")."""

from pathlib import Path

from bears.modules.importer.folder_albums import IncomingFile, group_by_folder

IMPORT = Path("/import")


def _files(*paths: str, disc: int | None = None) -> list[IncomingFile]:
    return [IncomingFile(path=IMPORT / p, disc=disc) for p in paths]


def test_two_files_in_one_subfolder_make_an_incoming_album() -> None:
    groups = group_by_folder(IMPORT, _files("Doolittle/01.flac", "Doolittle/02.flac"))

    assert groups == {
        IMPORT / "Doolittle": [IMPORT / "Doolittle/01.flac", IMPORT / "Doolittle/02.flac"]
    }


def test_a_lone_file_in_a_folder_stays_single() -> None:
    assert group_by_folder(IMPORT, _files("Single/01.flac")) == {}


def test_files_directly_in_the_import_folder_are_never_grouped() -> None:
    assert group_by_folder(IMPORT, _files("a.mp3", "b.mp3", "c.mp3")) == {}


def test_each_subfolder_is_its_own_incoming_album() -> None:
    groups = group_by_folder(
        IMPORT,
        _files("Pixies/Doolittle/01.flac", "Pixies/Doolittle/02.flac")
        + _files("Pixies/Surfer Rosa/01.flac", "Pixies/Surfer Rosa/02.flac"),
    )

    assert set(groups) == {IMPORT / "Pixies/Doolittle", IMPORT / "Pixies/Surfer Rosa"}


def test_disc_folders_by_name_make_one_incoming_album_at_their_parent() -> None:
    groups = group_by_folder(
        IMPORT,
        _files("Hits/CD1/01.mp3", "Hits/cd 2/01.mp3", "Hits/Disc 3/01.mp3", "Hits/DISC4/01.mp3"),
    )

    assert list(groups) == [IMPORT / "Hits"]
    assert len(groups[IMPORT / "Hits"]) == 4


def test_one_disc_folder_with_two_files_is_an_incoming_album_at_its_parent() -> None:
    # 2Pac/Greatest Hits/Disc 2 with the cover in Greatest Hits/: the album is the parent.
    groups = group_by_folder(
        IMPORT, _files("Greatest Hits/Disc 2/17.mp3", "Greatest Hits/Disc 2/18.mp3")
    )

    assert list(groups) == [IMPORT / "Greatest Hits"]


def test_sibling_folders_each_holding_one_different_disc_tag_make_one_incoming_album() -> None:
    files = _files("Album/Part A/01.flac", "Album/Part A/02.flac", disc=1) + _files(
        "Album/Part B/01.flac", disc=2
    )

    assert list(group_by_folder(IMPORT, files)) == [IMPORT / "Album"]


def test_sibling_folders_with_the_same_disc_tag_stay_apart() -> None:
    files = _files("Artist/One/01.flac", "Artist/One/02.flac", disc=1) + _files(
        "Artist/Two/01.flac", "Artist/Two/02.flac", disc=1
    )

    assert set(group_by_folder(IMPORT, files)) == {IMPORT / "Artist/One", IMPORT / "Artist/Two"}


def test_sibling_folders_without_disc_tags_stay_apart() -> None:
    files = _files("Artist/One/01.flac", "Artist/One/02.flac") + _files(
        "Artist/Two/01.flac", "Artist/Two/02.flac"
    )

    assert set(group_by_folder(IMPORT, files)) == {IMPORT / "Artist/One", IMPORT / "Artist/Two"}


def test_disc_folders_directly_in_the_import_folder_stay_apart() -> None:
    # Their parent would be the import folder itself, which is never one album.
    files = _files("CD1/01.mp3", "CD1/02.mp3", "CD2/01.mp3", "CD2/02.mp3")

    assert set(group_by_folder(IMPORT, files)) == {IMPORT / "CD1", IMPORT / "CD2"}


def test_a_folder_name_with_a_disc_word_in_it_is_no_disc_folder() -> None:
    files = _files("Artist/Disco Inferno/01.mp3", "Artist/Disco Inferno/02.mp3")

    assert list(group_by_folder(IMPORT, files)) == [IMPORT / "Artist/Disco Inferno"]
