import os
from pathlib import Path

import pytest

from bears.core.library_layout import (
    Layout,
    UnusableLayoutError,
    check_layout_template,
    layout_tags,
    render_library_path,
    sanitize_component,
)
from bears.core.tags import read_tags

TEMPLATE = "{album_artist}/{album}/{track:02d} - {title}.{ext}"
LAYOUT = Layout(TEMPLATE, windows_compatible=True)


def test_renders_normal_tags(tmp_path: Path) -> None:
    result = render_library_path(
        tmp_path,
        LAYOUT,
        {
            "album_artist": "Pixies",
            "album": "Doolittle",
            "track": 3,
            "title": "Wave of Mutilation",
            "ext": "flac",
        },
    )
    assert result == (tmp_path / "Pixies" / "Doolittle" / "03 - Wave of Mutilation.flac").resolve()


def test_sanitizes_slashes_in_tag_value(tmp_path: Path) -> None:
    result = render_library_path(
        tmp_path,
        LAYOUT,
        {
            "album_artist": "AC/DC",
            "album": "Back in Black",
            "track": 1,
            "title": "Hells Bells",
            "ext": "mp3",
        },
    )
    assert "AC/DC" not in str(result)
    assert result.is_relative_to(tmp_path.resolve())


def test_rejects_dotdot_path_traversal_component(tmp_path: Path) -> None:
    result = render_library_path(
        tmp_path,
        LAYOUT,
        {"album_artist": "..", "album": "..", "track": 1, "title": "evil", "ext": "mp3"},
    )
    assert result.is_relative_to(tmp_path.resolve())


def test_rejects_absolute_path_injection_via_tag(tmp_path: Path) -> None:
    result = render_library_path(
        tmp_path,
        LAYOUT,
        {"album_artist": "/etc/passwd", "album": "x", "track": 1, "title": "x", "ext": "mp3"},
    )
    assert result.is_relative_to(tmp_path.resolve())


def test_custom_template_without_pipe_separators(tmp_path: Path) -> None:
    result = render_library_path(
        tmp_path,
        Layout("{album}/{title}.{ext}", windows_compatible=True),
        {"album": "X", "title": "Y", "ext": "ogg"},
    )
    assert result == (tmp_path / "X" / "Y.ogg").resolve()


def test_strips_unicode_bidi_control_characters_from_tag_value(tmp_path: Path) -> None:
    # U+202C (POP DIRECTIONAL FORMATTING) has shown up in real metadata-API titles and mangled
    # the rendered filename without tripping the path-escape check.
    title = "Wave‬ of Mutilation"
    result = render_library_path(
        tmp_path,
        LAYOUT,
        {"album_artist": "Pixies", "album": "Doolittle", "track": 3, "title": title, "ext": "flac"},
    )
    assert "‬" not in str(result)
    assert result == (tmp_path / "Pixies" / "Doolittle" / "03 - Wave of Mutilation.flac").resolve()


def test_keeps_internal_whitespace_in_tag_value(tmp_path: Path) -> None:
    result = render_library_path(
        tmp_path,
        LAYOUT,
        {
            "album_artist": "Pixies",
            "album": "Doolittle",
            "track": 3,
            "title": "Wave of\tMutilation",
            "ext": "flac",
        },
    )
    assert "\t" in result.name


def test_a_track_without_album_artist_is_placed_under_its_artist(tmp_path: Path) -> None:
    # Like the Library's album grouping (and Navidrome), the track artist stands in.
    tags = layout_tags({"artist": "Pixies", "album": "Doolittle", "title": "Tame"}, Path("x.mp3"))

    assert (
        render_library_path(tmp_path, LAYOUT, tags)
        == (tmp_path / "Pixies" / "Doolittle" / "00 - Tame.mp3").resolve()
    )


@pytest.mark.parametrize(
    ("value", "name"),
    [
        ("The Hits: Chapter One", "The Hits_ Chapter One"),
        ("Do I Wanna Know?", "Do I Wanna Know_"),
        (
            'WWE (The Rock "Final Boss XL" Entrance Theme)',
            "WWE (The Rock _Final Boss XL_ Entrance Theme)",
        ),
        ("a*b<c>d|e", "a_b_c_d_e"),
        ("AC/DC", "AC_DC"),
        ("Alter.", "Alter"),
    ],
)
def test_windows_compatible_names_replace_what_windows_refuses_as_picard_does(value, name):
    assert sanitize_component(value, windows_compatible=True) == name


