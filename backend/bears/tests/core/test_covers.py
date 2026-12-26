import pytest

from bears.core.covers import (
    CoverDownloadError,
    CoverImage,
    UnsupportedImageError,
    clear_pictures,
    download_cover,
    find_folder_cover,
    has_pictures,
    holds_pictures,
    image_size,
    pictures_snapshot,
    read_front_cover,
    restore_pictures,
    set_cover_fetcher,
    write_folder_cover,
    write_front_cover,
)
from bears.core.tags import TrackTags, UnsupportedTagFormatError, read_tags, write_tags
from bears.tests.core import sized_images
from bears.tests.core.picture_helpers import (
    BACK,
    FRONT,
    OTHER,
    add_back_cover,
    add_picture,
    back_covers,
    pictures,
)

SUPPORTED = ["mp3", "flac", "m4a", "ogg", "opus"]

# Only the magic bytes matter: Bears never decodes the image.
JPEG = b"\xff\xd8\xff\xe0" + b"jpeg body" * 10
PNG = b"\x89PNG\r\n\x1a\n" + b"png body" * 10
OTHER_PNG = b"\x89PNG\r\n\x1a\n" + b"another png" * 10


def test_jpeg_and_png_are_recognised_by_their_magic_bytes():
    assert CoverImage.from_bytes(JPEG).mime == "image/jpeg"
    assert CoverImage.from_bytes(JPEG).ext == "jpg"
    assert CoverImage.from_bytes(PNG).mime == "image/png"
    assert CoverImage.from_bytes(PNG).ext == "png"


@pytest.mark.parametrize("data", [b"GIF89a....", b"<svg xmlns='...'/>", b"", b"RIFF\x00\x00WEBP"])
def test_anything_but_jpeg_or_png_is_turned_away(data):
    with pytest.raises(UnsupportedImageError):
        CoverImage.from_bytes(data)


@pytest.mark.parametrize("ext", SUPPORTED)
def test_a_fresh_file_has_no_front_cover(audio_file, ext):
    assert read_front_cover(audio_file(ext)) is None


@pytest.mark.parametrize("ext", SUPPORTED)
@pytest.mark.parametrize("data", [JPEG, PNG])
def test_a_written_front_cover_reads_back(audio_file, ext, data):
    path = audio_file(ext)

    write_front_cover(path, CoverImage.from_bytes(data))

    assert read_front_cover(path) == CoverImage.from_bytes(data)


@pytest.mark.parametrize("ext", SUPPORTED)
def test_writing_a_front_cover_replaces_the_old_one_and_keeps_tags(audio_file, ext):
    path = audio_file(ext)
    write_tags(path, TrackTags(title="Wave of Mutilation", artist="Pixies"))
    write_front_cover(path, CoverImage.from_bytes(JPEG))

    write_front_cover(path, CoverImage.from_bytes(PNG))

    assert read_front_cover(path) == CoverImage.from_bytes(PNG)
    assert read_tags(path) == TrackTags(title="Wave of Mutilation", artist="Pixies")


@pytest.mark.parametrize("ext", SUPPORTED)
def test_clearing_removes_every_picture(audio_file, ext):
    path = audio_file(ext)
    write_front_cover(path, CoverImage.from_bytes(JPEG))

    clear_pictures(path)

    assert read_front_cover(path) is None


@pytest.mark.parametrize("ext", ["mp3", "flac", "ogg", "opus"])
def test_writing_a_front_cover_leaves_a_back_cover_alone(audio_file, ext):
    path = audio_file(ext)
    add_back_cover(path, OTHER_PNG)

    write_front_cover(path, CoverImage.from_bytes(JPEG))
    write_front_cover(path, CoverImage.from_bytes(PNG))

    assert back_covers(path) == [OTHER_PNG]
    assert read_front_cover(path) == CoverImage.from_bytes(PNG)


