from pathlib import Path

from bears.core.library_layout import layout_tags, render_library_path

TEMPLATE = "{album_artist}/{album}/{track:02d} - {title}.{ext}"


def test_renders_normal_tags(tmp_path: Path) -> None:
    result = render_library_path(
        tmp_path,
        TEMPLATE,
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
        TEMPLATE,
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
        TEMPLATE,
        {"album_artist": "..", "album": "..", "track": 1, "title": "evil", "ext": "mp3"},
    )
    assert result.is_relative_to(tmp_path.resolve())


def test_rejects_absolute_path_injection_via_tag(tmp_path: Path) -> None:
    result = render_library_path(
        tmp_path,
        TEMPLATE,
        {"album_artist": "/etc/passwd", "album": "x", "track": 1, "title": "x", "ext": "mp3"},
    )
    assert result.is_relative_to(tmp_path.resolve())


def test_custom_template_without_pipe_separators(tmp_path: Path) -> None:
    result = render_library_path(
        tmp_path, "{album}/{title}.{ext}", {"album": "X", "title": "Y", "ext": "ogg"}
    )
    assert result == (tmp_path / "X" / "Y.ogg").resolve()


def test_strips_unicode_bidi_control_characters_from_tag_value(tmp_path: Path) -> None:
    # U+202C (POP DIRECTIONAL FORMATTING) has shown up in real metadata-API titles and mangled
    # the rendered filename without tripping the path-escape check.
    title = "Wave‬ of Mutilation"
    result = render_library_path(
        tmp_path,
        TEMPLATE,
        {"album_artist": "Pixies", "album": "Doolittle", "track": 3, "title": title, "ext": "flac"},
    )
    assert "‬" not in str(result)
    assert result == (tmp_path / "Pixies" / "Doolittle" / "03 - Wave of Mutilation.flac").resolve()


def test_keeps_internal_whitespace_in_tag_value(tmp_path: Path) -> None:
    result = render_library_path(
        tmp_path,
        TEMPLATE,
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
        render_library_path(tmp_path, TEMPLATE, tags)
        == (tmp_path / "Pixies" / "Doolittle" / "00 - Tame.mp3").resolve()
    )