@pytest.mark.parametrize(
    ("value", "name"),
    [
        ("The Hits: Chapter One", "The Hits: Chapter One"),
        ("Do I Wanna Know?", "Do I Wanna Know?"),
        (
            'WWE (The Rock "Final Boss XL" Entrance Theme)',
            'WWE (The Rock "Final Boss XL" Entrance Theme)',
        ),
        ("AC/DC", "AC_DC"),
        ("Alter.", "Alter"),
    ],
)
def test_without_windows_compatible_names_those_characters_stay(value, name):
    assert sanitize_component(value, windows_compatible=False) == name


def test_the_layout_renders_windows_compatible_folder_and_file_names(tmp_path: Path) -> None:
    tags = {
        "album_artist": "Backstreet Boys",
        "album": "The Hits: Chapter One",
        "track": 1,
        "title": "Larger Than Life?",
        "ext": "mp3",
    }

    assert (
        render_library_path(tmp_path, Layout(TEMPLATE, windows_compatible=True), tags)
        == (
            tmp_path / "Backstreet Boys" / "The Hits_ Chapter One" / "01 - Larger Than Life_.mp3"
        ).resolve()
    )
    assert (
        render_library_path(tmp_path, Layout(TEMPLATE, windows_compatible=False), tags)
        == (
            tmp_path / "Backstreet Boys" / "The Hits: Chapter One" / "01 - Larger Than Life?.mp3"
        ).resolve()
    )


# The user's Picard-tagged library copy (gitignored, so absent in CI and fresh worktrees).
TEST_MUSIC = Path(
    os.environ.get("BEARS_DEV_TEST_MUSIC", Path(__file__).resolve().parents[4] / "test_music")
)
AUDIO = {".mp3", ".flac", ".m4a", ".ogg", ".opus"}


def _misplaced(root: Path, layout: Layout) -> dict[Path, Path]:
    """Each file in `root` the layout would put elsewhere, with where it would put it."""
    out = {}
    for path in sorted(p for p in root.rglob("*") if p.suffix.lower() in AUDIO):
        rendered = render_library_path(root, layout, layout_tags(read_tags(path).as_dict(), path))
        if rendered != path.resolve():
            out[path] = rendered
    return out


@pytest.mark.skipif(not TEST_MUSIC.is_dir(), reason="no test_music/ (set BEARS_DEV_TEST_MUSIC)")
def test_windows_compatible_names_place_a_picard_library_where_picard_did() -> None:
    # 2026-12-26, 242 files: 57 misplaced with the setting off, 39 with it on. The 18 it fixes
    # differ only by `: * ? " < > |`; the 39 left are the files' own quirks (Disc N/ folders, an
    # album name with a release comment, Compilations/, a file named without its track number).
    off = _misplaced(TEST_MUSIC, Layout(TEMPLATE, windows_compatible=False))
    on = _misplaced(TEST_MUSIC, Layout(TEMPLATE, windows_compatible=True))

    assert on.keys() <= off.keys()
    assert len(off) - len(on) >= 18
    assert not [p for p in on.values() if set(str(p)) & set(':*?"<>|')]


# --- Optional parts (library-backlog 04) ------------------------------------------------------

PICARD = (
    "{album_artist}/{album}[ ({album_comment})]/[Disc {disc_of_many}/]{track:02d} - {title}.{ext}"
)


def _picard_path(tmp_path: Path, **tags) -> Path:
    base = {"album_artist": "2Pac", "album": "Greatest Hits", "track": 17, "title": "Changes"}
    rendered = render_library_path(
        tmp_path,
        Layout(PICARD, windows_compatible=True),
        layout_tags({**base, **tags}, Path("x.mp3")),
    )
    return rendered.relative_to(tmp_path.resolve())


def test_an_optional_part_renders_when_its_fields_have_values(tmp_path: Path) -> None:
    path = _picard_path(tmp_path, disc=2, disc_total=2, album_comment="Streaming release")

    assert path == Path("2Pac/Greatest Hits (Streaming release)/Disc 2/17 - Changes.mp3")