@pytest.mark.parametrize("ext", ["mp3", "flac", "ogg", "opus"])
def test_clearing_also_removes_a_back_cover(audio_file, ext):
    path = audio_file(ext)
    add_back_cover(path, OTHER_PNG)

    clear_pictures(path)

    assert back_covers(path) == []


@pytest.mark.parametrize("ext", SUPPORTED)
def test_a_pictures_snapshot_puts_back_every_picture_after_a_clear(audio_file, ext):
    path = audio_file(ext)
    write_front_cover(path, CoverImage.from_bytes(JPEG))
    if ext != "m4a":  # MP4 has no picture types
        add_back_cover(path, OTHER_PNG)
    before = pictures(path)
    snapshot = pictures_snapshot(path)
    clear_pictures(path)
    write_front_cover(path, CoverImage.from_bytes(PNG))

    restore_pictures(path, snapshot)

    if ext == "m4a":
        assert read_front_cover(path) == CoverImage.from_bytes(JPEG)
    else:
        assert pictures(path) == before


@pytest.mark.parametrize("ext", ["wav", "aiff"])
def test_wave_and_aiff_hold_no_pictures_and_a_snapshot_of_none_restores_nothing(audio_file, ext):
    path = audio_file(ext)

    assert not holds_pictures(path)
    restore_pictures(path, pictures_snapshot(path))


@pytest.mark.parametrize("ext", ["wav", "aiff"])
def test_wave_and_aiff_have_no_cover_support(audio_file, ext):
    with pytest.raises(UnsupportedTagFormatError):
        write_front_cover(audio_file(ext), CoverImage.from_bytes(JPEG))


@pytest.mark.parametrize("ext", ["mp3", "flac", "ogg", "opus"])
def test_a_picture_typed_other_counts_as_the_embedded_cover(audio_file, ext):
    # Plenty of taggers store the cover without marking it as the front cover.
    path = audio_file(ext)
    add_picture(path, PNG, OTHER, desc="")

    assert read_front_cover(path) == CoverImage.from_bytes(PNG)


@pytest.mark.parametrize("ext", ["mp3", "flac", "ogg", "opus"])
def test_a_back_cover_alone_is_not_the_embedded_cover(audio_file, ext):
    path = audio_file(ext)
    add_back_cover(path, OTHER_PNG)

    assert read_front_cover(path) is None


@pytest.mark.parametrize("ext", ["mp3", "flac", "ogg", "opus"])
def test_writing_a_front_cover_replaces_one_stored_as_other(audio_file, ext):
    # The picture read_front_cover treats as the cover goes, so old and new never sit side by side.
    path = audio_file(ext)
    add_picture(path, PNG, OTHER, desc="")
    add_back_cover(path, OTHER_PNG)

    write_front_cover(path, CoverImage.from_bytes(JPEG))

    assert sorted(pictures(path)) == sorted([(FRONT, JPEG), (BACK, OTHER_PNG)])


@pytest.mark.parametrize("ext", ["mp3", "flac", "ogg", "opus"])
def test_writing_a_front_cover_keeps_an_other_picture_beside_a_real_front_cover(audio_file, ext):
    path = audio_file(ext)
    add_picture(path, PNG, FRONT, desc="")
    add_picture(path, OTHER_PNG, OTHER, desc="other")

    write_front_cover(path, CoverImage.from_bytes(JPEG))

    assert sorted(pictures(path)) == sorted([(FRONT, JPEG), (OTHER, OTHER_PNG)])


@pytest.mark.parametrize("ext", SUPPORTED)
def test_a_fresh_file_has_no_pictures(audio_file, ext):
    assert has_pictures(audio_file(ext)) is False


@pytest.mark.parametrize("ext", ["mp3", "flac", "ogg", "opus"])
def test_a_back_cover_alone_counts_as_a_picture(audio_file, ext):
    path = audio_file(ext)
    add_back_cover(path, OTHER_PNG)

    assert has_pictures(path) is True


@pytest.mark.parametrize("ext", SUPPORTED)
def test_a_front_cover_counts_as_a_picture(audio_file, ext):
    path = audio_file(ext)
    write_front_cover(path, CoverImage.from_bytes(JPEG))

    assert has_pictures(path) is True


@pytest.fixture
def fetched():
    """Serve cover URLs from a dict instead of the network."""
    served: dict[str, bytes] = {}

    async def fetch(url: str) -> bytes:
        if url not in served:
            raise RuntimeError("404 Not Found")
        return served[url]

    set_cover_fetcher(fetch)
    yield served
    set_cover_fetcher(None)


async def test_a_downloaded_cover_is_checked_to_be_jpeg_or_png(fetched):
    fetched["https://covers.test/a.jpg"] = JPEG

    assert await download_cover("https://covers.test/a.jpg") == CoverImage.from_bytes(JPEG)


async def test_a_download_that_is_not_an_image_fails_with_a_clear_message(fetched):
    fetched["https://covers.test/a.html"] = b"<html>nope</html>"

    with pytest.raises(CoverDownloadError, match="JPEG or PNG"):
        await download_cover("https://covers.test/a.html")


async def test_a_failed_download_is_a_cover_download_error(fetched):
    with pytest.raises(CoverDownloadError):
        await download_cover("https://covers.test/missing.jpg")


# --- Folder covers ---------------------------------------------------------------------------


def test_an_album_folder_without_a_cover_file_has_no_folder_cover(tmp_path):
    (tmp_path / "01 - Track.mp3").write_bytes(b"audio")
    (tmp_path / "back.jpg").write_bytes(JPEG)
    (tmp_path / "notes.txt").write_bytes(b"cover")

    assert find_folder_cover(tmp_path) is None


def test_a_missing_album_folder_has_no_folder_cover(tmp_path):
    assert find_folder_cover(tmp_path / "not yet") is None


@pytest.mark.parametrize("name", ["cover.jpg", "Folder.PNG", "front.jpeg", "COVER.webp"])
def test_cover_folder_and_front_images_are_folder_covers_in_any_case(tmp_path, name):
    (tmp_path / name).write_bytes(JPEG)

    assert find_folder_cover(tmp_path) == tmp_path / name


def test_cover_wins_over_folder_and_front_as_navidrome_ranks_them(tmp_path):
    for name in ("front.jpg", "folder.jpg", "cover.png"):
        (tmp_path / name).write_bytes(JPEG)

    assert find_folder_cover(tmp_path) == tmp_path / "cover.png"


@pytest.mark.parametrize(("data", "name"), [(JPEG, "cover.jpg"), (PNG, "cover.png")])
def test_a_folder_cover_is_written_as_cover_with_the_extension_of_its_bytes(tmp_path, data, name):
    album = tmp_path / "Artist" / "Album"

    written = write_folder_cover(album, CoverImage.from_bytes(data))

    assert written == album / name
    assert written.read_bytes() == data
    assert find_folder_cover(album) == written


@pytest.mark.parametrize(
    "data, size",
    [
        (sized_images.jpeg(1280, 720), (1280, 720)),
        (sized_images.jpeg(1000, 990, progressive=True), (1000, 990)),
        (sized_images.png(1200, 1200), (1200, 1200)),
    ],
    ids=["baseline jpeg", "progressive jpeg", "png"],
)
def test_a_covers_pixel_size_is_read_from_its_header(data, size):
    assert image_size(CoverImage.from_bytes(data)) == size


@pytest.mark.parametrize(
    "data",
    [
        sized_images.jpeg(1280, 720)[:30],
        sized_images.png(1200, 1200)[:20],
        JPEG,
        PNG,
    ],
    ids=["truncated jpeg", "truncated png", "jpeg without a frame header", "png without ihdr"],
)
def test_a_cover_whose_size_cant_be_read_has_none(data):
    assert image_size(CoverImage.from_bytes(data)) is None