def test_an_optional_part_is_dropped_with_its_text_when_a_field_is_empty(tmp_path: Path) -> None:
    assert _picard_path(tmp_path, disc=1, disc_total=1) == Path(
        "2Pac/Greatest Hits/17 - Changes.mp3"
    )


def test_a_disc_without_a_total_counts_as_on_a_single_disc_album(tmp_path: Path) -> None:
    assert _picard_path(tmp_path, disc=2) == Path("2Pac/Greatest Hits/17 - Changes.mp3")


def test_doubled_brackets_are_literal_brackets(tmp_path: Path) -> None:
    layout = Layout("{album_artist}/[[{album}]][ [[{album_comment}]]]/{title}.{ext}", True)
    tags = layout_tags({"album_artist": "A", "album": "B", "title": "T"}, Path("x.flac"))

    plain = render_library_path(tmp_path, layout, tags)
    commented = render_library_path(tmp_path, layout, {**tags, "album_comment": "Live"})

    assert plain == (tmp_path / "A" / "[B]" / "T.flac").resolve()
    assert commented == (tmp_path / "A" / "[B] [Live]" / "T.flac").resolve()


@pytest.mark.parametrize(
    "template",
    [
        "{album}[ ({album_comment})/{title}.{ext}",
        "{album} ({album_comment})]/{title}.{ext}",
        "{album}[ [{album_comment}]]/{title}.{ext}",
    ],
)
def test_unbalanced_or_nested_brackets_dont_parse(tmp_path: Path, template: str) -> None:
    with pytest.raises(UnusableLayoutError) as caught:
        check_layout_template(tmp_path, template)
    assert caught.value.kind == UnusableLayoutError.DOESNT_PARSE


def test_an_unknown_field_inside_an_optional_part_is_refused(tmp_path: Path) -> None:
    with pytest.raises(UnusableLayoutError) as caught:
        check_layout_template(tmp_path, "{album}[ ({edition})]/{title}.{ext}")
    assert (caught.value.kind, caught.value.field) == (UnusableLayoutError.UNKNOWN_FIELD, "edition")


def test_the_picard_template_is_a_usable_layout(tmp_path: Path) -> None:
    check_layout_template(tmp_path, PICARD)


def test_an_album_name_that_already_has_its_comment_doesnt_get_it_twice(tmp_path: Path) -> None:
    path = _picard_path(
        tmp_path, album="From Zero (Deluxe Edition)", album_comment="deluxe edition"
    )

    assert path == Path("2Pac/From Zero (Deluxe Edition)/17 - Changes.mp3")


# The test_music/ files the Picard template puts elsewhere, by album folder, each for a quirk of
# its own files: a release comment the folder leaves out (24kGoldn) or that the files lack
# (Arcane's vinyl edition), several discs in one folder (André Rieu, Andy Williams), a track
# number that isn't the file name's (ABBA, Alan Walker), a file named without its number (Akon),
# an album artist spelled otherwise than its folder (AronChupa), Picard's Compilations/ folder.
PICARD_QUIRKS = {
    "24kGoldn/El Dorado",
    "ABBA/Spot Light on ABBA",
    "Akon/Trouble",
    "Alan Walker/Different World",
    "André Rieu/The 100 Most Beautiful Melodies",
    "Andy Williams/The Andy Williams Christmas Album",
    "Arcane/Arcane League of Legends (Soundtrack from the Animated Series) (Exclusive Version; "
    "Pink Splatter Vinyl Variant)",
    "AronChupa/I'm An Albatraoz",
    "Compilations/Agression",
}


@pytest.mark.skipif(not TEST_MUSIC.is_dir(), reason="no test_music/ (set BEARS_DEV_TEST_MUSIC)")
def test_the_picard_template_places_a_picard_library_where_picard_did() -> None:
    # 2026-12-26, 242 files: 16 misplaced, all in PICARD_QUIRKS; the Disc N/ folders (2Pac,
    # Imagine Dragons, Alex Warren, Amy Macdonald) and release comments (8 Graves) are placed.
    misplaced = _misplaced(TEST_MUSIC, Layout(PICARD, windows_compatible=True))

    folders = {str(path.parent.relative_to(TEST_MUSIC)) for path in misplaced}
    assert folders <= PICARD_QUIRKS
    assert len(misplaced) <= 16
